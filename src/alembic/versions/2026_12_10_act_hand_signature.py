"""act_signatures: hand-drawn signature (PNG on disk) instead of E-IMZO;
act_signing_settings: Super Admin settings of act signing (one JSONB row)

Revision ID: e7a9c1d3f5b6
Revises: d6f8b0c2e4a5
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "e7a9c1d3f5b6"
down_revision: str | Sequence[str] | None = "d6f8b0c2e4a5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("act_signatures", sa.Column("signature_path", sa.String(255), nullable=True))
    op.add_column("act_signatures", sa.Column("signature_sha256", sa.String(64), nullable=True))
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
    op.drop_table("act_signing_settings")
    op.drop_column("act_signatures", "signature_sha256")
    op.drop_column("act_signatures", "signature_path")
