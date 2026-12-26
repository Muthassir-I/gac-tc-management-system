"""Student model."""

from datetime import date

from sqlalchemy import Date, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class Student(Base):
    __tablename__ = "students"
    __table_args__ = (
        Index("ix_students_identity_search", "full_name", "course_id", "batch_year"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    admission_number: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    father_name: Mapped[str | None] = mapped_column(String(160))
    mother_name: Mapped[str | None] = mapped_column(String(160))
    community: Mapped[str | None] = mapped_column(String(100))
    sex: Mapped[str | None] = mapped_column(String(30))
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    course_id: Mapped[int] = mapped_column(
        ForeignKey("courses.id", ondelete="RESTRICT"),
        nullable=False,
    )
    batch_year: Mapped[int] = mapped_column(Integer, nullable=False)

    course: Mapped["Course"] = relationship(back_populates="students")
    academic: Mapped["StudentAcademic | None"] = relationship(
        back_populates="student",
        cascade="all, delete-orphan",
        uselist=False,
    )
    community_record: Mapped["StudentCommunity | None"] = relationship(
        back_populates="student",
        cascade="all, delete-orphan",
        uselist=False,
    )
    identification_marks: Mapped["IdentificationMarks | None"] = relationship(
        back_populates="student",
        cascade="all, delete-orphan",
        uselist=False,
    )
    certificates: Mapped[list["CertificateRecord"]] = relationship(
        back_populates="student"
    )
