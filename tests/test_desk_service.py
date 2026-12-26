import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from openpyxl import Workbook
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.database import (
    create_database_engine,
    create_session_factory,
    initialize_database,
)
from app.models import ActivityLog, Student, TCRecord, User
from app.services.desk import DeskError, STAGE_ONE_FIELDS, TCDeskService


class DeskServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.settings = Settings(data_dir=Path(self.temporary_directory.name))
        self.settings.ensure_directories()
        self.engine = create_database_engine(self.settings.database_url)
        self.addCleanup(self.engine.dispose)
        initialize_database(self.engine)
        self.session_factory = create_session_factory(self.engine)
        self.desk = TCDeskService(self.settings, self.session_factory)
        self.admin = self.desk.setup_admin(
            "admin",
            "Administrator",
            "SecureAdminPassword1",
        )
        self.data_entry = self._create_user("data_entry")
        self.officer = self._create_user("tc_officer")
        self.principal = self._create_user("principal")

    def test_excel_import_normalizes_date_cells_and_stores_argon2_hash(self) -> None:
        workbook_path = Path(self.temporary_directory.name) / "students.xlsx"
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(STAGE_ONE_FIELDS)
        sheet.append(
            [
                "ADM-201",
                "STUDENT ONE",
                "PARENT ONE",
                "INDIAN",
                "HINDU",
                "NAIDU",
                "BC",
                "FEMALE",
                date(2005, 1, 2),
                "MOLE ON RIGHT CHEEK",
                "SCAR ON LEFT ARM",
                date(2023, 6, 12),
                "I",
                "B.A. English",
                "TAMIL",
                "ENGLISH",
                "2023-2026",
            ]
        )
        workbook.save(workbook_path)

        validated = self.desk.validate_import(self.data_entry["id"], workbook_path)
        self.assertEqual(validated["rows"][0]["errors"], [])
        imported = self.desk.commit_import(
            self.data_entry["id"],
            validated["batch_id"],
        )
        self.assertEqual(imported["imported"], 1)
        with Session(self.engine) as session:
            student = session.scalar(
                select(Student).where(Student.admission_number == "ADM-201")
            )
            admin = session.scalar(select(User).where(User.username == "admin"))
            events = set(
                session.scalars(
                    select(ActivityLog.event_type).where(
                        ActivityLog.user_id == self.admin["id"]
                    )
                )
            )
            self.assertEqual(student.academic.date_of_birth, date(2005, 1, 2))
            self.assertTrue(admin.password_hash.startswith("$argon2"))
            self.assertIn("LOGIN_SUCCESS", events)

    def test_roles_cannot_bypass_student_and_certificate_permissions(self) -> None:
        self._add_student()
        photo_path = (
            self.settings.photos_dir
            / "2023"
            / "UG"
            / "B.A. English"
            / "ADM-201.png"
        )
        photo_path.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (20, 20), "white").save(photo_path)
        self.assertEqual(
            self.desk.student(self.officer["id"], "ADM-201")["photo_path"],
            str(photo_path),
        )
        with Session(self.engine) as session:
            student = session.scalar(
                select(Student).where(Student.admission_number == "ADM-201")
            )
            student_id = student.id
        with self.assertRaises(DeskError):
            self.desk.history(self.data_entry["id"])
        with self.assertRaises(DeskError):
            self.desk.delete_student(self.data_entry["id"], student_id)
        with self.assertRaises(DeskError):
            self.desk.upload_photo(
                self.data_entry["id"],
                "ADM-201",
                "data:image/jpeg;base64,AA==",
            )

    def test_only_principal_can_issue_or_cancel_with_a_reason(self) -> None:
        self._add_student()
        details = {
            "class_at_leaving": "III",
            "fees_paid": "YES",
            "scholarship": "NONE",
            "medical_inspection": "COMPLETED",
            "date_of_leaving": "2026-04-30",
            "conduct": "GOOD",
            "application_date": "2026-05-01",
            "issue_date": "2026-05-05",
        }
        first = self.desk.prepare_tc(
            self.officer["id"],
            "ADM-201",
            details,
        )
        with self.assertRaises(DeskError):
            self.desk.update_tc(self.admin["id"], first["serial"], "Issued")
        with self.assertRaises(DeskError):
            self.desk.update_tc(self.officer["id"], first["serial"], "Issued")
        with self.assertRaises(DeskError):
            self.desk.update_tc(self.principal["id"], first["serial"], "Cancelled")

        self.desk.update_tc(
            self.principal["id"],
            first["serial"],
            "Cancelled",
            "Application withdrawn",
        )
        with Session(self.engine) as session:
            record = session.scalar(
                select(TCRecord).where(TCRecord.serial_number == first["serial"])
            )
            self.assertEqual(record.status, "Cancelled")
            self.assertEqual(record.cancellation_reason, "Application withdrawn")
            self.assertEqual(record.issuance_snapshot["full_name"], "STUDENT ONE")
            self.assertEqual(
                record.issuance_snapshot["date_of_birth"],
                "2005-01-02",
            )

    def _add_student(self) -> None:
        workbook_path = Path(self.temporary_directory.name) / "student.xlsx"
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(STAGE_ONE_FIELDS)
        sheet.append(
            [
                "ADM-201",
                "STUDENT ONE",
                "PARENT ONE",
                "INDIAN",
                "HINDU",
                "NAIDU",
                "BC",
                "FEMALE",
                date(2005, 1, 2),
                "MOLE ON RIGHT CHEEK",
                "SCAR ON LEFT ARM",
                date(2023, 6, 12),
                "I",
                "B.A. English",
                "TAMIL",
                "ENGLISH",
                "2023-2026",
            ]
        )
        workbook.save(workbook_path)
        batch = self.desk.validate_import(self.data_entry["id"], workbook_path)
        self.desk.commit_import(self.data_entry["id"], batch["batch_id"])

    def _create_user(self, role: str) -> dict:
        return self.desk.create_user(
            self.admin["id"],
            {
                "display_name": role.replace("_", " ").title(),
                "username": role,
                "password": "SecureRolePassword1",
                "role": role,
            },
        )


if __name__ == "__main__":
    unittest.main()
