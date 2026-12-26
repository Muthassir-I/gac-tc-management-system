"""Generate transfer certificates from the college Word template."""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
import os
from datetime import date, datetime
from dataclasses import dataclass
from pathlib import Path

from docx import Document
from docx.opc.exceptions import PackageNotFoundError
from docx.table import _Cell
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, joinedload, sessionmaker

from app.models import CertificateRecord, Course, Student


LEGACY_TAMIL_FONT = "KrutiTamil180"
INSTALLED_TAMIL_FONT = "Tamil"
COMMUNITY_CATEGORIES = (
    "Adi Dravidar (Scheduled Caste)",
    "Scheduled Tribe",
    "Backward Class",
    "Most Backward Class",
    "Converted to Christianity from Scheduled Caste",
    "Denotified Tribes",
)


class CertificateError(Exception):
    """Raised when certificate data or document generation is invalid."""


@dataclass(frozen=True)
class CertificateDetails:
    serial_number: str
    parent_name: str
    nationality: str
    religion: str
    caste: str
    community_category: str
    community: str
    sex: str
    date_of_birth: date
    date_of_birth_words: str
    personal_mark_1: str
    personal_mark_2: str
    admission_date: date
    class_at_admission: str
    class_at_leaving: str
    main_course: str
    ancillary_course: str
    first_language: str
    medium: str
    fees_paid: bool
    scholarship: str
    medical_inspection: str
    date_left: date
    conduct: str
    application_date: date
    issue_date: date


@dataclass(frozen=True)
class GeneratedCertificate:
    docx_path: Path
    pdf_path: Path


class CertificateService:
    def __init__(
        self,
        template_path: Path,
        output_dir: Path,
        session_factory: sessionmaker[Session] | None = None,
    ) -> None:
        self.template_path = Path(template_path)
        self.output_dir = Path(output_dir)
        self._session_factory = session_factory

    def history(self, limit: int | None = None) -> list[CertificateRecord]:
        if self._session_factory is None:
            return []
        statement = (
            select(CertificateRecord)
            .options(joinedload(CertificateRecord.student))
            .order_by(CertificateRecord.generated_at.desc(), CertificateRecord.id.desc())
        )
        if limit is not None:
            statement = statement.limit(limit)
        with self._session_factory() as session:
            return list(session.scalars(statement).unique().all())

    def dashboard_counts(self) -> tuple[int, int, int, int]:
        if self._session_factory is None:
            return 0, 0, 0, 0
        with self._session_factory() as session:
            student_count = session.scalar(select(func.count()).select_from(Student)) or 0
            course_count = session.scalar(
                select(func.count()).select_from(Course)
            ) or 0
            certificate_count = session.scalar(
                select(func.count()).select_from(CertificateRecord)
            ) or 0
            today_count = session.scalar(
                select(func.count())
                .select_from(CertificateRecord)
                .where(
                    func.date(CertificateRecord.generated_at)
                    == date.today().isoformat()
                )
            ) or 0
            return student_count, course_count, certificate_count, today_count

    def monthly_volume(self, months: int = 6) -> list[tuple[str, int]]:
        if self._session_factory is None:
            return []
        from datetime import datetime

        today = date.today()
        current_month = today.replace(day=1)
        month_keys: list[tuple[int, int]] = []
        year, month = current_month.year, current_month.month
        for _ in range(months):
            month_keys.append((year, month))
            month -= 1
            if month == 0:
                year -= 1
                month = 12
        month_keys.reverse()

        with self._session_factory() as session:
            records = session.scalars(
                select(CertificateRecord.generated_at)
            ).all()
        counts = {key: 0 for key in month_keys}
        for generated_at in records:
            if isinstance(generated_at, datetime):
                key = (generated_at.year, generated_at.month)
                if key in counts:
                    counts[key] += 1
        return [
            (date(year, month, 1).strftime("%b"), counts[(year, month)])
            for year, month in month_keys
        ]

    def generate(
        self,
        student: Student,
        details: CertificateDetails,
    ) -> GeneratedCertificate:
        self._validate(student, details)
        if not self.template_path.is_file():
            raise CertificateError(
                "The original TC template was not found. Set TCMS_TEMPLATE_PATH "
                "or place 'PG TC FORMAT 2026.docx' in the project folder."
            )
        if student.course is None:
            raise CertificateError("The student must have a course assigned.")

        try:
            self.output_dir.mkdir(parents=True, exist_ok=True)
        except (OSError, SQLAlchemyError) as error:
            raise CertificateError(
                f"The certificate output folder is not writable: {self.output_dir}"
            ) from error

        safe_serial = _safe_filename(details.serial_number)
        safe_admission = _safe_filename(student.admission_number)
        stem = f"TC_{safe_serial}_{safe_admission}"
        docx_path = self.output_dir / f"{stem}.docx"
        pdf_path = self.output_dir / f"{stem}.pdf"
        serial_prefix = f"TC_{safe_serial}_"
        if (
            docx_path.exists()
            or pdf_path.exists()
            or any(
                path.stem.startswith(serial_prefix)
                for extension in ("docx", "pdf")
                for path in self.output_dir.glob(f"TC_*.{extension}")
            )
        ):
            raise CertificateError(
                "A certificate with this serial number already exists. "
                "Choose a different serial number."
            )

        try:
            with tempfile.TemporaryDirectory(
                prefix="tc-generation-",
                dir=self.output_dir,
            ) as temporary_directory:
                temporary_dir = Path(temporary_directory)
                temporary_docx = temporary_dir / f"{stem}.docx"
                temporary_pdf = temporary_dir / f"{stem}.pdf"
                try:
                    document = Document(self.template_path)
                except (OSError, PackageNotFoundError) as error:
                    raise CertificateError(
                        "The selected TC template could not be opened as a Word document."
                    ) from error
                self._fill_document(document, student, details)
                try:
                    document.save(temporary_docx)
                except OSError as error:
                    raise CertificateError(
                        "The generated Word certificate could not be saved."
                    ) from error
                self._convert_to_pdf(temporary_docx, temporary_dir)
                if not temporary_pdf.is_file() or temporary_pdf.stat().st_size == 0:
                    raise CertificateError("LibreOffice did not produce a PDF certificate.")

                temporary_docx.replace(docx_path)
                temporary_pdf.replace(pdf_path)
        except OSError as error:
            docx_path.unlink(missing_ok=True)
            pdf_path.unlink(missing_ok=True)
            raise CertificateError(
                "The certificate files could not be saved to the output folder."
            ) from error

        if self._session_factory is not None:
            try:
                with self._session_factory() as session:
                    session.add(
                        CertificateRecord(
                            serial_number=details.serial_number.strip(),
                            student_id=student.id,
                            student_name=student.full_name,
                            course_name=student.course.name,
                            issue_date=details.issue_date,
                            generated_at=datetime.now(),
                            docx_path=str(docx_path),
                            pdf_path=str(pdf_path),
                        )
                    )
                    session.commit()
            except IntegrityError as error:
                docx_path.unlink(missing_ok=True)
                pdf_path.unlink(missing_ok=True)
                raise CertificateError(
                    "This certificate serial number is already recorded."
                ) from error
            except OSError as error:
                docx_path.unlink(missing_ok=True)
                pdf_path.unlink(missing_ok=True)
                raise CertificateError(
                    "The certificate history could not be saved."
                ) from error

        return GeneratedCertificate(docx_path=docx_path, pdf_path=pdf_path)

    @staticmethod
    def _validate(student: Student, details: CertificateDetails) -> None:
        if student.id is None or not student.admission_number.strip():
            raise CertificateError("Save the student record before generating a TC.")
        if not details.serial_number.strip():
            raise CertificateError("Enter the certificate serial number.")
        if len(details.serial_number.strip()) > 30:
            raise CertificateError("Serial numbers must be 30 characters or fewer.")

        required_fields = {
            "Parent or guardian name": details.parent_name,
            "Nationality": details.nationality,
            "Student name": student.full_name,
            "Sex": details.sex,
            "Date of birth in words": details.date_of_birth_words,
            "First personal identification mark": details.personal_mark_1,
            "Second personal identification mark": details.personal_mark_2,
            "Class at admission": details.class_at_admission,
            "Class at leaving": details.class_at_leaving,
            "Main course": details.main_course,
            "First language": details.first_language,
            "Medium of instruction": details.medium,
            "Scholarship details": details.scholarship,
            "Medical inspection details": details.medical_inspection,
            "Conduct and character": details.conduct,
        }
        for label, value in required_fields.items():
            if not value.strip():
                raise CertificateError(f"Enter {label.lower()}.")
        if not isinstance(details.fees_paid, bool):
            raise CertificateError("Choose whether all fees have been paid.")

        length_limits = {
            "Parent or guardian name": (details.parent_name, 160),
            "Nationality": (details.nationality, 40),
            "Religion": (details.religion, 60),
            "Caste": (details.caste, 100),
            "Community": (details.community, 100),
            "Sex": (details.sex, 30),
            "Date of birth in words": (details.date_of_birth_words, 120),
            "First personal identification mark": (details.personal_mark_1, 120),
            "Second personal identification mark": (details.personal_mark_2, 120),
            "Class at admission": (details.class_at_admission, 80),
            "Class at leaving": (details.class_at_leaving, 80),
            "Main course": (details.main_course, 120),
            "Ancillary course": (details.ancillary_course, 120),
            "First language": (details.first_language, 60),
            "Medium": (details.medium, 60),
            "Scholarship details": (details.scholarship, 120),
            "Medical inspection details": (details.medical_inspection, 120),
            "Conduct and character": (details.conduct, 80),
        }
        for label, (value, limit) in length_limits.items():
            if len(value.strip()) > limit:
                raise CertificateError(f"{label} must be {limit} characters or fewer.")

        today = date.today()
        if details.date_of_birth > today:
            raise CertificateError("Date of birth cannot be in the future.")
        if details.admission_date < details.date_of_birth:
            raise CertificateError("Admission date cannot be before date of birth.")
        if details.date_left < details.admission_date:
            raise CertificateError("College leaving date cannot be before admission.")
        if details.application_date > details.issue_date:
            raise CertificateError("Application date cannot be after the issue date.")
        if details.date_left > details.issue_date:
            raise CertificateError("Issue date cannot be before the leaving date.")
        if details.community_category and (
            details.community_category not in COMMUNITY_CATEGORIES
        ):
            raise CertificateError("Choose a community category from the list.")

    def _fill_document(
        self,
        document,
        student: Student,
        details: CertificateDetails,
    ) -> None:
        if len(document.tables) < 4:
            raise CertificateError(
                "The selected Word template does not match the expected TC layout."
            )
        if (
            len(document.tables[0].rows) < 18
            or len(document.tables[1].rows) < 10
            or len(document.tables[2].rows) < 2
        ):
            raise CertificateError(
                "The selected Word template is missing expected certificate fields."
            )

        for paragraph in _iter_document_paragraphs(document):
            for run in paragraph.runs:
                if run.font.name == LEGACY_TAMIL_FONT:
                    run.font.name = INSTALLED_TAMIL_FONT

        serial_paragraph = document.paragraphs[6]
        if len(serial_paragraph.runs) < 12:
            raise CertificateError(
                "The template serial-number line has an unexpected format."
            )
        academic_end_year = student.batch_year + student.course.duration_years
        serial_paragraph.runs[3].text = f". {details.serial_number.strip()}"
        serial_paragraph.runs[4].text = f"/{student.batch_year % 100:02d}"
        serial_paragraph.runs[5].text = f"-{academic_end_year % 100:02d}"
        serial_paragraph.runs[11].text = (
            f"dmission No. {student.admission_number.strip()}"
        )

        first = document.tables[0]
        parent_name = details.parent_name.strip().upper()
        name_in_block_letters = student.full_name.strip().upper()
        values = {
            (2, 3): name_in_block_letters,
            (3, 3): parent_name,
            (4, 3): _joined_value(
                details.nationality,
                details.religion,
                details.caste,
            ),
            (5, 3): "YES" if details.community_category else "NO",
            (12, 3): details.sex.strip().upper(),
            (13, 3): (
                f"{details.date_of_birth:%d-%m-%Y} "
                f"({details.date_of_birth_words.strip().upper()})"
            ),
            (14, 3): (
                f"1) {details.personal_mark_1.strip()}\n"
                f"2) {details.personal_mark_2.strip()}"
            ),
            (15, 3): (
                f"{details.admission_date:%d-%m-%Y} "
                f"{details.class_at_admission.strip()}"
            ),
            (16, 3): details.class_at_leaving.strip(),
            (17, 3): _joined_value(details.main_course, details.ancillary_course),
        }
        for (row, column), value in values.items():
            _set_cell_text(first.cell(row, column), value)

        category_row = {
            "Adi Dravidar (Scheduled Caste)": 6,
            "Scheduled Tribe": 6,
            "Backward Class": 7,
            "Most Backward Class": 8,
            "Converted to Christianity from Scheduled Caste": 9,
            "Denotified Tribes": 10,
        }.get(details.community_category)
        for row in range(6, 11):
            _set_cell_text(first.cell(row, 3), "YES" if row == category_row else "")
        _set_cell_text(first.cell(11, 3), details.community.strip())

        second = document.tables[1]
        second_values = {
            (0, 3): details.first_language.strip().upper(),
            (1, 3): details.medium.strip().upper(),
            (2, 3): "YES" if details.fees_paid else "NO",
            (3, 3): details.scholarship.strip(),
            (4, 3): details.medical_inspection.strip(),
            (5, 3): f"{details.date_left:%d-%m-%Y}",
            (6, 3): details.conduct.strip().upper(),
            (7, 3): f"{details.application_date:%d-%m-%Y}",
            (8, 3): f"{details.issue_date:%d-%m-%Y}",
            (9, 3): f"{student.batch_year}-{academic_end_year}",
        }
        for (row, column), value in second_values.items():
            _set_cell_text(second.cell(row, column), value)

        course_study = document.tables[2]
        _set_cell_text(course_study.cell(1, 1), f"{student.batch_year}-{academic_end_year}")
        _set_cell_text(course_study.cell(1, 2), details.class_at_leaving.strip())
        _set_cell_text(course_study.cell(1, 3), details.first_language.strip().upper())
        _set_cell_text(course_study.cell(1, 4), details.medium.strip().upper())

    @staticmethod
    def _convert_to_pdf(document_path: Path, output_dir: Path) -> None:
        executable = _find_soffice()
        if executable is None:
            raise CertificateError(
                "LibreOffice was not found. Install it or add soffice.exe to PATH."
            )

        with tempfile.TemporaryDirectory(
            prefix="lo-profile-",
            dir=output_dir,
        ) as profile_directory:
            profile_uri = Path(profile_directory).as_uri()
            try:
                result = subprocess.run(
                    [
                        str(executable),
                        f"-env:UserInstallation={profile_uri}",
                        "--headless",
                        "--convert-to",
                        "pdf:writer_pdf_Export",
                        "--outdir",
                        str(output_dir),
                        str(document_path),
                    ],
                    capture_output=True,
                    text=True,
                    timeout=120,
                    check=False,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            except subprocess.TimeoutExpired as error:
                raise CertificateError(
                    "LibreOffice timed out while converting the certificate to PDF."
                ) from error
            except OSError as error:
                raise CertificateError(
                    f"LibreOffice could not be started: {error}"
                ) from error
            if result.returncode != 0:
                message = result.stderr.strip() or result.stdout.strip()
                raise CertificateError(
                    f"LibreOffice could not convert the certificate to PDF. {message}"
                )


def _find_soffice() -> Path | None:
    path = shutil.which("soffice.exe") or shutil.which("soffice")
    if path:
        return Path(path)
    for variable in ("ProgramFiles", "ProgramFiles(x86)"):
        configured_directory = os.environ.get(variable)
        if not configured_directory:
            continue
        program_files = Path(configured_directory)
        candidate = program_files / "LibreOffice" / "program" / "soffice.exe"
        if candidate.is_file():
            return candidate
    return None


def _safe_filename(value: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", value.strip()).strip("._")
    return safe or "certificate"


def _joined_value(*values: str) -> str:
    return " ".join(value.strip() for value in values if value.strip()) or "-"


def _set_cell_text(cell: _Cell, value: str) -> None:
    paragraph = cell.paragraphs[0] if cell.paragraphs else cell.add_paragraph()
    runs = paragraph.runs
    if runs:
        first_run = runs[0]
        first_run.text = value
        first_run.font.name = "Arial"
        for run in runs[1:]:
            run.text = ""
    else:
        run = paragraph.add_run(value)
        run.font.name = "Arial"
    for extra_paragraph in cell.paragraphs[1:]:
        for run in extra_paragraph.runs:
            run.text = ""


def _iter_document_paragraphs(container):
    seen: set[int] = set()

    def visit(current):
        for paragraph in getattr(current, "paragraphs", ()):
            key = id(paragraph._p)
            if key not in seen:
                seen.add(key)
                yield paragraph
        for table in getattr(current, "tables", ()):
            for row in table.rows:
                for cell in row.cells:
                    yield from visit(cell)

    yield from visit(container)
    for section in container.sections:
        for story in (
            section.header,
            section.first_page_header,
            section.even_page_header,
            section.footer,
            section.first_page_footer,
            section.even_page_footer,
        ):
            yield from visit(story)
