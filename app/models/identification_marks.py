"""Identification marks for a student."""

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class IdentificationMarks(Base):
    __tablename__ = "identification_marks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    student_id: Mapped[int] = mapped_column(
        ForeignKey("students.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    mark_1: Mapped[str] = mapped_column(String(160), nullable=False)
    mark_2: Mapped[str] = mapped_column(String(160), nullable=False)

    student: Mapped["Student"] = relationship(back_populates="identification_marks")
