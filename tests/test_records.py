import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy.orm import Session

from app.config import Settings
from app.database import (
    create_database_engine,
    create_session_factory,
    initialize_database,
)
from app.models import Student
from app.services.records import RecordsError, RecordsService


class RecordsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.engine = create_database_engine(
            Settings(data_dir=Path(self.temporary_directory.name)).database_url
        )
        self.addCleanup(self.engine.dispose)
        initialize_database(self.engine)
        self.records = RecordsService(create_session_factory(self.engine))

    def test_course_and_student_create_search_update_and_delete(self) -> None:
        course_id = self.records.save_course("  Computer Science  ", 3)
        student_id = self.records.save_student(
            admission_number=" ADM-101 ",
            full_name="  Student One ",
            father_name=" Parent One ",
            mother_name="",
            community=" Community ",
            sex="Female",
            course_id=course_id,
            batch_year=2025,
            date_of_birth=date(2007, 4, 12),
        )

        matches = self.records.list_students("ADM-101")
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0].full_name, "Student One")
        self.assertEqual(matches[0].father_name, "Parent One")
        self.assertIsNone(matches[0].mother_name)
        self.assertEqual(matches[0].course.name, "Computer Science")
        self.assertEqual(self.records.list_students("Computer")[0].id, student_id)
        self.assertEqual(self.records.list_courses()[0][1], 1)

        self.records.save_student(
            student_id=student_id,
            admission_number="ADM-101",
            full_name="Student Updated",
            course_id=course_id,
            batch_year=2026,
        )
        self.assertEqual(
            self.records.get_student(student_id).full_name,
            "Student Updated",
        )
        with self.assertRaises(RecordsError):
            self.records.delete_course(course_id)

        self.records.delete_student(student_id)
        self.assertEqual(self.records.list_students(), [])
        self.records.delete_course(course_id)
        self.assertEqual(self.records.list_courses(), [])

    def test_duplicate_admission_number_and_invalid_data_are_rejected(self) -> None:
        course_id = self.records.save_course("Arts", 3)
        self.records.save_student(
            admission_number="ADM-102",
            full_name="First Student",
            course_id=course_id,
            batch_year=2024,
        )
        with self.assertRaises(RecordsError):
            self.records.save_student(
                admission_number="ADM-102",
                full_name="Second Student",
                course_id=course_id,
                batch_year=2025,
            )
        with self.assertRaises(RecordsError):
            self.records.save_course("Invalid Duration", 0)
        with self.assertRaises(RecordsError):
            self.records.save_student(
                admission_number="ADM-103",
                full_name="Future Birthday",
                course_id=course_id,
                batch_year=2025,
                date_of_birth=date.today().replace(year=date.today().year + 1),
            )

    def test_student_with_generated_certificate_cannot_be_deleted(self) -> None:
        from app.models import CertificateRecord

        course_id = self.records.save_course("History", 3)
        student_id = self.records.save_student(
            admission_number="ADM-103",
            full_name="Certificate Student",
            course_id=course_id,
            batch_year=2024,
        )
        with Session(self.engine) as session:
            student = session.get(Student, student_id)
            session.add(
                CertificateRecord(
                    serial_number="TC-HISTORY-1",
                    student_id=student_id,
                    student_name=student.full_name,
                    course_name="History",
                    issue_date=date.today(),
                    docx_path="certificate.docx",
                    pdf_path="certificate.pdf",
                )
            )
            session.commit()

        with self.assertRaisesRegex(RecordsError, "generated certificates"):
            self.records.delete_student(student_id)


if __name__ == "__main__":
    unittest.main()
