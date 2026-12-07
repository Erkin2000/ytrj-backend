"""Бухгалтерия: казначейские счета, выписки, операции и права treasury.*

Revision ID: 8e0a2c4d6f1b
Revises: 7d9f1b3c5e8a
Create Date: 2026-12-06

Права ни одной роли не выдаются: дашборд видит супер-админ, другим — через «Роли и права».
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "8e0a2c4d6f1b"
down_revision: str | Sequence[str] | None = "7d9f1b3c5e8a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CODES = ["treasury.create", "treasury.read", "treasury.update", "treasury.delete"]


def _timestamps() -> list[sa.Column]:
    return [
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
    ]


def upgrade() -> None:
    op.create_table(
        "treasury_accounts",
        sa.Column("account_number", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        *_timestamps(),
        sa.PrimaryKeyConstraint("account_number", name=op.f("pk_treasury_accounts")),
    )
    op.create_table(
        "treasury_statements",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("account_number", sa.String(length=32), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("period_from", sa.Date(), nullable=True),
        sa.Column("period_to", sa.Date(), nullable=True),
        sa.Column("rows_count", sa.Integer(), nullable=False),
        sa.Column("uploaded_by_id", sa.Integer(), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(
            ["account_number"],
            ["treasury_accounts.account_number"],
            name=op.f("fk_treasury_statements_account_number_treasury_accounts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by_id"],
            ["users.id"],
            name=op.f("fk_treasury_statements_uploaded_by_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_treasury_statements")),
    )
    op.create_index(
        op.f("ix_treasury_statements_account_number"), "treasury_statements", ["account_number"]
    )
    op.create_table(
        "treasury_transactions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("statement_id", sa.Integer(), nullable=False),
        sa.Column("account_number", sa.String(length=32), nullable=False),
        sa.Column("external_id", sa.BigInteger(), nullable=False),
        sa.Column("line_no", sa.Integer(), nullable=False),
        sa.Column("op_date", sa.Date(), nullable=False),
        sa.Column("doc_no", sa.String(length=64), nullable=True),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("direction", sa.String(length=3), nullable=False),
        sa.Column("amount", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("budget_code", sa.String(length=16), nullable=True),
        sa.Column("counterparty", sa.String(length=255), nullable=True),
        sa.Column("counterparty_inn", sa.String(length=16), nullable=True),
        sa.Column("bank", sa.String(length=64), nullable=True),
        sa.Column("contract_ref", sa.String(length=32), nullable=True),
        sa.Column("payer", sa.Text(), nullable=True),
        sa.Column("recipient", sa.Text(), nullable=True),
        sa.Column("details", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["statement_id"],
            ["treasury_statements.id"],
            name=op.f("fk_treasury_transactions_statement_id_treasury_statements"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["account_number"],
            ["treasury_accounts.account_number"],
            name=op.f("fk_treasury_transactions_account_number_treasury_accounts"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_treasury_transactions")),
        sa.UniqueConstraint(
            "account_number",
            "external_id",
            "line_no",
            name=op.f("uq_treasury_transactions_account_number"),
        ),
    )
    for column in ("statement_id", "account_number", "op_date", "category"):
        op.create_index(
            op.f(f"ix_treasury_transactions_{column}"), "treasury_transactions", [column]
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


def downgrade() -> None:
    op.execute(sa.text("DELETE FROM permissions WHERE code LIKE 'treasury.%'"))
    op.drop_table("treasury_transactions")
    op.drop_table("treasury_statements")
    op.drop_table("treasury_accounts")
