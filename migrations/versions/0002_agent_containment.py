"""add agent containment status

Revision ID: 0002_agent_containment
Revises: 0001_initial_schema
Create Date: 2026-12-05 18:05:00.000000+00:00
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0002_agent_containment"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_cols = {c["name"] for c in inspector.get_columns("agents")}

    if "containment_status" not in existing_cols:
        op.add_column(
            "agents",
            sa.Column("containment_status", sa.String(length=32), nullable=False, server_default="active"),
        )
    if "containment_reason" not in existing_cols:
        op.add_column(
            "agents",
            sa.Column("containment_reason", sa.Text(), nullable=True),
        )


def downgrade() -> None:
    op.drop_column("agents", "containment_reason")
    op.drop_column("agents", "containment_status")
