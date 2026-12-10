"""tasks.department_id: a task given to a department (its head answers for it)

Revision ID: d6f8b0c2e4a5
Revises: c5e7a9b1d3f4
Create Date: 2026-12-09
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "d6f8b0c2e4a5"
down_revision: str | Sequence[str] | None = "c5e7a9b1d3f4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "tasks",
        sa.Column(
            "department_id",
            sa.Integer(),
            sa.ForeignKey("hr_departments.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index("ix_tasks_department_id", "tasks", ["department_id"])


def downgrade() -> None:
    op.drop_index("ix_tasks_department_id", table_name="tasks")
    op.drop_column("tasks", "department_id")
