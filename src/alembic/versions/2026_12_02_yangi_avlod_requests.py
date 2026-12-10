"""Заявки «Yangi avlod tadbirkorlari» с сайта и права yangi_avlod.*

Revision ID: 5b7d9f1a3c2e
Revises: 0e1f2a3b4c5d
Create Date: 2026-12-02

- таблица yangi_avlod_requests: Ф.И.О., телефон, о себе, о бизнесе, статус и заметка;
- права yangi_avlod.read / update / delete с переводами — роли «Маркетинг» и её сотрудникам.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "5b7d9f1a3c2e"
down_revision: str | Sequence[str] | None = "0e1f2a3b4c5d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CODES = ["yangi_avlod.read", "yangi_avlod.update", "yangi_avlod.delete"]


def upgrade() -> None:
    op.create_table(
        "yangi_avlod_requests",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("full_name", sa.String(length=150), nullable=False),
        sa.Column("phone", sa.String(length=20), nullable=False),
        sa.Column("about_self", sa.Text(), nullable=False),
        sa.Column("about_business", sa.Text(), nullable=False),
        sa.Column("language", sa.String(length=5), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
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
            ["updated_by_id"],
            ["users.id"],
            name=op.f("fk_yangi_avlod_requests_updated_by_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_yangi_avlod_requests")),
    )
    op.create_index(
        op.f("ix_yangi_avlod_requests_phone"), "yangi_avlod_requests", ["phone"], unique=False
    )
    op.create_index(
        op.f("ix_yangi_avlod_requests_status"), "yangi_avlod_requests", ["status"], unique=False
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
    op.execute(
        sa.text(
            """
            INSERT INTO role_permissions (role_id, permission_id)
            SELECT r.id, p.id FROM roles r JOIN permissions p ON p.code = ANY(:codes)
            WHERE r.code = 'MARKETING'
            ON CONFLICT DO NOTHING
            """
        ).bindparams(codes)
    )
    op.execute(
        sa.text(
            """
            INSERT INTO user_permissions (user_id, permission_id)
            SELECT u.id, p.id FROM users u
            JOIN roles r ON r.id = u.role_id
            JOIN permissions p ON p.code = ANY(:codes)
            WHERE r.code = 'MARKETING'
            ON CONFLICT DO NOTHING
            """
        ).bindparams(codes)
    )


def downgrade() -> None:
    op.execute(sa.text("DELETE FROM permissions WHERE code LIKE 'yangi_avlod.%'"))
    op.drop_index(op.f("ix_yangi_avlod_requests_status"), table_name="yangi_avlod_requests")
    op.drop_index(op.f("ix_yangi_avlod_requests_phone"), table_name="yangi_avlod_requests")
    op.drop_table("yangi_avlod_requests")
