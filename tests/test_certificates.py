import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from docx import Document
from docx.shared import Pt
from sqlalchemy.orm import Session

from app.config import Settings
from app.database import (
    create_database_engine,
    create_session_factory,
    initialize_database,
)
from app.models import Course, Student
from app.services.certificates import (
    CertificateDetails,
    CertificateError,
    CertificateService,
)


class CertificateServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.root = Path(self.temporary_directory.name)
        self.template_path = self.root / "template.docx"
        self.output_dir = self.root / "output"
        self._create_template(self.template_path)
        self.original_template = self.template_path.read_bytes()
        self.service = CertificateService(self.template_path, self.output_dir)

        self.student = Student(
            id=5,
            admission_number="ADM-005",
            full_name="Test Student",
            father_name="Test Parent",
            sex="Female",
            batch_year=2024,
            course=Course(id=2, name="Computer Science", duration_years=2),
        )
        self.details = CertificateDetails(
            serial_number="TC-101",
            parent_name="Test Parent",
            nationality="Indian",
            religion="Hindu",
            caste="OBC",
            community_category="Backward Class",
            community="Test Community",
            sex="Female",
            date_of_birth=date(2007, 4, 12),
            date_of_birth_words="Twelfth April Two Thousand Seven",
            personal_mark_1="Mole on right cheek",
            personal_mark_2="Scar on left hand",
            admission_date=date(2024, 6, 10),
            class_at_admission="I B.Sc.",
            class_at_leaving="II B.Sc.",
            main_course="Computer Science",
            ancillary_course="Mathematics",
            first_language="Tamil",
            medium="English",
            fees_paid=True,
            scholarship="None",
            medical_inspection="First",
            date_left=date(2026, 4, 10),
            conduct="Good",
            application_date=date(2026, 4, 10),
            issue_date=date(2026, 4, 10),
        )

    def test_fills_template_and_writes_docx_and_pdf_without_changing_source(self) -> None:
        with patch(
            "app.services.certificates._find_soffice",
            return_value=Path("soffice.exe"),
        ), patch(
            "app.services.certificates.subprocess.run",
            side_effect=self._fake_pdf_conversion,
        ):
            result = self.service.generate(self.student, self.details)

        self.assertTrue(result.docx_path.is_file())
        self.assertEqual(result.pdf_path.read_bytes(), b"%PDF-test")
        self.assertEqual(self.template_path.read_bytes(), self.original_template)

        output = Document(result.docx_path)
        self.assertEqual(output.paragraphs[0].runs[0].font.name, "Tamil")
        self.assertIn("TC-101/24-26", output.paragraphs[6].text)
        self.assertIn("Admission No. ADM-005", output.paragraphs[6].text)

        first = output.tables[0]
        self.assertEqual(first.cell(2, 3).text, "TEST STUDENT")
        self.assertEqual(first.cell(3, 3).text, "TEST PARENT")
        self.assertEqual(first.cell(4, 3).text, "Indian Hindu OBC")
        self.assertEqual(first.cell(5, 3).text, "YES")
        self.assertEqual(first.cell(6, 3).text, "")
        self.assertEqual(first.cell(7, 3).text, "YES")
        self.assertEqual(first.cell(11, 3).text, "Test Community")
        self.assertIn("TWELFTH APRIL TWO THOUSAND SEVEN", first.cell(13, 3).text)
        self.assertIn("Mole on right cheek", first.cell(14, 3).text)
        self.assertEqual(first.cell(15, 3).text, "10-06-2024 I B.Sc.")

        second = output.tables[1]
        self.assertEqual(second.cell(2, 3).text, "YES")
        self.assertEqual(second.cell(5, 3).text, "10-04-2026")
        self.assertEqual(second.cell(9, 3).text, "2024-2026")

        course_study = output.tables[2]
        self.assertEqual(course_study.cell(1, 1).text, "2024-2026")
        self.assertEqual(course_study.cell(1, 2).text, "II B.Sc.")
        self.assertFalse(result.docx_path.name.endswith(" "))

    def test_rejects_invalid_dates_and_duplicate_output(self) -> None:
        with self.assertRaisesRegex(CertificateError, "before admission"):
            invalid = CertificateDetails(
                **{
                    **self.details.__dict__,
                    "date_left": date(2024, 1, 1),
                }
            )
            self.service.generate(self.student, invalid)

        with patch(
            "app.services.certificates._find_soffice",
            return_value=Path("soffice.exe"),
        ), patch(
            "app.services.certificates.subprocess.run",
            side_effect=self._fake_pdf_conversion,
        ):
            generated = self.service.generate(self.student, self.details)
            with self.assertRaisesRegex(CertificateError, "already exists"):
                self.service.generate(self.student, self.details)
            other_student = Student(
                id=6,
                admission_number="ADM-006",
                full_name="Another Student",
                batch_year=2024,
                course=self.student.course,
            )
            with self.assertRaisesRegex(CertificateError, "serial number already exists"):
                self.service.generate(other_student, self.details)
        self.assertTrue(generated.pdf_path.is_file())

    def test_reports_missing_template(self) -> None:
        service = CertificateService(self.root / "missing.docx", self.output_dir)
        with self.assertRaisesRegex(CertificateError, "template was not found"):
            service.generate(self.student, self.details)

    def test_generated_certificate_is_recorded_for_history_and_dashboard(self) -> None:
        settings = Settings(data_dir=self.root / "app-data")
        settings.ensure_directories()
        engine = create_database_engine(settings.database_url)
        self.addCleanup(engine.dispose)
        initialize_database(engine)
        session_factory = create_session_factory(engine)
        with Session(engine) as session:
            course = Course(name="Computer Science", duration_years=2)
            student = Student(
                admission_number="ADM-HISTORY-1",
                full_name="History Student",
                batch_year=2024,
                course=course,
            )
            session.add_all([course, student])
            session.commit()
            student_id = student.id

        with Session(engine) as session:
            student = session.get(Student, student_id)
            student.course
            session.expunge(student)

        service = CertificateService(
            self.template_path,
            self.output_dir,
            session_factory,
        )
        with patch(
            "app.services.certificates._find_soffice",
            return_value=Path("soffice.exe"),
        ), patch(
            "app.services.certificates.subprocess.run",
            side_effect=self._fake_pdf_conversion,
        ):
            service.generate(student, self.details)

        history = service.history()
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0].serial_number, "TC-101")
        self.assertEqual(history[0].student.admission_number, "ADM-HISTORY-1")
        self.assertEqual(history[0].course_name, "Computer Science")
        self.assertEqual(service.dashboard_counts()[:3], (1, 1, 1))
        self.assertEqual(service.monthly_volume()[-1][1], 1)

    @staticmethod
    def _create_template(path: Path) -> None:
        document = Document()
        while len(document.paragraphs) <= 6:
            document.add_paragraph()
        document.paragraphs[0].add_run("Tamil heading").font.name = "KrutiTamil180"
        document.paragraphs[0].runs[0].font.size = Pt(10)
        line = document.paragraphs[6]
        line.add_run("            ")
        line.add_run(" ")
        line.add_run("Serial No")
        line.add_run(".  ")
        line.add_run("/24")
        line.add_run("-25")
        line.add_run("           ")
        line.add_run("\t                             ")
        line.add_run("\t")
        line.add_run("\t")
        line.add_run("\tA")
        line.add_run("dmission No.")

        for rows, columns in ((18, 4), (10, 4), (2, 5), (1, 4)):
            table = document.add_table(rows=rows, cols=columns)
            for row in table.rows:
                row.cells[-1].text = "Sample"
        path.parent.mkdir(parents=True, exist_ok=True)
        document.save(path)

    @staticmethod
    def _fake_pdf_conversion(command, **_kwargs):
        output_dir = Path(command[command.index("--outdir") + 1])
        document_path = Path(command[-1])
        (output_dir / f"{document_path.stem}.pdf").write_bytes(b"%PDF-test")
        return type(
            "CompletedProcess",
            (),
            {"returncode": 0, "stdout": "", "stderr": ""},
        )()


if __name__ == "__main__":
    unittest.main()
