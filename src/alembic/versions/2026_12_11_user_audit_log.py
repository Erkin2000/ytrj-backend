"""user audit log: who created, edited, re-roled, blocked, deleted or merged an account

Revision ID: d2e8f4a6b1c9
Revises: f8b0d2e4a6c8
Create Date: 2026-12-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "d2e8f4a6b1c9"
down_revision: str | Sequence[str] | None = "f8b0d2e4a6c8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "user_audit_log",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "actor_id",
            sa.Integer(),
            sa.ForeignKey(
                "users.id", ondelete="SET NULL", name=op.f("fk_user_audit_log_actor_id_users")
            ),
            nullable=True,
        ),
        sa.Column("target_id", sa.Integer(), nullable=False),
        sa.Column("target_username", sa.String(100), nullable=True),
        sa.Column("action", sa.String(20), nullable=False),
        sa.Column(
            "details",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_audit_log")),
    )
    op.create_index(op.f("ix_user_audit_log_actor_id"), "user_audit_log", ["actor_id"])
    op.create_index(op.f("ix_user_audit_log_target_id"), "user_audit_log", ["target_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_user_audit_log_target_id"), table_name="user_audit_log")
    op.drop_index(op.f("ix_user_audit_log_actor_id"), table_name="user_audit_log")
    op.drop_table("user_audit_log")
