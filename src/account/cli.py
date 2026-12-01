import argparse
import asyncio
import getpass
import os
import secrets
import string
import sys

from sqlalchemy import delete, select
from sqlalchemy.orm import selectinload

import src.models  # noqa: F401  (регистрирует все ORM-модели)
from src.account.models.user_model import UserORM, UserStatus
from src.application.models.bank_model import BankORM
from src.auth.models.refresh_token_model import RefreshTokenORM
from src.auth.services.password_service import hash_password
from src.config import settings
from src.database import async_session_maker_null_pool
from src.rbac.i18n import role_translations
from src.rbac.models.role_model import RoleORM, RoleTranslationORM
from src.rbac.permissions import ROLE_PRESETS, RoleCode

MIN_PASSWORD_LENGTH = 8


def read_password() -> str:
    password = os.environ.get("ADMIN_PASSWORD")

    if password is None:
        password = getpass.getpass("Пароль: ")
        if password != getpass.getpass("Повторите пароль: "):
            sys.exit("Пароли не совпадают.")

    if len(password) < MIN_PASSWORD_LENGTH:
        sys.exit(f"Пароль должен быть не короче {MIN_PASSWORD_LENGTH} символов.")

    return password


async def create_superuser(password: str, *, if_missing: bool = False) -> None:
    async with async_session_maker_null_pool() as session:
        if if_missing:
            exists = await session.scalar(
                select(UserORM.id).where(UserORM.username == settings.SUPERUSER)
            )
            if exists is not None:
                print(f"Суперпользователь {settings.SUPERUSER} уже существует, пропускаем.")
                return

        role = await session.scalar(select(RoleORM).where(RoleORM.code == RoleCode.SUPER_ADMIN))

        if role is None:
            name, description, _, _ = ROLE_PRESETS[RoleCode.SUPER_ADMIN]
            role = RoleORM(
                name=name,
                code=RoleCode.SUPER_ADMIN,
                description=description,
                is_superuser=True,
                is_system=True,
                translations=[
                    RoleTranslationORM(language=lang, name=n, description=d)
                    for lang, (n, d) in role_translations(
                        RoleCode.SUPER_ADMIN, name, description
                    ).items()
                ],
            )
            session.add(role)
            await session.flush()
        elif not role.is_superuser:
            sys.exit(f"Роль {RoleCode.SUPER_ADMIN} существует, но is_superuser=False.")

        user = await session.scalar(select(UserORM).where(UserORM.username == settings.SUPERUSER))

        if user is None:
            user = UserORM(username=settings.SUPERUSER, full_name="Super Admin")
            session.add(user)

        user.role_id = role.id
        user.status = UserStatus.ACTIVE
        user.hashed_password = hash_password(password)

        await session.flush()
        await session.execute(delete(RefreshTokenORM).where(RefreshTokenORM.user_id == user.id))
        await session.commit()

    print(f"Суперпользователь {settings.SUPERUSER} готов.")


async def set_password(username: str, password: str) -> None:
    async with async_session_maker_null_pool() as session:
        user = await session.scalar(select(UserORM).where(UserORM.username == username))

        if user is None:
            sys.exit(f"Пользователь {username} не найден.")

        user.hashed_password = hash_password(password)
        await session.execute(delete(RefreshTokenORM).where(RefreshTokenORM.user_id == user.id))
        await session.commit()

    print(f"Пароль пользователя {username} обновлён.")


# Тестовые учётки по ролям: username -> (роль, ФИО). APPLICANT входит только через SSO.
ROLE_USERS: dict[str, tuple[RoleCode, str]] = {
    "superadmin": (RoleCode.SUPER_ADMIN, "Super Admin (test)"),
    "fund_operator": (RoleCode.FUND_OPERATOR, "Оператор Фонда (test)"),
    "bank_employee": (RoleCode.BANK_EMPLOYEE, "Сотрудник банка (test)"),
    "council_member": (RoleCode.COUNCIL_MEMBER, "Член Совета (test)"),
    "marketing": (RoleCode.MARKETING, "Маркетинг (test)"),
    "contractor": (RoleCode.CONTRACTOR, "Исполнитель (test)"),
}


def generate_password(length: int = 12) -> str:
    alphabet = string.ascii_letters + string.digits
    while True:
        password = "".join(secrets.choice(alphabet) for _ in range(length))
        if any(c.isdigit() for c in password) and any(c.isupper() for c in password):
            return password


async def seed_role_users(*, reset: bool = False) -> None:
    """Создаёт по пользователю на каждую роль (кроме APPLICANT) с паролем.

    Существующих не трогает, если не передан reset (тогда пароль генерируется заново).
    Пароли печатаются один раз — в БД хранится только хеш.
    """
    created: list[tuple[str, str, str]] = []

    async with async_session_maker_null_pool() as session:
        bank_id = await session.scalar(
            select(BankORM.id).where(BankORM.is_active.is_(True)).order_by(BankORM.id).limit(1)
        )

        for username, (code, full_name) in ROLE_USERS.items():
            role = await session.scalar(
                select(RoleORM)
                .options(selectinload(RoleORM.permissions))
                .where(RoleORM.code == code)
            )
            if role is None:
                print(f"Роль {code} не найдена (alembic upgrade head?), пропускаем {username}.")
                continue

            user = await session.scalar(select(UserORM).where(UserORM.username == username))
            if user is not None and not reset:
                print(f"{username} уже существует, пропускаем (--reset чтобы сменить пароль).")
                continue

            if user is None:
                user = UserORM(username=username, full_name=full_name)
                session.add(user)

            password = generate_password()
            user.role_id = role.id
            user.status = UserStatus.ACTIVE
            user.hashed_password = hash_password(password)
            if code == RoleCode.BANK_EMPLOYEE:
                if bank_id is None:
                    sys.exit("Нет активного банка для bank_employee.")
                user.bank_id = bank_id
            # Эффективные права = права пользователя ∩ права роли: выдаём все права роли.
            user.permissions = [] if role.is_superuser else list(role.permissions)

            await session.flush()
            await session.execute(delete(RefreshTokenORM).where(RefreshTokenORM.user_id == user.id))
            created.append((code, username, password))

        await session.commit()

    if created:
        print()
        print(f"{'Роль':<16} {'Логин':<16} Пароль")
        for code, username, password in created:
            print(f"{code:<16} {username:<16} {password}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m src.account.cli")
    commands = parser.add_subparsers(dest="command", required=True)

    create_parser = commands.add_parser("create-superuser")
    create_parser.add_argument(
        "--if-missing",
        action="store_true",
        help="не трогать существующего пользователя (для идемпотентного запуска в Docker)",
    )

    set_password_parser = commands.add_parser("set-password")
    set_password_parser.add_argument("username")

    seed_parser = commands.add_parser(
        "seed-role-users", help="создать по пользователю с паролем на каждую роль"
    )
    seed_parser.add_argument(
        "--reset", action="store_true", help="перегенерировать пароли существующих"
    )

    args = parser.parse_args()

    if args.command == "seed-role-users":
        asyncio.run(seed_role_users(reset=args.reset))
        return

    password = read_password()

    if args.command == "create-superuser":
        asyncio.run(create_superuser(password, if_missing=args.if_missing))
    else:
        asyncio.run(set_password(args.username, password))


if __name__ == "__main__":
    main()
