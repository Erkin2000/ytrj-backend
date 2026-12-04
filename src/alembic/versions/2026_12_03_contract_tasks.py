"""Задачи исполнителя в договоре (таблица приложения к договору ГПД)

Revision ID: 7c3e5a9b1d2f
Revises: 5b7d9f1a3c2e
Create Date: 2026-12-03

- contracts.tasks: [{work, deadline}] — «Ijrochining asosiy vazifalari va ularning bajarilish
  muddatlari»; из них формируется .docx договора.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "7c3e5a9b1d2f"
down_revision: str | Sequence[str] | None = "5b7d9f1a3c2e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "contracts",
        sa.Column(
            "tasks",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("contracts", "tasks")
