"""task review outcome: tasks.fail_count, tasks.review_outcome, tasks.score_penalty

Итог проверки задачи: «Yaxshi bajarildi» (GOOD), «Rahbar qaytardi» (RETURNED),
«Bajarilmadi» (NOT_DONE). Возвраты и «не выполнено» снижают итоговую оценку.

Revision ID: b4d6f8a0c2e3
Revises: a3c5e7f9b1d2
Create Date: 2026-12-09
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "b4d6f8a0c2e3"
down_revision: str | Sequence[str] | None = "a3c5e7f9b1d2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "tasks",
        sa.Column("fail_count", sa.SmallInteger(), nullable=False, server_default="0"),
    )
    op.add_column("tasks", sa.Column("review_outcome", sa.String(length=20), nullable=True))
    op.add_column("tasks", sa.Column("score_penalty", sa.SmallInteger(), nullable=True))
    # Уже принятые — «хорошо выполнено»; открытые с возвратами — последний итог «вернул».
    op.execute("UPDATE tasks SET review_outcome = 'GOOD' WHERE status = 'DONE'")
    op.execute(
        "UPDATE tasks SET review_outcome = 'RETURNED' "
        "WHERE status IN ('TODO', 'IN_PROGRESS', 'REVIEW') AND rework_count > 0"
    )


def downgrade() -> None:
    op.drop_column("tasks", "score_penalty")
    op.drop_column("tasks", "review_outcome")
    op.drop_column("tasks", "fail_count")
