"""Normalized academic and master fields for a student."""

from datetime import date

from sqlalchemy import Date, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class StudentAcademic(Base):
    __tablename__ = "student_academics"
    __table_args__ = (
        Index(
            "ix_student_academics_admission_level_course",
            "admission_year",
            "program_level",
            "course_id",
        ),
    )

    student_id: Mapped[int] = mapped_column(
        ForeignKey("students.id", ondelete="CASCADE"),
        primary_key=True,
    )
    admission_year: Mapped[int] = mapped_column(Integer, nullable=False)
    program_level: Mapped[str] = mapped_column(String(2), nullable=False)
    course_id: Mapped[int] = mapped_column(
        ForeignKey("courses.id", ondelete="RESTRICT"),
        nullable=False,
    )
    parent_name: Mapped[str] = mapped_column(String(160), nullable=False)
    nationality: Mapped[str] = mapped_column(String(40), nullable=False)
    religion: Mapped[str] = mapped_column(String(60), nullable=False)
    caste: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    sex: Mapped[str] = mapped_column(String(10), nullable=False)
    date_of_birth: Mapped[date] = mapped_column(Date, nullable=False)
    date_of_admission: Mapped[date] = mapped_column(Date, nullable=False)
    class_admitted: Mapped[str] = mapped_column(String(10), nullable=False)
    part_i_language: Mapped[str] = mapped_column(String(60), nullable=False)
    medium: Mapped[str] = mapped_column(String(10), nullable=False)
    course_duration: Mapped[str] = mapped_column(String(20), nullable=False)

    student: Mapped["Student"] = relationship(back_populates="academic")
    course: Mapped["Course"] = relationship()
