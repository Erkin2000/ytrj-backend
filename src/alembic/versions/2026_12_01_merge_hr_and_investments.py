"""Слияние веток миграций: HR-модуль и перенос инвестиционных продуктов

Revision ID: 0e1f2a3b4c5d
Revises: 91065f5859ed, 8c0e2a4b6d9f
Create Date: 2026-12-01

Обе ветки отходят от 3dd16afff293 и не пересекаются; миграция только объединяет головы.
"""

from collections.abc import Sequence

revision: str = "0e1f2a3b4c5d"
down_revision: str | Sequence[str] | None = ("91065f5859ed", "8c0e2a4b6d9f")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
