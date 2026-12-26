"""Course model."""

from sqlalchemy import Boolean, CheckConstraint, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship, synonym

from app.database.base import Base


class Course(Base):
    __tablename__ = "courses"
    __table_args__ = (
        CheckConstraint("duration_years > 0", name="ck_courses_duration_positive"),
        CheckConstraint(
            "program_level IN ('UG', 'PG')",
            name="ck_courses_program_level",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    name = synonym("course_name")
    duration_years: Mapped[int] = mapped_column(Integer, nullable=False)
    program_level: Mapped[str] = mapped_column(
        String(2),
        nullable=False,
        default="UG",
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    students: Mapped[list["Student"]] = relationship(back_populates="course")
