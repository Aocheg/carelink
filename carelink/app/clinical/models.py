from datetime import datetime, timezone
from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.connection import Base


class ClinicalNote(Base):
    __tablename__ = "clinical_notes"

    id: Mapped[int] = mapped_column(primary_key=True)

    admission_id: Mapped[int] = mapped_column(
        ForeignKey("admissions.id"),
        nullable=False,
    )

    author_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"),
        nullable=False,
    )

    note_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )  # DOCTOR_REVIEW, NURSING_ASSESSMENT, NURSING_DIAGNOSIS, NURSING_NOTE, HANDOVER_NOTE

    content: Mapped[str] = mapped_column(
        String(3000),
        nullable=False,
    )

    plan: Mapped[str | None] = mapped_column(
        String(2000),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )


class ClinicalAlert(Base):
    __tablename__ = "clinical_alerts"

    id: Mapped[int] = mapped_column(primary_key=True)

    alert_key: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
        index=True,
    )

    alert_type: Mapped[str] = mapped_column(
        String(80),
        nullable=False,
    )

    severity: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="OPEN",
        index=True,
    )

    admission_id: Mapped[int] = mapped_column(
        ForeignKey("admissions.id"),
        nullable=False,
        index=True,
    )

    patient_id: Mapped[int] = mapped_column(
        ForeignKey("patients.id"),
        nullable=False,
        index=True,
    )

    message: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
    )

    payload_json: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    triggered_at: Mapped[datetime] = mapped_column(
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    acknowledged_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"),
        nullable=True,
    )

    acknowledged_at: Mapped[datetime | None] = mapped_column(
        nullable=True,
    )

    acknowledgment_note: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )

    resolved_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"),
        nullable=True,
    )

    resolved_at: Mapped[datetime | None] = mapped_column(
        nullable=True,
    )
