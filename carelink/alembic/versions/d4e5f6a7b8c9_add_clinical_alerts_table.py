"""Add clinical_alerts table for persistent watchdog alerts

Revision ID: d4e5f6a7b8c9
Revises: c3d4e5f6a7b8
Create Date: 2026-12-11 21:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d4e5f6a7b8c9"
down_revision: Union[str, Sequence[str], None] = "c3d4e5f6a7b8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create clinical_alerts table."""
    op.create_table(
        "clinical_alerts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("alert_key", sa.String(length=120), nullable=False),
        sa.Column("alert_type", sa.String(length=80), nullable=False),
        sa.Column("severity", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="OPEN"),
        sa.Column("admission_id", sa.Integer(), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("message", sa.String(length=500), nullable=False),
        sa.Column("payload_json", sa.Text(), nullable=True),
        sa.Column("triggered_at", sa.DateTime(), nullable=False),
        sa.Column("acknowledged_by", sa.Integer(), nullable=True),
        sa.Column("acknowledged_at", sa.DateTime(), nullable=True),
        sa.Column("acknowledgment_note", sa.String(length=500), nullable=True),
        sa.Column("resolved_by", sa.Integer(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["admission_id"], ["admissions.id"]),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.id"]),
        sa.ForeignKeyConstraint(["acknowledged_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["resolved_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_clinical_alerts_alert_key", "clinical_alerts", ["alert_key"], unique=False)
    op.create_index("ix_clinical_alerts_status", "clinical_alerts", ["status"], unique=False)
    op.create_index("ix_clinical_alerts_admission_id", "clinical_alerts", ["admission_id"], unique=False)
    op.create_index("ix_clinical_alerts_patient_id", "clinical_alerts", ["patient_id"], unique=False)


def downgrade() -> None:
    """Drop clinical_alerts table."""
    op.drop_index("ix_clinical_alerts_patient_id", table_name="clinical_alerts")
    op.drop_index("ix_clinical_alerts_admission_id", table_name="clinical_alerts")
    op.drop_index("ix_clinical_alerts_status", table_name="clinical_alerts")
    op.drop_index("ix_clinical_alerts_alert_key", table_name="clinical_alerts")
    op.drop_table("clinical_alerts")
