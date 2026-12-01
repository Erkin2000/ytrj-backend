"""Право monitoring.read: мониторинг «Кўмак» из Google Sheets

Revision ID: a7c9e1b3d5f7
Revises: 3dd16afff293
Create Date: 2026-11-28

Новое право с переводами. Ни одной системной роли не выдаётся — по умолчанию раздел
видит только Super Admin (is_superuser); другим ролям право выдаётся в матрице прав.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a7c9e1b3d5f7"
down_revision: str | Sequence[str] | None = "3dd16afff293"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ADDED = ["monitoring.read"]


def upgrade() -> None:
    from src.rbac.i18n import permission_translations
    from src.rbac.permissions import PERMISSIONS

    bind = op.get_bind()
    for code in ADDED:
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


def downgrade() -> None:
    for code in ADDED:
        op.execute(sa.text("DELETE FROM permissions WHERE code = :c").bindparams(c=code))
