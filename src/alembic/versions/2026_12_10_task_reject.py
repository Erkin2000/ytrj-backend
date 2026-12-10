"""task reject: status RETURNED, who returned (head/checker), deadline time, tasks.reject

Revision ID: f8b0d2e4a6c8
Revises: e7a9c1d3f5b6
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "f8b0d2e4a6c8"
down_revision: str | Sequence[str] | None = "e7a9c1d3f5b6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CODES = ["tasks.reject"]


def _seed_permissions() -> None:
    from src.rbac.i18n import permission_translations
    from src.rbac.permissions import PERMISSIONS

    bind = op.get_bind()
    for code in CODES:
        name, description = PERMISSIONS[code]
        permission_id = bind.execute(
            sa.text(
                "INSERT INTO permissions (code, name, description) VALUES (:c, :n, :d) "
                "ON CONFLICT (code) DO UPDATE SET name = EXCLUDED.name RETURNING id"
            ),
            {"c": code, "n": name, "d": description},
        ).scalar_one()
        for language, (t_name, t_description) in permission_translations(
            code, name, description
        ).items():
            bind.execute(
                sa.text(
                    "INSERT INTO permission_translations (permission_id, language, name, "
                    "description) VALUES (:id, CAST(:lang AS language), :n, :d) "
                    "ON CONFLICT (permission_id, language) DO NOTHING"
                ),
                {"id": permission_id, "lang": str(language), "n": t_name, "d": t_description},
            )


def upgrade() -> None:
    op.add_column("tasks", sa.Column("due_time", sa.Time(), nullable=True))
    op.add_column("tasks", sa.Column("return_source", sa.String(length=20), nullable=True))
    op.add_column(
        "tasks",
        sa.Column("returned_on_behalf", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    _seed_permissions()


def downgrade() -> None:
    # RETURNED — открытый статус «в работе»: при откате он становится IN_PROGRESS.
    op.execute(sa.text("UPDATE tasks SET status = 'IN_PROGRESS' WHERE status = 'RETURNED'"))
    op.execute(sa.text("DELETE FROM permissions WHERE code IN ('tasks.reject')"))
    op.drop_column("tasks", "returned_on_behalf")
    op.drop_column("tasks", "return_source")
    op.drop_column("tasks", "due_time")
