"""impersonation: Super Admin signs in as another user (journal + token link)

Revision ID: c5e7a9b1d3f4
Revises: b4d6f8a0c2e3
Create Date: 2026-12-09
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "c5e7a9b1d3f4"
down_revision: str | Sequence[str] | None = "b4d6f8a0c2e3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "impersonation_sessions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("admin_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("target_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("admin_name", sa.String(length=255), nullable=False),
        sa.Column("target_name", sa.String(length=255), nullable=False),
        sa.Column("reason", sa.Text()),
        sa.Column("user_agent", sa.String(length=512)),
        sa.Column("ip_address", sa.String(length=64)),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_impersonation_sessions_admin_id", "impersonation_sessions", ["admin_id"])
    op.create_index("ix_impersonation_sessions_target_id", "impersonation_sessions", ["target_id"])
    op.add_column(
        "refresh_tokens",
        sa.Column(
            "impersonation_id",
            sa.Integer(),
            sa.ForeignKey("impersonation_sessions.id", ondelete="CASCADE"),
            nullable=True,
        ),
    )
    op.create_index("ix_refresh_tokens_impersonation_id", "refresh_tokens", ["impersonation_id"])


def downgrade() -> None:
    op.drop_index("ix_refresh_tokens_impersonation_id", table_name="refresh_tokens")
    op.drop_column("refresh_tokens", "impersonation_id")
    op.drop_index("ix_impersonation_sessions_target_id", table_name="impersonation_sessions")
    op.drop_index("ix_impersonation_sessions_admin_id", table_name="impersonation_sessions")
    op.drop_table("impersonation_sessions")
