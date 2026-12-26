import logging
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import Settings
from app.database import (
    create_database_engine,
    create_session_factory,
    initialize_database,
)
from app.models import Course, Student
from app.utils.logging_config import configure_logging


class FoundationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.data_dir = Path(self.temporary_directory.name)
        self.engine = create_database_engine(
            Settings(data_dir=self.data_dir).database_url
        )
        self.addCleanup(self.engine.dispose)
        initialize_database(self.engine)
        self.session_factory = create_session_factory(self.engine)

    def test_database_initializes_models_and_relations(self) -> None:
        tables = set(inspect(self.engine).get_table_names())
        self.assertTrue(
            {
                "roles",
                "users",
                "courses",
                "students",
                "student_academics",
                "student_community",
                "identification_marks",
                "tc_records",
                "tc_details",
                "settings",
                "activity_logs",
                "import_batches",
            }.issubset(tables)
        )
        self.assertIn("certificate_records", tables)
        with Session(self.engine) as session:
            course = Course(name="Computer Science", duration_years=3)
            student = Student(
                admission_number="ADM-001",
                full_name="Test Student",
                course=course,
                batch_year=2026,
            )
            session.add(student)
            session.commit()

            saved = session.scalar(
                select(Student).where(Student.admission_number == "ADM-001")
            )
            self.assertIsNotNone(saved)
            self.assertEqual(saved.course.name, "Computer Science")

    def test_admission_number_is_globally_unique(self) -> None:
        with Session(self.engine) as session:
            course = Course(name="Mathematics", duration_years=3)
            session.add(course)
            session.flush()
            session.add_all(
                [
                    Student(
                        admission_number="ADM-002",
                        full_name="First Student",
                        course=course,
                        batch_year=2025,
                    ),
                    Student(
                        admission_number="ADM-002",
                        full_name="Second Student",
                        course=course,
                        batch_year=2026,
                    ),
                ]
            )
            with self.assertRaises(IntegrityError):
                session.commit()

    def test_settings_and_logging_use_configured_local_directory(self) -> None:
        settings = Settings(data_dir=self.data_dir)
        settings.ensure_directories()
        self.assertEqual(settings.database_path.parent, self.data_dir)
        self.assertTrue(settings.log_dir.is_dir())

        logger = configure_logging(settings.log_dir)
        self.addCleanup(self._close_application_log_handlers, logger)
        initial_handler_count = len(logger.handlers)
        self.assertIs(configure_logging(settings.log_dir), logger)
        self.assertEqual(len(logger.handlers), initial_handler_count)
        logger.info("Foundation logging test")
        for handler in logger.handlers:
            handler.flush()
        self.assertIn("Foundation logging test", (settings.log_dir / "application.log").read_text())

    @staticmethod
    def _close_application_log_handlers(logger: logging.Logger) -> None:
        for handler in tuple(logger.handlers):
            logger.removeHandler(handler)
            handler.close()


if __name__ == "__main__":
    unittest.main()
