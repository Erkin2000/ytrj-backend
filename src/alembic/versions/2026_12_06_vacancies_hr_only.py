"""Вакансии ведёт только отдел кадров: права vacancies.* снимаются с роли «Маркетинг»

Revision ID: 7d9f1b3c5e8a
Revises: 6c8e0a2b4d7f
Create Date: 2026-12-06

Права остаются у роли «Кадровик» (HR_MANAGER). У роли MARKETING и у её сотрудников
(выданы миграцией 6c8e0a2b4d7f) права vacancies.* удаляются.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "7d9f1b3c5e8a"
down_revision: str | Sequence[str] | None = "6c8e0a2b4d7f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        sa.text(
            """
            DELETE FROM role_permissions rp
            USING roles r, permissions p
            WHERE rp.role_id = r.id AND rp.permission_id = p.id
              AND r.code = 'MARKETING' AND p.code LIKE 'vacancies.%'
            """
        )
    )
    op.execute(
        sa.text(
            """
            DELETE FROM user_permissions up
            USING users u, roles r, permissions p
            WHERE up.user_id = u.id AND u.role_id = r.id AND up.permission_id = p.id
              AND r.code = 'MARKETING' AND p.code LIKE 'vacancies.%'
            """
        )
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            """
            INSERT INTO role_permissions (role_id, permission_id)
            SELECT r.id, p.id FROM roles r JOIN permissions p ON p.code LIKE 'vacancies.%'
            WHERE r.code = 'MARKETING'
            ON CONFLICT DO NOTHING
            """
        )
    )
    op.execute(
        sa.text(
            """
            INSERT INTO user_permissions (user_id, permission_id)
            SELECT u.id, p.id FROM users u
            JOIN roles r ON r.id = u.role_id
            JOIN permissions p ON p.code LIKE 'vacancies.%'
            WHERE r.code = 'MARKETING'
            ON CONFLICT DO NOTHING
            """
        )
    )
