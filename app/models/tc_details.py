"""Stage 2 leaving information for one transfer certificate."""

from datetime import date

from sqlalchemy import Boolean, Date, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class TCDetails(Base):
    __tablename__ = "tc_details"

    tc_record_id: Mapped[int] = mapped_column(
        ForeignKey("tc_records.id", ondelete="CASCADE"),
        primary_key=True,
    )
    class_at_leaving: Mapped[str] = mapped_column(String(80), nullable=False)
    fees_paid: Mapped[bool] = mapped_column(Boolean, nullable=False)
    scholarship: Mapped[str] = mapped_column(String(160), nullable=False)
    medical_inspection: Mapped[str] = mapped_column(String(120), nullable=False)
    date_of_leaving: Mapped[date] = mapped_column(Date, nullable=False)
    conduct: Mapped[str] = mapped_column(String(80), nullable=False)
    application_date: Mapped[date] = mapped_column(Date, nullable=False)
    issue_date: Mapped[date] = mapped_column(Date, nullable=False)

    record: Mapped["TCRecord"] = relationship(back_populates="details")
