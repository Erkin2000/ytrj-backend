"""Сводка за год по операциям казначейства: показатели, графики и замечания бухгалтера."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date

from src.treasury.statement import deposit_rate

CREDIT = ("credit_to_bank", "credit_returned")
PAYROLL = ("opex_salary", "opex_social_tax")
YEAR_END_SHARE = 0.25


@dataclass
class Row:
    """Плоская операция для расчёта (без ORM)."""

    external_id: int
    account_number: str
    account_name: str
    currency: str
    op_date: date
    kind: str
    direction: str
    amount: float
    category: str
    bank: str | None
    contract_ref: str | None
    details: str | None


def _signed(row: Row) -> float:
    return row.amount if row.direction == "in" else -row.amount


def _total(rows: list[Row], *categories: str) -> float:
    return sum(r.amount for r in rows if r.category in categories)


def _round(value: float) -> float:
    return round(value, 2)


def build_dashboard(year: int, rows: list[Row]) -> dict:
    usd = [r for r in rows if r.currency == "USD"]
    uzs = [r for r in rows if r.currency != "USD"]

    credit_out = _total(uzs, "credit_to_bank")
    credit_returned = _total(uzs, "credit_returned")
    credit_dec = sum(
        r.amount for r in uzs if r.category == "credit_to_bank" and r.op_date.month == 12
    )
    venture = _total(uzs, "venture_capital")
    direct = [r for r in uzs if r.category == "direct_loan"]
    direct_total = sum(r.amount for r in direct)

    opex = [r for r in uzs if r.category.startswith("opex_")]
    opex_gross = sum(r.amount for r in opex if r.direction == "out")
    opex_refunds = sum(r.amount for r in opex if r.direction == "in")
    opex_net = opex_gross - opex_refunds
    payroll = -sum(_signed(r) for r in opex if r.category in PAYROLL)

    deposits = _deposits(uzs)
    rate = deposit_rate([r.details or "" for r in uzs if r.category.startswith("deposit")])
    interest = (
        sum(c["amount"] * c["days"] / 365 * rate for c in deposits["contracts"] if c["days"])
        if rate
        else 0.0
    )
    peak = max(deposits["balance"], key=lambda b: b["balance"], default=None)

    usd_capital = _total(usd, "usd_capital")
    usd_converted = _total(usd, "usd_conversion") - _total(usd, "usd_conversion_return")
    usd_repaid = sum(r.amount for r in usd if r.category.startswith("usd_repay"))

    kpis = {
        "usd_capital": _round(usd_capital),
        "usd_converted": _round(usd_converted),
        "usd_repaid": _round(usd_repaid),
        "credit_out": _round(credit_out),
        "credit_returned": _round(credit_returned),
        "credit_net": _round(credit_out - credit_returned),
        "credit_dec_share": round(credit_dec / credit_out, 4) if credit_out else 0,
        "venture": _round(venture),
        "direct_loans": _round(direct_total),
        "direct_count": len({r.external_id for r in direct}),
        "opex_gross": _round(opex_gross),
        "opex_refunds": _round(opex_refunds),
        "opex_net": _round(opex_net),
        "payroll_share": round(payroll / opex_net, 4) if opex_net else 0,
        "deposit_placed": _round(_total(uzs, "deposit_placed")),
        "deposit_peak": _round(peak["balance"]) if peak else 0,
        "deposit_peak_date": peak["date"] if peak else None,
        "deposit_rate": rate,
        "deposit_interest_estimate": _round(interest),
        "deployed": _round(venture + credit_out - credit_returned + direct_total),
    }

    programmes, monthly = _monthly(uzs)
    dates = [r.op_date for r in rows]
    return {
        "year": year,
        "period_from": min(dates).isoformat() if dates else None,
        "period_to": max(dates).isoformat() if dates else None,
        "accounts_count": len({r.account_number for r in rows}),
        "transactions_count": len({(r.account_number, r.external_id) for r in rows}),
        "kpis": kpis,
        "programmes": programmes,
        "monthly": monthly,
        "banks": _banks(uzs),
        "opex": sorted(
            (
                {"category": c, "amount": _round(-sum(_signed(r) for r in opex if r.category == c))}
                for c in {r.category for r in opex}
            ),
            key=lambda x: -x["amount"],
        ),
        "deposits": deposits,
        "usd_monthly": _usd_monthly(usd),
        "usd_banks": _by_bank([r for r in usd if r.category.startswith("usd_repay")]),
        "accounts": _accounts(rows),
        "findings": _findings(rows, kpis, direct),
    }


def _monthly(rows: list[Row]) -> tuple[list[dict], list[dict]]:
    programmes: dict[str, str | None] = {}
    sums: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for r in rows:
        if r.category == "venture_capital":
            key, label = "venture", None
        elif r.category in CREDIT:
            key, label = f"credit:{r.account_number}", r.account_name
        elif r.category == "direct_loan":
            key, label = "direct", None
        else:
            continue
        programmes.setdefault(key, label)
        sums[r.op_date.strftime("%Y-%m")][key] -= _signed(r)
    order = sorted(programmes, key=lambda k: (k != "venture", k == "direct", k))
    monthly = []
    for month in sorted(sums):
        items = [
            {"programme": k, "amount": _round(sums[month][k])} for k in order if sums[month].get(k)
        ]
        monthly.append(
            {"month": month, "total": _round(sum(i["amount"] for i in items)), "items": items}
        )
    return [{"key": k, "label": programmes[k]} for k in order], monthly


def _by_bank(rows: list[Row]) -> list[dict]:
    amounts: dict[str, float] = defaultdict(float)
    for r in rows:
        amounts[r.bank or "—"] += r.amount
    return sorted(
        ({"bank": b, "amount": _round(a)} for b, a in amounts.items()), key=lambda x: -x["amount"]
    )


def _banks(rows: list[Row]) -> list[dict]:
    paid = [r for r in rows if r.category == "credit_to_bank"]
    counts = Counter(r.bank or "—" for r in paid)
    return [{**item, "count": counts[item["bank"]]} for item in _by_bank(paid)]


def _deposits(rows: list[Row]) -> dict:
    placed = [r for r in rows if r.category == "deposit_placed"]
    matured = {
        r.contract_ref: r for r in rows if r.category == "deposit_matured" and r.contract_ref
    }
    contracts, events = [], defaultdict(float)
    for r in sorted(placed, key=lambda x: x.op_date):
        back = matured.get(r.contract_ref) if r.contract_ref else None
        contracts.append(
            {
                "contract": r.contract_ref,
                "bank": r.bank,
                "placed": r.op_date.isoformat(),
                "returned": back.op_date.isoformat() if back else None,
                "amount": _round(r.amount),
                "days": (back.op_date - r.op_date).days if back else None,
            }
        )
    # Остаток считается по всем движениям депозитного счёта, даже без пары по договору
    for r in rows:
        if r.category.startswith("deposit"):
            events[r.op_date] += r.amount if r.category == "deposit_placed" else -r.amount
    balance, running = [], 0.0
    for day in sorted(events):
        running += events[day]
        balance.append({"date": day.isoformat(), "balance": _round(running)})
    return {"contracts": contracts, "balance": balance}


def _usd_monthly(rows: list[Row]) -> list[dict]:
    months: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for r in rows:
        if r.category.startswith("usd_repay"):
            months[r.op_date.strftime("%Y-%m")][r.category.removeprefix("usd_repay_")] += r.amount
    return [
        {
            "month": m,
            "interest": _round(v["interest"]),
            "principal": _round(v["principal"]),
            "mixed": _round(v["mixed"]),
            "total": _round(sum(v.values())),
        }
        for m, v in sorted(months.items())
    ]


def _accounts(rows: list[Row]) -> list[dict]:
    accounts: dict[str, dict] = {}
    for r in rows:
        a = accounts.setdefault(
            r.account_number,
            {
                "account_number": r.account_number,
                "account_name": r.account_name,
                "currency": r.currency,
                "ids": set(),
                "inflow": 0.0,
                "outflow": 0.0,
            },
        )
        a["ids"].add(r.external_id)
        a["inflow" if r.direction == "in" else "outflow"] += r.amount
    result = []
    for a in sorted(accounts.values(), key=lambda x: (x["currency"] != "USD", x["account_number"])):
        result.append(
            {
                "account_number": a["account_number"],
                "account_name": a["account_name"],
                "currency": a["currency"],
                "count": len(a["ids"]),
                "inflow": _round(a["inflow"]),
                "outflow": _round(a["outflow"]),
                "net": _round(a["inflow"] - a["outflow"]),
            }
        )
    return result


def _findings(rows: list[Row], kpis: dict, direct: list[Row]) -> list[dict]:
    findings: list[dict] = []
    uzs = [r for r in rows if r.currency != "USD"]
    if uzs and not any(r.kind == "receipt" for r in uzs):
        findings.append({"code": "funding_missing"})
    if kpis["deposit_placed"] and kpis["deposit_interest_estimate"]:
        findings.append(
            {
                "code": "deposit_interest",
                "params": {
                    "amount": kpis["deposit_interest_estimate"],
                    "rate": kpis["deposit_rate"],
                },
            }
        )
    conversions = Counter((r.op_date, r.amount) for r in rows if r.category == "usd_conversion")
    for (day, amount), count in sorted(conversions.items()):
        if count > 1:
            findings.append(
                {
                    "code": "duplicate_conversion",
                    "params": {"date": day.isoformat(), "amount": _round(amount), "count": count},
                }
            )
    if kpis["credit_dec_share"] >= YEAR_END_SHARE:
        params = {"share": kpis["credit_dec_share"]}
        if direct:
            busiest, count = Counter(r.op_date for r in direct).most_common(1)[0]
            params |= {
                "direct_last_day": count,
                "direct_total": kpis["direct_count"],
                "date": busiest.isoformat(),
            }
        findings.append({"code": "year_end", "params": params})
    if kpis["credit_returned"]:
        findings.append({"code": "unused_credit", "params": {"amount": kpis["credit_returned"]}})
    if kpis["opex_net"]:
        findings.append({"code": "payroll_share", "params": {"share": kpis["payroll_share"]}})
    return findings
