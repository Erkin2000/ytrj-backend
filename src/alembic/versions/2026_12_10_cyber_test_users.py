"""Тестовые логины и пароли для всех ролей (стенд кибербезопасности, ветка cyber)

Revision ID: c7b3e9a1f5d2
Revises: e7a9c1d3f5b6
Create Date: 2026-12-10

По одному активному пользователю на каждую системную роль, с паролем и всеми
правами своей роли. Нужны вместе с PASSWORD_ONLY_MODE=true: тестировщики входят
по логину и паролю и подтверждают подписи паролем (без YIA Portal и E-IMZO).

- ПИНФЛ синтетические (88888000000001…): нужны члену Совета (получатель бюллетеней),
  исполнителю и оператору Фонда (подпись актов); занятый ПИНФЛ не ставится.
- Сотрудник банка привязывается к первому активному банку.
- Существующие пользователи с такими логинами не трогаются.
- downgrade удаляет только эти логины.

НЕ ПРИМЕНЯТЬ НА БОЕВОЙ БАЗЕ: пароли известны и лежат в репозитории.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from src.auth.services.password_service import hash_password

# revision identifiers, used by Alembic.
revision: str = "c7b3e9a1f5d2"
down_revision: str | Sequence[str] | None = "e7a9c1d3f5b6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# username -> (роль, Ф.И.О., пароль, ПИНФЛ)
TEST_USERS: dict[str, tuple[str, str, str, str]] = {
    "qa_superadmin": ("SUPER_ADMIN", "Test Super Admin", "Test-SuperAdmin-2026", "88888000000001"),
    "qa_fund_operator": ("FUND_OPERATOR", "Test Fond Operatori", "Test-FundOp-2026", "88888000000002"),
    "qa_bank_employee": ("BANK_EMPLOYEE", "Test Bank Xodimi", "Test-Bank-2026", "88888000000003"),
    "qa_council_member": ("COUNCIL_MEMBER", "Test Kengash Aʼzosi", "Test-Council-2026", "88888000000004"),
    "qa_marketing": ("MARKETING", "Test Marketing", "Test-Marketing-2026", "88888000000005"),
    "qa_contractor": ("CONTRACTOR", "Test Ijrochi", "Test-Contractor-2026", "88888000000006"),
    "qa_hr_manager": ("HR_MANAGER", "Test Kadrlar Rahbari", "Test-HrManager-2026", "88888000000007"),
    "qa_hr_operator": ("HR_OPERATOR", "Test Kadrlar Operatori", "Test-HrOperator-2026", "88888000000008"),
    "qa_employee": ("EMPLOYEE", "Test Xodim", "Test-Employee-2026", "88888000000009"),
    "qa_applicant": ("APPLICANT", "Test Ariza Beruvchi", "Test-Applicant-2026", "88888000000010"),
}


def upgrade() -> None:
    conn = op.get_bind()
    bank_id = conn.scalar(
        sa.text("SELECT id FROM banks WHERE is_active ORDER BY id LIMIT 1")
    )

    for username, (role_code, full_name, password, pinfl) in TEST_USERS.items():
        if conn.scalar(sa.text("SELECT 1 FROM users WHERE username = :u"), {"u": username}):
            continue
        role = conn.execute(
            sa.text("SELECT id, is_superuser FROM roles WHERE code = :c"), {"c": role_code}
        ).first()
        if role is None:
            continue
        if conn.scalar(sa.text("SELECT 1 FROM users WHERE pinfl = :p"), {"p": pinfl}):
            pinfl = None

        user_id = conn.scalar(
            sa.text(
                "INSERT INTO users (username, hashed_password, full_name, pinfl, status, "
                "role_id, bank_id) VALUES (:u, :h, :n, :p, 'ACTIVE', :r, :b) RETURNING id"
            ),
            {
                "u": username,
                "h": hash_password(password),
                "n": full_name,
                "p": pinfl,
                "r": role.id,
                "b": bank_id if role_code == "BANK_EMPLOYEE" else None,
            },
        )
        # Эффективные права = права пользователя ∩ права роли: выдаём все права роли.
        if not role.is_superuser:
            conn.execute(
                sa.text(
                    "INSERT INTO user_permissions (user_id, permission_id) "
                    "SELECT :uid, permission_id FROM role_permissions WHERE role_id = :r"
                ),
                {"uid": user_id, "r": role.id},
            )


def downgrade() -> None:
    op.get_bind().execute(
        sa.text("DELETE FROM users WHERE username = ANY(:names)"),
        {"names": list(TEST_USERS)},
    )
