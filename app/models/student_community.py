"""Community category for a student."""

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class StudentCommunity(Base):
    __tablename__ = "student_community"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    student_id: Mapped[int] = mapped_column(
        ForeignKey("students.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    category: Mapped[str] = mapped_column(String(12), nullable=False)

    student: Mapped["Student"] = relationship(back_populates="community_record")
