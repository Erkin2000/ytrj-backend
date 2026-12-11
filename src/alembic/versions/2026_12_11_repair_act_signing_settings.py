"""repair: create act_signing_settings where e7a9c1d3f5b6 is recorded but the table is missing

Production had the hand-signature migration in alembic_version and its act_signatures
columns, but no act_signing_settings table: submitting and signing acts failed with 500.

Revision ID: b3d5f7a9c1e4
Revises: e9a1c3b5d7f2
Create Date: 2026-12-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "b3d5f7a9c1e4"
down_revision: str | Sequence[str] | None = "e9a1c3b5d7f2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    if sa.inspect(op.get_bind()).has_table("act_signing_settings"):
        return
    op.create_table(
        "act_signing_settings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("data", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("updated_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )


def downgrade() -> None:
    # Таблица принадлежит e7a9c1d3f5b6: её downgrade её и удалит.
    pass
