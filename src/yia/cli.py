"""Интеграция заявок с YIA Portal: ключи доступа к list и ручная постановка в push.

python -m src.yia.cli create-key --name "YIA test"    # ключ печатается один раз
python -m src.yia.cli list-keys
python -m src.yia.cli expire-key 3 --hours 48         # ротация: старый ключ живёт ещё 48 ч
python -m src.yia.cli expire-key 3                    # отозвать сразу
python -m src.yia.cli enqueue 15 16                   # отправить заявки ещё раз
python -m src.yia.cli enqueue --updated-from 2026-12-01T00:00:00+05:00
python -m src.yia.cli enqueue --failed                # повторить «не отправленные»
python -m src.yia.cli queue
"""

import argparse
import asyncio
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, text, update

import src.models  # noqa: F401  (регистрирует все ORM-модели)
from src.application.models.application_model import ApplicationORM
from src.database import async_session_maker_null_pool
from src.yia.auth import generate_key, hash_key
from src.yia.models import YiaApiKeyORM, YiaApplicationTombstoneORM, YiaPushQueueORM
from src.yia.push import ENQUEUE


async def create_key(name: str) -> None:
    key = generate_key()
    async with async_session_maker_null_pool() as session:
        api_key = YiaApiKeyORM(name=name, key_prefix=key[:12], key_hash=hash_key(key))
        session.add(api_key)
        await session.commit()
        print(f"Ключ #{api_key.id} «{name}» создан. Передайте его порталу по защищённому каналу;")
        print("в БД хранится только хэш, повторно показать ключ нельзя:\n")
        print(key)


async def list_keys() -> None:
    async with async_session_maker_null_pool() as session:
        keys = await session.scalars(select(YiaApiKeyORM).order_by(YiaApiKeyORM.id))
        now = datetime.now(UTC)
        for k in keys:
            state = "активен"
            if k.expires_at is not None:
                state = ("истёк " if k.expires_at <= now else "действует до ") + str(k.expires_at)
            print(f"#{k.id}  {k.key_prefix}…  {k.name}  {state}  last_used={k.last_used_at}")


async def expire_key(key_id: int, hours: float) -> None:
    expires_at = datetime.now(UTC) + timedelta(hours=hours)
    async with async_session_maker_null_pool() as session:
        result = await session.execute(
            update(YiaApiKeyORM).where(YiaApiKeyORM.id == key_id).values(expires_at=expires_at)
        )
        await session.commit()
    if result.rowcount:
        print(f"Ключ #{key_id} действует до {expires_at.isoformat()}")
    else:
        print(f"Ключ #{key_id} не найден")


async def enqueue(ids: list[int], updated_from: str | None, failed: bool) -> None:
    async with async_session_maker_null_pool() as session:
        targets = set(ids)
        if updated_from:
            since = datetime.fromisoformat(updated_from)
            targets |= set(
                await session.scalars(
                    select(ApplicationORM.id).where(ApplicationORM.updated_at >= since)
                )
            )
            targets |= set(
                await session.scalars(
                    select(YiaApplicationTombstoneORM.application_id).where(
                        YiaApplicationTombstoneORM.updated_at >= since
                    )
                )
            )
        if failed:
            targets |= set(
                await session.scalars(
                    select(YiaPushQueueORM.application_id).where(
                        YiaPushQueueORM.failed_at.is_not(None)
                    )
                )
            )
        for application_id in sorted(targets):
            await session.execute(ENQUEUE, {"id": application_id})
        await session.commit()
    print(f"В очередь push поставлено заявок: {len(targets)}")


async def queue_status() -> None:
    async with async_session_maker_null_pool() as session:
        q = YiaPushQueueORM
        total = await session.scalar(select(func.count()).select_from(q))
        failed = await session.scalar(
            select(func.count()).select_from(q).where(q.failed_at.is_not(None))
        )
        print(f"В очереди: {total}, из них «не отправлено»: {failed}")
        rows = await session.execute(
            text(
                "SELECT application_id, attempts, next_attempt_at, last_http_status, "
                "last_request_id, failed_at FROM yia_application_push_queue "
                "ORDER BY next_attempt_at LIMIT 50"
            )
        )
        for row in rows:
            print("  ", dict(row._mapping))


def main() -> None:
    parser = argparse.ArgumentParser(description="Интеграция заявок с YIA Portal")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("create-key", help="выдать ключ порталу для list и файлов")
    p.add_argument("--name", required=True)
    sub.add_parser("list-keys", help="ключи (без самих значений)")
    p = sub.add_parser("expire-key", help="ограничить срок ключа (ротация / отзыв)")
    p.add_argument("key_id", type=int)
    p.add_argument("--hours", type=float, default=0, help="сколько ещё действует (0 — сразу)")
    p = sub.add_parser("enqueue", help="поставить заявки в очередь push")
    p.add_argument("ids", nargs="*", type=int)
    p.add_argument("--updated-from", help="все заявки с updated_at >= (ISO 8601)")
    p.add_argument("--failed", action="store_true", help="все «не отправленные»")
    sub.add_parser("queue", help="состояние очереди push")

    args = parser.parse_args()
    if args.command == "create-key":
        asyncio.run(create_key(args.name))
    elif args.command == "list-keys":
        asyncio.run(list_keys())
    elif args.command == "expire-key":
        asyncio.run(expire_key(args.key_id, args.hours))
    elif args.command == "enqueue":
        if not (args.ids or args.updated_from or args.failed):
            parser.error("укажите id заявок, --updated-from или --failed")
        asyncio.run(enqueue(args.ids, args.updated_from, args.failed))
    else:
        asyncio.run(queue_status())


if __name__ == "__main__":
    main()
