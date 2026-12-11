"""merge heads: council password login (main) and user audit log (duplicate accounts)

Revision ID: e9a1c3b5d7f2
Revises: f8b0d2e4a6c7, d2e8f4a6b1c9
Create Date: 2026-12-11
"""

from collections.abc import Sequence

revision: str = "e9a1c3b5d7f2"
down_revision: str | Sequence[str] | None = ("f8b0d2e4a6c7", "d2e8f4a6b1c9")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
