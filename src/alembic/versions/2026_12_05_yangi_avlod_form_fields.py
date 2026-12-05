"""Анкета «Yangi avlod tadbirkorlari»: дата рождения, пол, регион, бизнес

Revision ID: 3e5a7c9d1b4f
Revises: 9a4c6e8b0d1f
Create Date: 2026-12-05

Новые поля анкеты (необязательные в БД: у заявок со старой формы их нет);
about_business → product_description; about_self становится необязательным.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "3e5a7c9d1b4f"
down_revision: str | Sequence[str] | None = "9a4c6e8b0d1f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "yangi_avlod_requests"
COLUMNS = [
    sa.Column("birth_date", sa.Date(), nullable=True),
    sa.Column("gender", sa.String(length=10), nullable=True),
    sa.Column("region", sa.String(length=20), nullable=True),
    sa.Column("business_name", sa.String(length=200), nullable=True),
    sa.Column("business_role", sa.String(length=20), nullable=True),
    sa.Column("business_role_other", sa.String(length=100), nullable=True),
    sa.Column("activity_field", sa.String(length=200), nullable=True),
    sa.Column("business_form", sa.String(length=20), nullable=True),
    sa.Column("business_form_other", sa.String(length=100), nullable=True),
]


def upgrade() -> None:
    op.alter_column(TABLE, "about_business", new_column_name="product_description")
    op.alter_column(TABLE, "about_self", existing_type=sa.Text(), nullable=True)
    for column in COLUMNS:
        op.add_column(TABLE, column)
    op.create_index(op.f("ix_yangi_avlod_requests_region"), TABLE, ["region"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_yangi_avlod_requests_region"), table_name=TABLE)
    for column in reversed(COLUMNS):
        op.drop_column(TABLE, column.name)
    op.execute(sa.text(f"UPDATE {TABLE} SET about_self = '' WHERE about_self IS NULL"))
    op.alter_column(TABLE, "about_self", existing_type=sa.Text(), nullable=False)
    op.alter_column(TABLE, "product_description", new_column_name="about_business")
