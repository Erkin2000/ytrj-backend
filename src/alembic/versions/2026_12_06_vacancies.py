"""Вакансии на сайте и права vacancies.*

Revision ID: 6c8e0a2b4d7f
Revises: 3e5a7c9d1b4f
Create Date: 2026-12-06

- таблицы vacancies и vacancy_translations (uz обязателен, ru / en — по желанию);
- права vacancies.create / read / update / delete с переводами — ролям «Маркетинг»
  и «Кадровик» и их сотрудникам.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "6c8e0a2b4d7f"
down_revision: str | Sequence[str] | None = "3e5a7c9d1b4f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CODES = ["vacancies.create", "vacancies.read", "vacancies.update", "vacancies.delete"]
ROLES = ["MARKETING", "HR_MANAGER"]


def upgrade() -> None:
    op.create_table(
        "vacancies",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("publish_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("department", sa.String(length=255), nullable=True),
        sa.Column("location", sa.String(length=255), nullable=True),
        sa.Column("employment_type", sa.String(length=20), nullable=True),
        sa.Column("salary", sa.String(length=255), nullable=True),
        sa.Column("contact_phone", sa.String(length=32), nullable=True),
        sa.Column("contact_email", sa.String(length=255), nullable=True),
        sa.Column("apply_url", sa.String(length=500), nullable=True),
        sa.Column("created_by_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_id", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["created_by_id"],
            ["users.id"],
            name=op.f("fk_vacancies_created_by_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by_id"],
            ["users.id"],
            name=op.f("fk_vacancies_updated_by_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_vacancies")),
    )
    for column in ("status", "publish_at", "expires_at"):
        op.create_index(op.f(f"ix_vacancies_{column}"), "vacancies", [column], unique=False)

    op.create_table(
        "vacancy_translations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("vacancy_id", sa.Integer(), nullable=False),
        sa.Column(
            "language",
            postgresql.ENUM("ru", "uz", "en", name="language", create_type=False),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["vacancy_id"],
            ["vacancies.id"],
            name=op.f("fk_vacancy_translations_vacancy_id_vacancies"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_vacancy_translations")),
        sa.UniqueConstraint(
            "vacancy_id", "language", name=op.f("uq_vacancy_translations_vacancy_id")
        ),
    )
    op.create_index(
        op.f("ix_vacancy_translations_vacancy_id"),
        "vacancy_translations",
        ["vacancy_id"],
        unique=False,
    )
    _seed_permissions()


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

    codes = sa.bindparam("codes", value=CODES, type_=postgresql.ARRAY(sa.String))
    roles = sa.bindparam("roles", value=ROLES, type_=postgresql.ARRAY(sa.String))
    op.execute(
        sa.text(
            """
            INSERT INTO role_permissions (role_id, permission_id)
            SELECT r.id, p.id FROM roles r JOIN permissions p ON p.code = ANY(:codes)
            WHERE r.code = ANY(:roles)
            ON CONFLICT DO NOTHING
            """
        ).bindparams(codes, roles)
    )
    op.execute(
        sa.text(
            """
            INSERT INTO user_permissions (user_id, permission_id)
            SELECT u.id, p.id FROM users u
            JOIN roles r ON r.id = u.role_id
            JOIN permissions p ON p.code = ANY(:codes)
            WHERE r.code = ANY(:roles)
            ON CONFLICT DO NOTHING
            """
        ).bindparams(codes, roles)
    )


def downgrade() -> None:
    op.execute(sa.text("DELETE FROM permissions WHERE code LIKE 'vacancies.%'"))
    op.drop_index(op.f("ix_vacancy_translations_vacancy_id"), table_name="vacancy_translations")
    op.drop_table("vacancy_translations")
    for column in ("status", "publish_at", "expires_at"):
        op.drop_index(op.f(f"ix_vacancies_{column}"), table_name="vacancies")
    op.drop_table("vacancies")
