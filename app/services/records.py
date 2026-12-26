"""Course and student record operations."""

from datetime import date

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, sessionmaker

from app.models import Course, Student


class RecordsError(Exception):
    """Raised when a course or student record cannot be saved."""


class RecordsService:
    """Validate and persist course and student records."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def list_courses(self) -> list[tuple[Course, int]]:
        with self._session_factory() as session:
            statement = (
                select(Course, func.count(Student.id))
                .outerjoin(Student)
                .group_by(Course.id)
                .order_by(Course.course_name)
            )
            return list(session.execute(statement).all())

    def save_course(
        self,
        name: str,
        duration_years: int,
        course_id: int | None = None,
    ) -> int:
        normalized_name = name.strip()
        if not normalized_name:
            raise RecordsError("Enter a course name.")
        if len(normalized_name) > 120:
            raise RecordsError("Course names must be 120 characters or fewer.")
        if duration_years < 1 or duration_years > 20:
            raise RecordsError("Course duration must be between 1 and 20 years.")

        with self._session_factory() as session:
            course = session.get(Course, course_id) if course_id is not None else Course()
            if course is None:
                raise RecordsError("The selected course no longer exists.")
            course.name = normalized_name
            course.duration_years = duration_years
            session.add(course)
            try:
                session.commit()
            except IntegrityError as error:
                session.rollback()
                raise RecordsError(
                    "A course with that name already exists."
                ) from error
            return course.id

    def delete_course(self, course_id: int) -> None:
        with self._session_factory() as session:
            course = session.get(Course, course_id)
            if course is None:
                raise RecordsError("The selected course no longer exists.")
            student_count = session.scalar(
                select(func.count()).select_from(Student).where(
                    Student.course_id == course_id
                )
            )
            if student_count:
                raise RecordsError(
                    "This course has student records and cannot be deleted."
                )
            session.delete(course)
            try:
                session.commit()
            except IntegrityError as error:
                session.rollback()
                raise RecordsError(
                    "This course has student records and cannot be deleted."
                ) from error

    def list_students(self, search_text: str = "") -> list[Student]:
        statement = (
            select(Student)
            .options(joinedload(Student.course))
            .order_by(Student.full_name, Student.admission_number)
        )
        search = search_text.strip()
        if search:
            pattern = f"%{search}%"
            statement = statement.where(
                or_(
                    Student.admission_number.ilike(pattern),
                    Student.full_name.ilike(pattern),
                    Course.course_name.ilike(pattern),
                )
            ).join(Student.course)

        with self._session_factory() as session:
            return list(session.scalars(statement).unique().all())

    def get_student(self, student_id: int) -> Student:
        with self._session_factory() as session:
            student = session.scalar(
                select(Student)
                .options(joinedload(Student.course))
                .where(Student.id == student_id)
            )
            if student is None:
                raise RecordsError("The selected student no longer exists.")
            return student

    def save_student(
        self,
        *,
        admission_number: str,
        full_name: str,
        course_id: int,
        batch_year: int,
        father_name: str = "",
        mother_name: str = "",
        community: str = "",
        sex: str = "",
        date_of_birth: date | None = None,
        student_id: int | None = None,
    ) -> int:
        normalized_admission = admission_number.strip()
        normalized_name = full_name.strip()
        if not normalized_admission:
            raise RecordsError("Enter an admission number.")
        if len(normalized_admission) > 40:
            raise RecordsError("Admission numbers must be 40 characters or fewer.")
        if not normalized_name:
            raise RecordsError("Enter the student's name.")
        if len(normalized_name) > 160:
            raise RecordsError("Student names must be 160 characters or fewer.")
        if batch_year < 1900 or batch_year > date.today().year + 1:
            raise RecordsError("Enter a valid admission batch year.")
        if date_of_birth is not None and date_of_birth > date.today():
            raise RecordsError("Date of birth cannot be in the future.")

        optional_text = {
            "father_name": (father_name, 160),
            "mother_name": (mother_name, 160),
            "community": (community, 100),
            "sex": (sex, 30),
        }
        normalized_optional: dict[str, str | None] = {}
        for field, (value, max_length) in optional_text.items():
            normalized_value = value.strip()
            if len(normalized_value) > max_length:
                raise RecordsError(f"{field.replace('_', ' ').title()} is too long.")
            normalized_optional[field] = normalized_value or None

        with self._session_factory() as session:
            if session.get(Course, course_id) is None:
                raise RecordsError("Select an available course.")
            student = (
                session.get(Student, student_id)
                if student_id is not None
                else Student()
            )
            if student is None:
                raise RecordsError("The selected student no longer exists.")

            student.admission_number = normalized_admission
            student.full_name = normalized_name
            student.course_id = course_id
            student.batch_year = batch_year
            student.date_of_birth = date_of_birth
            for field, value in normalized_optional.items():
                setattr(student, field, value)
            session.add(student)
            try:
                session.commit()
            except IntegrityError as error:
                session.rollback()
                raise RecordsError(
                    "That admission number is already in use."
                ) from error
            return student.id

    def delete_student(self, student_id: int) -> None:
        with self._session_factory() as session:
            student = session.get(Student, student_id)
            if student is None:
                raise RecordsError("The selected student no longer exists.")
            if student.certificates:
                raise RecordsError(
                    "This student has generated certificates and cannot be deleted."
                )
            session.delete(student)
            try:
                session.commit()
            except IntegrityError as error:
                session.rollback()
                raise RecordsError(
                    "This student has generated certificates and cannot be deleted."
                ) from error
