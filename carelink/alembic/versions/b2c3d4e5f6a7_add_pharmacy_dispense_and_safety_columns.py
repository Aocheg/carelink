"""Add pharmacy dispense workflow and medication safety warning columns

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-12-11 21:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b2c3d4e5f6a7"
down_revision: Union[str, Sequence[str], None] = "a1b2c3d4e5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add pharmacy verification/dispensing and safety warning columns to medication_orders."""
    with op.batch_alter_table("medication_orders", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("dispense_status", sa.String(length=30), nullable=False, server_default="PENDING")
        )
        batch_op.add_column(sa.Column("dispensed_by", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("dispensed_at", sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column("pharmacy_notes", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("safety_warnings", sa.Text(), nullable=True))
        batch_op.create_foreign_key(
            "fk_medication_orders_dispensed_by_users",
            "users",
            ["dispensed_by"],
            ["id"],
        )


def downgrade() -> None:
    """Remove pharmacy verification/dispensing and safety warning columns from medication_orders."""
    with op.batch_alter_table("medication_orders", schema=None) as batch_op:
        batch_op.drop_constraint("fk_medication_orders_dispensed_by_users", type_="foreignkey")
        batch_op.drop_column("safety_warnings")
        batch_op.drop_column("pharmacy_notes")
        batch_op.drop_column("dispensed_at")
        batch_op.drop_column("dispensed_by")
        batch_op.drop_column("dispense_status")
