"""Add investigation specimen collection and full NEWS2 vital sign fields

Revision ID: c3d4e5f6a7b8
Revises: b2c3d4e5f6a7
Create Date: 2026-12-11 21:20:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c3d4e5f6a7b8"
down_revision: Union[str, Sequence[str], None] = "b2c3d4e5f6a7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add collected_by/collected_at to investigation_orders and NEWS2 O2/ACVPU fields to vital_signs."""
    with op.batch_alter_table("investigation_orders", schema=None) as batch_op:
        batch_op.add_column(sa.Column("collected_by", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("collected_at", sa.DateTime(), nullable=True))
        batch_op.create_foreign_key(
            "fk_investigation_orders_collected_by_users",
            "users",
            ["collected_by"],
            ["id"],
        )

    with op.batch_alter_table("vital_signs", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("on_supplemental_oxygen", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch_op.add_column(
            sa.Column("consciousness_level", sa.String(length=10), nullable=False, server_default="A")
        )


def downgrade() -> None:
    """Revert specimen collection and NEWS2 O2/ACVPU columns."""
    with op.batch_alter_table("vital_signs", schema=None) as batch_op:
        batch_op.drop_column("consciousness_level")
        batch_op.drop_column("on_supplemental_oxygen")

    with op.batch_alter_table("investigation_orders", schema=None) as batch_op:
        batch_op.drop_constraint("fk_investigation_orders_collected_by_users", type_="foreignkey")
        batch_op.drop_column("collected_at")
        batch_op.drop_column("collected_by")
