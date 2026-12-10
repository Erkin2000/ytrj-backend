from fastapi import UploadFile
from sqlalchemy import Integer, delete, extract, func, or_, select

from src.common.responses.exceptions import (
    TreasuryAccountNotFoundException,
    TreasuryStatementNotFoundException,
    TreasuryUploadException,
)
from src.treasury.analytics import Row, build_dashboard
from src.treasury.models.treasury_model import (
    TreasuryAccountORM,
    TreasuryStatementORM,
    TreasuryTransactionORM,
)
from src.treasury.schemas.treasury_schema import TreasuryTransactionFilterDTO
from src.treasury.statement import StatementError, account_name_from_file, parse_statement

MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_FILES = 30
EXTENSIONS = (".xlsx", ".xlsm")


def _user(user) -> dict | None:
    if user is None:
        return None
    return {"id": user.id, "full_name": user.full_name, "username": user.username}


def _statement(s: TreasuryStatementORM) -> dict:
    return {
        "id": s.id,
        "account_number": s.account_number,
        "account_name": s.account.name,
        "currency": s.account.currency,
        "period_from": s.period_from,
        "period_to": s.period_to,
        "file_name": s.file_name,
        "rows_count": s.rows_count,
        "uploaded_by": _user(s.uploaded_by),
        "created_at": s.created_at,
    }


def _transaction(t: TreasuryTransactionORM) -> dict:
    return {
        "id": t.id,
        "external_id": t.external_id,
        "account_number": t.account_number,
        "account_name": t.account.name,
        "currency": t.account.currency,
        "date": t.op_date,
        "kind": t.kind,
        "direction": t.direction,
        "amount": float(t.amount),
        "category": t.category,
        "budget_code": t.budget_code,
        "counterparty": t.counterparty,
        "bank": t.bank,
        "doc_no": t.doc_no,
        "details": t.details,
    }


class TreasuryService:
    def __init__(self, db):
        self.db = db
        self.session = db.session

    async def upload(self, user, files: list[UploadFile]) -> dict:
        if not files:
            raise TreasuryUploadException("No files")
        if len(files) > MAX_FILES:
            raise TreasuryUploadException(f"At most {MAX_FILES} files at once")
        uploaded, failed = [], []
        for file in files:
            name = (file.filename or "statement.xlsx").rsplit("/", 1)[-1][:255]
            content = await file.read(MAX_FILE_BYTES + 1)
            if not name.lower().endswith(EXTENSIONS):
                failed.append({"file_name": name, "error": "bad_file"})
                continue
            if len(content) > MAX_FILE_BYTES:
                failed.append({"file_name": name, "error": "too_large"})
                continue
            try:
                statement = parse_statement(content)
            except StatementError as exc:
                failed.append({"file_name": name, "error": exc.code})
                continue
            uploaded.append(await self._store(user, name, statement))
        await self.db.commit()
        return {"uploaded": uploaded, "failed": failed}

    async def _store(self, user, file_name: str, statement) -> dict:
        account = await self.session.get(TreasuryAccountORM, statement.account_number)
        if account is None:
            account = TreasuryAccountORM(
                account_number=statement.account_number,
                name=account_name_from_file(
                    file_name, statement.account_number, statement.currency
                ),
                currency=statement.currency,
            )
            self.session.add(account)
            await self.session.flush()

        ids = list({line.external_id for line in statement.lines})
        replaced = 0
        for start in range(0, len(ids), 1000):
            chunk = ids[start : start + 1000]
            result = await self.session.execute(
                delete(TreasuryTransactionORM).where(
                    TreasuryTransactionORM.account_number == statement.account_number,
                    TreasuryTransactionORM.external_id.in_(chunk),
                )
            )
            replaced += result.rowcount or 0

        record = TreasuryStatementORM(
            account_number=statement.account_number,
            file_name=file_name,
            period_from=statement.period_from,
            period_to=statement.period_to,
            rows_count=len(ids),
            uploaded_by_id=user.id,
        )
        self.session.add(record)
        await self.session.flush()
        self.session.add_all(
            TreasuryTransactionORM(
                statement_id=record.id,
                account_number=statement.account_number,
                **line.__dict__,
            )
            for line in statement.lines
        )
        await self.session.flush()
        # Старые выписки, у которых не осталось операций, больше ничего не показывают
        await self.session.execute(
            delete(TreasuryStatementORM).where(
                TreasuryStatementORM.account_number == statement.account_number,
                TreasuryStatementORM.id != record.id,
                ~select(TreasuryTransactionORM.id)
                .where(TreasuryTransactionORM.statement_id == TreasuryStatementORM.id)
                .exists(),
            )
        )
        return {
            "file_name": file_name,
            "account_number": account.account_number,
            "account_name": account.name,
            "currency": account.currency,
            "period_from": statement.period_from,
            "period_to": statement.period_to,
            "rows": len(ids),
            "replaced": replaced,
        }

    async def statements(self) -> list[dict]:
        result = await self.session.scalars(
            select(TreasuryStatementORM).order_by(
                TreasuryStatementORM.created_at.desc(), TreasuryStatementORM.id.desc()
            )
        )
        return [_statement(s) for s in result.all()]

    async def delete_statement(self, statement_id: int) -> None:
        statement = await self.session.get(TreasuryStatementORM, statement_id)
        if statement is None:
            raise TreasuryStatementNotFoundException()
        await self.session.delete(statement)
        await self.db.commit()

    async def rename_account(self, account_number: str, name: str) -> dict:
        account = await self.session.get(TreasuryAccountORM, account_number)
        if account is None:
            raise TreasuryAccountNotFoundException()
        account.name = name
        await self.db.commit()
        return {
            "account_number": account.account_number,
            "name": account.name,
            "currency": account.currency,
        }

    async def years(self) -> list[int]:
        year = extract("year", TreasuryTransactionORM.op_date).cast(Integer)
        result = await self.session.scalars(select(year).distinct().order_by(year.desc()))
        return list(result.all())

    async def dashboard(self, year: int) -> dict:
        stmt = (
            select(TreasuryTransactionORM, TreasuryAccountORM.name, TreasuryAccountORM.currency)
            .join(TreasuryAccountORM)
            .where(extract("year", TreasuryTransactionORM.op_date) == year)
        )
        rows = [
            Row(
                external_id=t.external_id,
                account_number=t.account_number,
                account_name=name,
                currency=currency,
                op_date=t.op_date,
                kind=t.kind,
                direction=t.direction,
                amount=float(t.amount),
                category=t.category,
                bank=t.bank,
                contract_ref=t.contract_ref,
                details=t.details,
            )
            for t, name, currency in (await self.session.execute(stmt)).all()
        ]
        return build_dashboard(year, rows)

    async def transactions(
        self, filters: TreasuryTransactionFilterDTO, page: int, per_page: int | None
    ) -> dict:
        per_page = per_page or 20
        stmt = select(TreasuryTransactionORM)
        if filters.year:
            stmt = stmt.where(extract("year", TreasuryTransactionORM.op_date) == filters.year)
        if filters.account:
            stmt = stmt.where(TreasuryTransactionORM.account_number == filters.account)
        if filters.category:
            stmt = stmt.where(TreasuryTransactionORM.category == filters.category)
        if filters.direction:
            stmt = stmt.where(TreasuryTransactionORM.direction == filters.direction)
        if filters.search:
            like = f"%{filters.search}%"
            stmt = stmt.where(
                or_(
                    TreasuryTransactionORM.counterparty.ilike(like),
                    TreasuryTransactionORM.details.ilike(like),
                    TreasuryTransactionORM.doc_no.ilike(like),
                )
            )
        total = await self.session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        stmt = stmt.order_by(
            TreasuryTransactionORM.op_date.desc(),
            TreasuryTransactionORM.external_id.desc(),
            TreasuryTransactionORM.line_no,
        )
        result = await self.session.scalars(stmt.offset((page - 1) * per_page).limit(per_page))
        return {
            "items": [_transaction(t) for t in result.all()],
            "pagination": {
                "page": page,
                "per_page": per_page,
                "total": total,
                "pages": -(-total // per_page),
            },
        }
