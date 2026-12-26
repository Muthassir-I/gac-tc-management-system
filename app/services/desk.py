"""Offline application workflows with authorization enforced in Python."""

from __future__ import annotations

import base64
import re
import sqlite3
import threading
from datetime import date, datetime
from io import BytesIO
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from PIL import Image, ImageOps
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, sessionmaker
from argon2 import PasswordHasher

from app.config import Settings
from app.models import (
    ActivityLog,
    Course,
    IdentificationMarks,
    ImportBatch,
    Role,
    Setting,
    Student,
    StudentAcademic,
    StudentCommunity,
    TCDetails,
    TCRecord,
    User,
)


STAGE_ONE_FIELDS = (
    "Admission No",
    "Student Name",
    "Father or Mother Name",
    "Nationality",
    "Religion",
    "Caste",
    "Community Category",
    "Sex",
    "Date of Birth",
    "ID Mark 1",
    "ID Mark 2",
    "Date of Admission",
    "Class Admitted",
    "Courses Offered",
    "Part-I Language",
    "Medium of Instruction",
    "Course Duration",
)

ROLE_NAMES = {
    "administrator": "Administrator",
    "data_entry": "Data Entry Staff",
    "tc_officer": "TC Officer",
    "principal": "Principal / Approver",
}

COMMUNITY_CATEGORIES = {"OC", "BC", "MBC", "SC", "ST", "DNT", "CONVERTED"}
_SERIAL_LOCK = threading.Lock()


class DeskError(Exception):
    """A user-facing application workflow or authorization error."""


class TCDeskService:
    def __init__(
        self,
        settings: Settings,
        session_factory: sessionmaker[Session],
    ) -> None:
        self.settings = settings
        self.session_factory = session_factory
        self._password_hasher = PasswordHasher()

    def initialize(self) -> dict:
        with self.session_factory() as session:
            count = session.scalar(select(User.id).limit(1))
            setting_values = {
                item.key: item.value for item in session.scalars(select(Setting))
            }
        return {
            "setup_required": count is None,
            "template_path": setting_values.get(
                "template_path", str(self.settings.template_path)
            ),
            "roles": ROLE_NAMES,
        }

    def setup_admin(self, username: str, display_name: str, password: str) -> dict:
        if len(password) < 12:
            raise DeskError("Use a password with at least 12 characters.")
        if not username.strip() or len(username.strip()) > 80:
            raise DeskError("Enter a username of at most 80 characters.")
        if not display_name.strip() or len(display_name.strip()) > 120:
            raise DeskError("Enter an administrator name of at most 120 characters.")
        with self.session_factory() as session:
            if session.scalar(select(User.id).limit(1)) is not None:
                raise DeskError("The initial administrator is already set up.")
            role = session.scalar(select(Role).where(Role.code == "administrator"))
            if role is None:
                raise DeskError("The administrator role is not initialized.")
            user = User(
                username=username.strip().casefold(),
                display_name=display_name.strip(),
                password_hash=self._password_hasher.hash(password),
                role=role,
            )
            session.add(user)
            session.flush()
            self._log(session, user.id, "CRUD", "Created initial administrator account")
            self._log(session, user.id, "LOGIN_SUCCESS", "Initial administrator signed in")
            session.commit()
            return self._user_data(user)

    def user(self, user_id: int) -> dict:
        with self.session_factory() as session:
            user = session.scalar(
                select(User)
                .options(joinedload(User.role))
                .where(User.id == user_id, User.is_active.is_(True))
            )
            if user is None or user.role is None:
                raise DeskError("The signed-in account is no longer available.")
            return self._user_data(user)

    def students(self, user_id: int, query: str = "") -> list[dict]:
        self._require(user_id, {"administrator", "data_entry", "tc_officer", "principal"})
        statement = (
            select(Student)
            .options(
                joinedload(Student.course),
                joinedload(Student.academic).joinedload(StudentAcademic.course),
                joinedload(Student.community_record),
                joinedload(Student.identification_marks),
            )
            .order_by(Student.full_name, Student.admission_number)
        )
        search = query.strip()
        if search:
            pattern = f"%{search}%"
            statement = statement.where(
                Student.admission_number.ilike(pattern)
                | Student.full_name.ilike(pattern)
            )
        with self.session_factory() as session:
            return [
                self._student_data(student)
                for student in session.scalars(statement).unique().all()
            ]

    def student(self, user_id: int, admission_number: str) -> dict:
        self._require(user_id, {"administrator", "tc_officer", "principal"})
        student = self._student_by_admission(admission_number)
        if student is None:
            raise DeskError(f"No student found for {admission_number.strip()}.")
        return self._student_data(student)

    def courses(self, user_id: int) -> list[dict]:
        self._require(user_id, {"administrator", "data_entry", "tc_officer", "principal"})
        with self.session_factory() as session:
            return [
                {
                    "id": course.id,
                    "name": course.course_name,
                    "program_level": course.program_level,
                    "duration_years": course.duration_years,
                }
                for course in session.scalars(
                    select(Course).where(Course.is_active.is_(True)).order_by(
                        Course.course_name
                    )
                )
            ]

    def save_student(self, user_id: int, data: dict) -> dict:
        user = self._require(user_id, {"administrator", "data_entry"})
        normalized = self._normalize_student(data)
        with self.session_factory() as session:
            student = self._save_student(session, normalized)
            self._log(
                session,
                user.id,
                "CRUD",
                f"Saved student {student.admission_number}",
            )
            session.commit()
            return {"id": student.id, "admission_number": student.admission_number}

    def delete_student(self, user_id: int, student_id: int) -> None:
        user = self._require(user_id, {"administrator"})
        with self.session_factory() as session:
            student = session.get(Student, student_id)
            if student is None:
                raise DeskError("The selected student no longer exists.")
            if session.scalar(
                select(TCRecord.id).where(TCRecord.student_id == student_id).limit(1)
            ):
                raise DeskError("Students with TC records cannot be deleted.")
            session.delete(student)
            self._log(session, user.id, "CRUD", f"Deleted student {student.admission_number}")
            session.commit()

    def upload_photo(self, user_id: int, admission_number: str, data_url: str) -> dict:
        self._require(user_id, {"tc_officer"})
        student = self._student_by_admission(admission_number)
        if student is None or student.academic is None:
            raise DeskError("Save the student record before uploading a photo.")
        match = re.fullmatch(
            r"data:image/(?:jpeg|jpg|png);base64,([A-Za-z0-9+/=]+)",
            data_url,
        )
        if match is None:
            raise DeskError("Choose a JPG or PNG photo.")
        try:
            raw = base64.b64decode(match.group(1), validate=True)
            with Image.open(BytesIO(raw)) as source:
                fitted = ImageOps.fit(source.convert("RGB"), (520, 640))
                output = BytesIO()
                fitted.save(output, format="JPEG", quality=92, optimize=True)
        except (ValueError, OSError) as error:
            raise DeskError("The selected photo could not be read.") from error

        folder = self._student_file_folder(student)
        folder.mkdir(parents=True, exist_ok=True)
        photo_path = folder / f"{student.admission_number}.jpg"
        photo_path.write_bytes(output.getvalue())
        with self.session_factory() as session:
            self._log(
                session,
                user_id,
                "TC_PHOTO_UPLOADED",
                f"Stored student photo for {student.admission_number}",
            )
            session.commit()
        return {"photo_path": str(photo_path)}

    def prepare_tc(self, user_id: int, admission_number: str, details: dict) -> dict:
        user = self._require(user_id, {"administrator", "tc_officer"})
        student = self._student_by_admission(admission_number)
        if student is None or student.academic is None:
            raise DeskError("Retrieve a complete student master record first.")
        fields = self._normalize_tc_details(details, student.academic)

        with _SERIAL_LOCK, self.session_factory() as session:
            serial_setting = session.get(Setting, "next_tc_serial")
            year_setting = session.get(Setting, "active_academic_year")
            if serial_setting is None or year_setting is None:
                raise DeskError("TC serial settings have not been initialized.")
            sequence = int(serial_setting.value)
            serial_setting.value = str(sequence + 1)
            academic_year = year_setting.value
            start_year, end_year = _academic_year_bounds(
                academic_year,
                student.academic.admission_year,
                student.course.duration_years,
            )
            serial = f"TC-{fields['issue_date'].year}-{sequence:04d} /{start_year % 100:02d}-{end_year % 100:02d}"
            snapshot = self._student_data(student)
            snapshot.update(
                {
                    "serial_no": serial,
                    "active_academic_year": academic_year,
                    **{
                        key: value.isoformat() if isinstance(value, date) else value
                        for key, value in fields.items()
                    },
                }
            )
            record = TCRecord(
                serial_number=serial,
                student_id=student.id,
                status="Pending",
                issuance_snapshot=snapshot,
                prepared_by=user.id,
                details=TCDetails(**fields),
            )
            session.add(record)
            session.flush()
            self._log(session, user.id, "TC_PREPARED", f"Prepared {serial}")
            session.commit()
            return {"id": record.id, "serial": serial, "status": record.status}

    def history(self, user_id: int, status: str = "All") -> list[dict]:
        self._require(user_id, {"administrator", "tc_officer", "principal"})
        statement = (
            select(TCRecord)
            .options(joinedload(TCRecord.details), joinedload(TCRecord.student))
            .order_by(TCRecord.created_at.desc(), TCRecord.id.desc())
        )
        if status != "All":
            statement = statement.where(TCRecord.status == status)
        with self.session_factory() as session:
            return [self._tc_data(item) for item in session.scalars(statement).unique()]

    def update_tc(self, user_id: int, serial: str, status: str, reason: str = "") -> None:
        user = self._require(user_id, {"principal"})
        if status not in {"Issued", "Cancelled"}:
            raise DeskError("Principals may issue or cancel a pending certificate.")
        with self.session_factory() as session:
            record = session.scalar(
                select(TCRecord).where(TCRecord.serial_number == serial)
            )
            if record is None:
                raise DeskError("The selected certificate no longer exists.")
            if record.status != "Pending":
                raise DeskError("Only pending certificates can be updated.")
            if status == "Cancelled" and not reason.strip():
                raise DeskError("Enter a reason to cancel this certificate.")
            record.status = status
            if status == "Cancelled":
                record.cancellation_reason = reason.strip()
                record.cancelled_by = user.id
                record.cancelled_at = datetime.now()
                message = f"Cancelled {serial}: {reason.strip()}"
            else:
                record.approved_by = user.id
                record.issued_at = datetime.now()
                message = f"Issued {serial}"
            self._log(session, user.id, f"TC_{status.upper()}", message)
            session.commit()

    def export_tc(self, user_id: int, serial: str) -> dict:
        user = self._require(user_id, {"tc_officer"})
        with self.session_factory() as session:
            record = session.scalar(
                select(TCRecord)
                .options(
                    joinedload(TCRecord.details),
                    joinedload(TCRecord.student)
                    .joinedload(Student.academic)
                    .joinedload(StudentAcademic.course),
                    joinedload(TCRecord.student).joinedload(
                        Student.community_record
                    ),
                    joinedload(TCRecord.student).joinedload(
                        Student.identification_marks
                    ),
                )
                .where(TCRecord.serial_number == serial)
            )
            if record is None:
                raise DeskError("The selected certificate no longer exists.")
            if record.status != "Issued":
                raise DeskError("Only a Principal-issued certificate can be exported.")
            student = record.student
            details = record.details
            snapshot = dict(record.issuance_snapshot)
            target_dir = self._student_file_folder(
                student,
                generated=True,
                year=details.issue_date.year,
            )
            target_dir.mkdir(parents=True, exist_ok=True)
            safe_serial = _safe_file_name(record.serial_number)
            stem = f"{safe_serial}_{_safe_file_name(student.admission_number)}"
            docx_path = target_dir / f"{stem}.docx"
            pdf_path = target_dir / f"{stem}.pdf"
            if pdf_path.exists():
                raise DeskError("This certificate PDF already exists.")
            from app.services.official_certificate import OfficialCertificateService

            generated = OfficialCertificateService(
                self._configured_template_path(session)
            ).generate(snapshot, docx_path, pdf_path, self._photo_path(student))
            record.docx_path = str(generated["docx_path"])
            record.pdf_path = str(generated["pdf_path"])
            self._log(session, user.id, "TC_EXPORTED", f"Exported {serial} to PDF")
            session.commit()
            return generated

    def dashboard(self, user_id: int, period: str = "month") -> dict:
        user = self._require(
            user_id,
            {"administrator", "data_entry", "tc_officer", "principal"},
        )
        if period not in {"day", "week", "month", "year"}:
            period = "month"
        with self.session_factory() as session:
            students = session.query(Student).count()
            tc_records = (
                list(session.scalars(select(TCRecord)))
                if user.role.code != "data_entry"
                else []
            )
            imports = session.query(ImportBatch).count()
            issued = [item for item in tc_records if item.status == "Issued"]
            pending = [item for item in tc_records if item.status == "Pending"]
            recent = (
                session.scalars(
                    select(TCRecord)
                    .options(joinedload(TCRecord.student))
                    .order_by(TCRecord.created_at.desc())
                    .limit(5)
                ).unique()
                if user.role.code != "data_entry"
                else []
            )
            return {
                "students": students,
                "issued": len(issued),
                "pending": len(pending),
                "imports": imports,
                "recent": [self._tc_data(item) for item in recent],
                "chart": self._chart_data(issued, period),
                "calendar": self._calendar_data(tc_records),
            }

    def logs(self, user_id: int) -> list[dict]:
        self._require(user_id, {"administrator"})
        with self.session_factory() as session:
            rows = session.scalars(
                select(ActivityLog)
                .options(joinedload(ActivityLog.user))
                .order_by(ActivityLog.created_at.desc())
                .limit(300)
            )
            return [
                {
                    "event": row.event_type,
                    "details": row.details,
                    "actor": row.user.display_name if row.user else "System",
                    "time": row.created_at.isoformat(sep=" ", timespec="minutes"),
                }
                for row in rows
            ]

    def get_settings(self, user_id: int) -> dict:
        self._require(user_id, {"administrator"})
        with self.session_factory() as session:
            values = {
                item.key: item.value
                for item in session.scalars(select(Setting))
            }
        values.setdefault("template_path", str(self.settings.template_path))
        return values

    def _configured_template_path(self, session: Session) -> Path:
        configured = session.get(Setting, "template_path")
        return (
            Path(configured.value)
            if configured and configured.value
            else self.settings.template_path
        )

    def save_settings(self, user_id: int, data: dict) -> None:
        user = self._require(user_id, {"administrator"})
        try:
            next_serial = int(data["next_tc_serial"])
        except (KeyError, ValueError, TypeError) as error:
            raise DeskError("Next TC serial must be a positive whole number.") from error
        if next_serial < 1:
            raise DeskError("Next TC serial must be a positive whole number.")
        academic_year = str(data.get("active_academic_year", "")).strip()
        if not re.fullmatch(r"\d{4}-\d{4}", academic_year):
            raise DeskError("Academic year must use YYYY-YYYY format.")
        template_path = Path(str(data.get("template_path", "")).strip()).expanduser()
        if not template_path.is_file():
            raise DeskError("Choose an existing Word template file.")
        with self.session_factory() as session:
            for key, value in (
                ("next_tc_serial", str(next_serial)),
                ("active_academic_year", academic_year),
                ("template_path", str(template_path.resolve())),
            ):
                setting = session.get(Setting, key)
                if setting is None:
                    session.add(Setting(key=key, value=value))
                else:
                    setting.value = value
            self._log(session, user.id, "CRUD", "Updated application settings")
            session.commit()

    def backup(self, user_id: int) -> dict:
        user = self._require(user_id, {"administrator"})
        database_path = Path(str(self.session_factory.kw["bind"].url.database))
        self.settings.backup_dir.mkdir(parents=True, exist_ok=True)
        backup_path = self.settings.backup_dir / (
            f"tc_management_{datetime.now():%Y%m%d_%H%M%S}.sqlite3"
        )
        with sqlite3.connect(database_path) as source, sqlite3.connect(
            backup_path
        ) as destination:
            source.backup(destination)
        with self.session_factory() as session:
            self._log(session, user.id, "BACKUP_CREATED", f"Backup: {backup_path.name}")
            session.commit()
        return {"path": str(backup_path)}

    def users(self, user_id: int) -> list[dict]:
        self._require(user_id, {"administrator"})
        with self.session_factory() as session:
            return [
                self._user_data(user)
                for user in session.scalars(
                    select(User).options(joinedload(User.role)).order_by(User.username)
                ).unique()
            ]

    def create_user(self, user_id: int, data: dict) -> dict:
        actor = self._require(user_id, {"administrator"})
        username = str(data.get("username", "")).strip().casefold()
        display_name = str(data.get("display_name", "")).strip()
        password = str(data.get("password", ""))
        role_code = str(data.get("role", ""))
        if not username or len(username) > 80:
            raise DeskError("Enter a username of at most 80 characters.")
        if not display_name or len(display_name) > 120:
            raise DeskError("Enter a name of at most 120 characters.")
        if len(password) < 12:
            raise DeskError("Use a password with at least 12 characters.")
        if role_code not in ROLE_NAMES:
            raise DeskError("Choose a valid account role.")
        with self.session_factory() as session:
            role = session.scalar(select(Role).where(Role.code == role_code))
            if role is None:
                raise DeskError("The selected role is unavailable.")
            user = User(
                username=username,
                display_name=display_name,
                password_hash=self._password_hasher.hash(password),
                role=role,
            )
            session.add(user)
            try:
                session.flush()
            except IntegrityError as error:
                raise DeskError("That username is already in use.") from error
            self._log(session, actor.id, "CRUD", f"Created {role.name} user {username}")
            session.commit()
            return self._user_data(user)

    def set_user_active(self, actor_id: int, target_id: int, active: bool) -> None:
        actor = self._require(actor_id, {"administrator"})
        with self.session_factory() as session:
            user = session.get(User, target_id)
            if user is None:
                raise DeskError("The selected user no longer exists.")
            if user.id == actor.id and not active:
                raise DeskError("You cannot deactivate the signed-in account.")
            user.is_active = active
            self._log(
                session,
                actor.id,
                "CRUD",
                f"{'Activated' if active else 'Deactivated'} user {user.username}",
            )
            session.commit()

    def validate_import(self, user_id: int, workbook_path: Path) -> dict:
        user = self._require(user_id, {"data_entry"})
        workbook_path = Path(workbook_path)
        if workbook_path.suffix.casefold() != ".xlsx":
            raise DeskError("Select an .xlsx workbook.")
        try:
            workbook = load_workbook(workbook_path, read_only=True, data_only=True)
        except (OSError, ValueError) as error:
            raise DeskError("The selected Excel workbook could not be opened.") from error
        worksheet = workbook.active
        rows = worksheet.iter_rows(values_only=True)
        headers = next(rows, ())
        normalized_headers = tuple(
            str(item).strip() if item is not None else "" for item in headers
        )
        if normalized_headers != STAGE_ONE_FIELDS:
            workbook.close()
            raise DeskError("Use the exact 17-column TC student import template.")
        data_rows = list(rows)
        workbook.close()
        with self.session_factory() as session:
            existing = {
                value.casefold()
                for value in session.scalars(select(Student.admission_number))
            }
            results = []
            seen: set[str] = set()
            for row_number, row in enumerate(data_rows, start=2):
                if not any(value is not None and str(value).strip() for value in row):
                    continue
                payload = dict(zip(STAGE_ONE_FIELDS, row))
                errors = []
                try:
                    normalized = self._normalize_student(payload)
                except DeskError as error:
                    normalized = None
                    errors.append(str(error))
                if normalized is not None:
                    admission = normalized["admission_number"].casefold()
                    if admission in existing or admission in seen:
                        errors.append("Duplicate admission number.")
                    seen.add(admission)
                    normalized = {
                        key: value.isoformat() if isinstance(value, date) else value
                        for key, value in normalized.items()
                    }
                results.append(
                    {
                        "row": row_number,
                        "admission_number": (
                            normalized["admission_number"] if normalized else ""
                        ),
                        "student_name": (
                            normalized["full_name"] if normalized else ""
                        ),
                        "community": (
                            normalized["community_category"] if normalized else ""
                        ),
                        "errors": errors,
                        "data": normalized,
                    }
                )
            batch = ImportBatch(
                source_name=workbook_path.name,
                status="Validated",
                row_count=len(results),
                imported_by=user.id,
                results=results,
            )
            session.add(batch)
            session.flush()
            self._log(
                session,
                user.id,
                "IMPORT_VALIDATED",
                f"Validated {len(results)} rows from {workbook_path.name}",
            )
            session.commit()
            return {"batch_id": batch.id, "rows": self._import_rows(results)}

    def commit_import(self, user_id: int, batch_id: int) -> dict:
        user = self._require(user_id, {"data_entry"})
        with self.session_factory() as session:
            batch = session.get(ImportBatch, batch_id)
            if batch is None or batch.imported_by != user.id:
                raise DeskError("The selected import batch is unavailable.")
            if batch.status != "Validated":
                raise DeskError("This import batch has already been committed.")
            valid_rows = [
                item for item in batch.results if not item["errors"] and item["data"]
            ]
            for item in valid_rows:
                self._save_student(
                    session,
                    self._normalize_student(item["data"]),
                )
            batch.status = "Imported"
            self._log(
                session,
                user.id,
                "IMPORT_COMMITTED",
                f"Imported {len(valid_rows)} students from {batch.source_name}",
            )
            session.commit()
            return {"imported": len(valid_rows)}

    def save_import_template(self, file_path: Path) -> Path:
        target = Path(file_path)
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Students"
        sheet.append(STAGE_ONE_FIELDS)
        for cell in sheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="202124")
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = f"A1:Q1"
        for column, title in enumerate(STAGE_ONE_FIELDS, start=1):
            sheet.column_dimensions[chr(64 + column)].width = max(16, len(title) + 2)
        workbook.save(target)
        return target

    def _student_by_admission(self, admission_number: str) -> Student | None:
        with self.session_factory() as session:
            student = session.scalar(
                select(Student)
                .options(
                    joinedload(Student.course),
                    joinedload(Student.academic).joinedload(StudentAcademic.course),
                    joinedload(Student.community_record),
                    joinedload(Student.identification_marks),
                )
                .where(
                    Student.admission_number
                    == str(admission_number).strip().upper()
                )
            )
            if student is not None:
                session.expunge(student)
            return student

    def _normalize_student(self, data: dict) -> dict:
        def field(name: str, header: str | None = None) -> str:
            value = data.get(name, data.get(header or "", ""))
            return str(value).strip() if value is not None else ""

        dob_value = data.get("date_of_birth", data.get("Date of Birth", ""))
        admission_date_value = data.get(
            "date_of_admission",
            data.get("Date of Admission", ""),
        )
        admission = field("admission_number", "Admission No").upper()
        name = field("full_name", "Student Name").upper()
        parent = field("parent_name", "Father or Mother Name").upper()
        course_name = field("course_name", "Courses Offered")
        duration = field("course_duration", "Course Duration")
        required = {
            "Admission No": admission,
            "Student Name": name,
            "Father or Mother Name": parent,
            "Nationality": field("nationality", "Nationality"),
            "Religion": field("religion", "Religion"),
            "Sex": field("sex", "Sex").upper(),
            "Date of Birth": dob_value,
            "Date of Admission": admission_date_value,
            "Class Admitted": field("class_admitted", "Class Admitted"),
            "Courses Offered": course_name,
            "Part-I Language": field("part_i_language", "Part-I Language"),
            "Medium of Instruction": field(
                "medium", "Medium of Instruction"
            ).upper(),
            "Course Duration": duration,
        }
        missing = [label for label, value in required.items() if not value]
        if missing:
            raise DeskError("Required: " + ", ".join(missing))
        if len(admission) > 40 or len(name) > 160 or len(parent) > 160:
            raise DeskError("Admission number, student name, or parent name is too long.")
        community = field("community_category", "Community Category").upper()
        if community not in COMMUNITY_CATEGORIES:
            raise DeskError("Choose a valid community category.")
        sex = required["Sex"]
        if sex not in {"FEMALE", "MALE", "OTHER"}:
            raise DeskError("Sex must be FEMALE, MALE, or OTHER.")
        medium = required["Medium of Instruction"]
        if medium not in {"ENGLISH", "TAMIL"}:
            raise DeskError("Medium must be ENGLISH or TAMIL.")
        try:
            dob = _parse_date(required["Date of Birth"])
            admission_date = _parse_date(required["Date of Admission"])
        except (TypeError, ValueError) as error:
            raise DeskError("Dates must use YYYY-MM-DD format.") from error
        if dob > date.today() or admission_date < dob:
            raise DeskError("Enter valid birth and admission dates.")
        year_match = re.fullmatch(r"(\d{4})\s*-\s*(\d{4})", duration)
        if year_match is None or int(year_match.group(2)) <= int(year_match.group(1)):
            raise DeskError("Course Duration must use a year range such as 2024-2026.")
        program = field("program_level", "Program Level").upper()
        if program not in {"UG", "PG"}:
            program = "PG" if course_name.casefold().startswith(("m.", "m ")) else "UG"
        return {
            "student_id": (
                int(field("student_id", "student_id"))
                if field("student_id", "student_id").isdigit()
                else None
            ),
            "admission_number": admission,
            "full_name": name,
            "parent_name": parent,
            "nationality": required["Nationality"].upper(),
            "religion": required["Religion"].upper(),
            "caste": field("caste", "Caste").upper(),
            "community_category": community,
            "sex": sex,
            "date_of_birth": dob,
            "id_mark_1": field("id_mark_1", "ID Mark 1"),
            "id_mark_2": field("id_mark_2", "ID Mark 2"),
            "date_of_admission": admission_date,
            "class_admitted": required["Class Admitted"].upper(),
            "course_name": course_name,
            "program_level": program,
            "part_i_language": required["Part-I Language"].upper(),
            "medium": medium,
            "course_duration": f"{int(year_match.group(1))}-{int(year_match.group(2))}",
            "admission_year": admission_date.year,
        }

    def _save_student(self, session: Session, data: dict) -> Student:
        course = session.scalar(
            select(Course).where(Course.course_name == data["course_name"])
        )
        start, end = (int(part) for part in data["course_duration"].split("-"))
        duration_years = end - start
        if course is None:
            course = Course(
                course_name=data["course_name"],
                duration_years=duration_years,
                program_level=data["program_level"],
            )
            session.add(course)
            session.flush()
        elif course.program_level != data["program_level"]:
            raise DeskError("The selected course is configured for another program level.")

        student = (
            session.get(Student, data["student_id"])
            if data.get("student_id") is not None
            else None
        )
        existing_by_admission = session.scalar(
            select(Student).where(
                Student.admission_number == data["admission_number"]
            )
        )
        if existing_by_admission is not None and (
            student is None or existing_by_admission.id != student.id
        ):
            raise DeskError("That admission number is already in use.")
        if data.get("student_id") is not None and student is None:
            raise DeskError("The selected student no longer exists.")
        if student is None:
            student = Student(admission_number=data["admission_number"])
        student.full_name = data["full_name"]
        student.father_name = data["parent_name"]
        student.mother_name = None
        student.community = data["community_category"]
        student.sex = data["sex"]
        student.date_of_birth = data["date_of_birth"]
        student.course_id = course.id
        student.batch_year = data["admission_year"]
        student.academic = StudentAcademic(
            admission_year=data["admission_year"],
            program_level=data["program_level"],
            course=course,
            parent_name=data["parent_name"],
            nationality=data["nationality"],
            religion=data["religion"],
            caste=data["caste"],
            sex=data["sex"],
            date_of_birth=data["date_of_birth"],
            date_of_admission=data["date_of_admission"],
            class_admitted=data["class_admitted"],
            part_i_language=data["part_i_language"],
            medium=data["medium"],
            course_duration=data["course_duration"],
        )
        student.community_record = StudentCommunity(
            category=data["community_category"]
        )
        student.identification_marks = IdentificationMarks(
            mark_1=data["id_mark_1"],
            mark_2=data["id_mark_2"],
        )
        session.add(student)
        session.flush()
        return student

    def _normalize_tc_details(self, data: dict, academic: StudentAcademic) -> dict:
        try:
            fields = {
                "class_at_leaving": str(data["class_at_leaving"]).strip().upper(),
                "fees_paid": str(data["fees_paid"]).strip().upper() == "YES",
                "scholarship": str(data.get("scholarship", "")).strip() or "---",
                "medical_inspection": str(
                    data.get("medical_inspection", "")
                ).strip() or "---",
                "date_of_leaving": _parse_date(data["date_of_leaving"]),
                "conduct": str(data["conduct"]).strip().upper(),
                "application_date": _parse_date(data["application_date"]),
                "issue_date": _parse_date(data["issue_date"]),
            }
        except (KeyError, ValueError, TypeError) as error:
            raise DeskError("Complete all 8 TC fields using valid dates.") from error
        if not fields["class_at_leaving"] or not fields["conduct"]:
            raise DeskError("Class at Leaving and Conduct are required.")
        if fields["application_date"] > fields["issue_date"]:
            raise DeskError("Application date cannot be after the issue date.")
        if fields["date_of_leaving"] < academic.date_of_admission:
            raise DeskError("Date of leaving cannot be before admission.")
        if fields["date_of_leaving"] > fields["issue_date"]:
            raise DeskError("Date of issue cannot be before leaving.")
        if str(data.get("fees_paid", "")).strip().upper() not in {"YES", "NO"}:
            raise DeskError("Fees Paid must be YES or NO.")
        return fields

    def _student_data(self, student: Student) -> dict:
        academic = student.academic
        marks = student.identification_marks
        community = student.community_record
        course = academic.course if academic else student.course
        return {
            "id": student.id,
            "admission_number": student.admission_number,
            "full_name": student.full_name,
            "parent_name": (
                academic.parent_name
                if academic
                else (student.father_name or student.mother_name or "")
            ),
            "nationality": academic.nationality if academic else "INDIAN",
            "religion": academic.religion if academic else "",
            "caste": academic.caste if academic else "",
            "community_category": (
                community.category
                if community
                else (student.community or "OC")
            ),
            "sex": academic.sex if academic else (student.sex or ""),
            "date_of_birth": (
                academic.date_of_birth.isoformat()
                if academic
                else (student.date_of_birth.isoformat() if student.date_of_birth else "")
            ),
            "id_mark_1": marks.mark_1 if marks else "",
            "id_mark_2": marks.mark_2 if marks else "",
            "date_of_admission": (
                academic.date_of_admission.isoformat()
                if academic
                else ""
            ),
            "class_admitted": academic.class_admitted if academic else "",
            "course_name": course.course_name if course else "",
            "program_level": (
                academic.program_level if academic else (course.program_level if course else "UG")
            ),
            "part_i_language": academic.part_i_language if academic else "",
            "medium": academic.medium if academic else "",
            "course_duration": (
                academic.course_duration
                if academic
                else (
                    f"{student.batch_year}-{student.batch_year + course.duration_years}"
                    if course
                    else ""
                )
            ),
            "photo_path": str(self._photo_path(student)) if self._photo_path(student) else "",
        }

    def _tc_data(self, record: TCRecord) -> dict:
        snapshot = record.issuance_snapshot
        detail = record.details
        return {
            "id": record.id,
            "serial": record.serial_number,
            "admission_number": snapshot.get("admission_number", ""),
            "student_name": snapshot.get("full_name", record.student.full_name),
            "course_name": snapshot.get("course_name", ""),
            "date": detail.issue_date.isoformat() if detail else "",
            "status": record.status,
            "class_at_leaving": detail.class_at_leaving if detail else "",
            "fees_paid": "YES" if detail and detail.fees_paid else "NO",
            "conduct": detail.conduct if detail else "",
            "cancellation_reason": record.cancellation_reason or "",
            "pdf_path": record.pdf_path or "",
        }

    @staticmethod
    def _user_data(user: User) -> dict:
        return {
            "id": user.id,
            "username": user.username,
            "display_name": user.display_name or user.username,
            "role": user.role.code if user.role else "administrator",
            "role_name": user.role.name if user.role else "Administrator",
            "is_active": user.is_active,
        }

    @staticmethod
    def _import_rows(rows: list[dict]) -> list[dict]:
        return [
            {key: item[key] for key in ("row", "admission_number", "student_name", "community", "errors")}
            for item in rows
        ]

    @staticmethod
    def _log(session: Session, user_id: int | None, event: str, details: str) -> None:
        session.add(
            ActivityLog(
                user_id=user_id,
                event_type=event,
                details=details,
            )
        )

    def _require(self, user_id: int, allowed: set[str]) -> User:
        with self.session_factory() as session:
            user = session.scalar(
                select(User).options(joinedload(User.role)).where(
                    User.id == user_id,
                    User.is_active.is_(True),
                )
            )
            if user is None or user.role is None:
                raise DeskError("Sign in again to continue.")
            if user.role.code not in allowed:
                raise DeskError("Your account is not permitted to perform this action.")
            session.expunge(user)
            return user

    def _student_file_folder(
        self,
        student: Student,
        generated: bool = False,
        year: int | None = None,
    ) -> Path:
        academic = student.academic
        course = academic.course if academic else student.course
        folder_year = (
            year
            if year is not None
            else (academic.admission_year if academic else student.batch_year)
        )
        program = academic.program_level if academic else (course.program_level if course else "UG")
        course_name = course.course_name if course else "Unassigned"
        base = self.settings.generated_tc_dir if generated else self.settings.photos_dir
        return base / str(folder_year) / program / _safe_file_name(course_name)

    def _photo_path(self, student: Student) -> Path | None:
        base = self._student_file_folder(student)
        for suffix in (".jpg", ".jpeg", ".png"):
            candidate = base / f"{student.admission_number}{suffix}"
            if candidate.is_file():
                return candidate
        return None

    @staticmethod
    def _chart_data(issued: list[TCRecord], period: str) -> list[dict]:
        today = date.today()
        if period == "year":
            buckets = [(year, str(year)) for year in range(today.year - 5, today.year + 1)]
            key_for = lambda item: item.issued_at.year if item.issued_at else item.details.issue_date.year
        elif period == "day":
            buckets = [(hour, f"{hour:02}:00") for hour in range(8, 18, 2)]
            key_for = lambda item: item.issued_at.hour if item.issued_at else item.details.issue_date.hour
        else:
            count = 6 if period == "month" else 6
            if period == "week":
                monday = today.fromordinal(today.toordinal() - today.weekday())
                buckets = [
                    (monday.fromordinal(monday.toordinal() + offset * 7), f"W{offset + 1}")
                    for offset in range(-5, 1)
                ]
                key_for = lambda item: (
                    item.issued_at.date() if item.issued_at else item.details.issue_date
                )
            else:
                months = []
                year, month = today.year, today.month
                for _ in range(count):
                    months.append(((year, month), date(year, month, 1).strftime("%b")))
                    month -= 1
                    if month == 0:
                        year -= 1
                        month = 12
                buckets = list(reversed(months))
                key_for = lambda item: (
                    item.issued_at.year if item.issued_at else item.details.issue_date.year,
                    item.issued_at.month if item.issued_at else item.details.issue_date.month,
                )
        results = []
        for key, label in buckets:
            if period == "year":
                total = sum(key_for(item) == key for item in issued)
            elif period == "day":
                total = sum(
                    item.details.issue_date == today
                    and item.issued_at is not None
                    and key <= item.issued_at.hour < key + 2
                    for item in issued
                )
            elif period == "week":
                total = sum(
                    (item.issued_at.date() if item.issued_at else item.details.issue_date)
                    >= key
                    and (item.issued_at.date() if item.issued_at else item.details.issue_date)
                    < key.fromordinal(key.toordinal() + 7)
                    for item in issued
                )
            else:
                total = sum(key_for(item) == key for item in issued)
            results.append({"label": label, "value": total})
        return results

    @staticmethod
    def _calendar_data(records: list[TCRecord]) -> list[dict]:
        today = date.today()
        monday = today.fromordinal(today.toordinal() - today.weekday())
        dates = [monday.fromordinal(monday.toordinal() + offset) for offset in range(5)]
        return [
            {
                "day": item.strftime("%a"),
                "date": item.day,
                "count": sum(
                    record.details.issue_date == item
                    for record in records
                    if record.details is not None
                ),
            }
            for item in dates
        ]


def _parse_date(value) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value).strip())


def _academic_year_bounds(value: str, fallback_year: int, duration: int) -> tuple[int, int]:
    match = re.fullmatch(r"(\d{4})-(\d{4})", value)
    if match:
        return int(match.group(1)), int(match.group(2))
    return fallback_year, fallback_year + duration


def _safe_file_name(value: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value.strip())
    return cleaned.rstrip(". ")[:100] or "unnamed"
