"""council member signs in and votes with E-IMZO or a password

users.council_login_method, bulletin_signatures.sign_method

Revision ID: f8b0d2e4a6c7
Revises: e7a9c1d3f5b6
Create Date: 2026-12-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "f8b0d2e4a6c7"
down_revision: str | Sequence[str] | None = "e7a9c1d3f5b6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

council_login_method = postgresql.ENUM(
    "EIMZO", "PASSWORD", name="council_login_method", create_type=False
)


def upgrade() -> None:
    council_login_method.create(op.get_bind(), checkfirst=True)
    # Действующие члены Совета остаются на входе ключом E-IMZO.
    op.add_column(
        "users",
        sa.Column(
            "council_login_method", council_login_method, server_default="EIMZO", nullable=False
        ),
    )
    op.add_column("bulletin_signatures", sa.Column("sign_method", council_login_method))
    # До сих пор бюллетени подписывались только ключом E-IMZO.
    op.execute("UPDATE bulletin_signatures SET sign_method = 'EIMZO' WHERE signed_at IS NOT NULL")


def downgrade() -> None:
    op.drop_column("bulletin_signatures", "sign_method")
    op.drop_column("users", "council_login_method")
    council_login_method.drop(op.get_bind(), checkfirst=True)
