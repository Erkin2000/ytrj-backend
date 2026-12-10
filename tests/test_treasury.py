from io import BytesIO

import pytest
from openpyxl import Workbook
from sqlalchemy import text

from src.treasury.statement import account_name_from_file, parse_statement
from tests.conftest import data, db_run

BASE = "/api/v1/accounting/treasury"
UZS_ACCOUNT = "307910860299999047908225004"
DEP_ACCOUNT = "307910860299999018527225001"
USD_ACCOUNT = "307910840299999047908225001"
HEADER = [
    "ID", "Тип документа", "№ докум.", "Дата", "Сумма", "Плательщик", "Получатель",
    "Детали платежи", "Статьи расходов", "Вид", "Фин. Год",
]  # fmt: skip
TREASURY = "201122919 Иктисодиёт ва молия вазирлиги Ягона газна хисобвараги 23402000300100001010"
XALQ = "207215726 O`ZBEKISTON RESPUBLIKASI AKSIYADORLIK TIJORAT XALQ BANKI 29801000300100001555 01"
ANOR = '207324986 "ANOR BANK" АЖ 29896000900001183300 01183'


def workbook(account: str, rows: list[list]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.append(["Информация о движении средств по лицевым счетам"])
    ws.append(["YOSHLAR TADBIRKORLIGINI RIVOJLANTIRISH DAVLAT MAQSADLI JAMG‘ARMASI"])
    ws.append([account])
    ws.append(["01.01.2025 - 31.12.2025"])
    ws.append([])
    ws.append(HEADER)
    for row in rows:
        ws.append(row)
    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def credit_rows() -> list[list]:
    pay = "Предоплата 100% за Услуги по возмещению финансовых расходов. Ст. 48.21190"
    back = "17.07.2025 yildagi №BK-2/2025-sonli kredit Bosh kelishuviga asosan mablag` qaytarildi"
    return [
        [9001, "Расход", "1", "05.11.2025", 400000000, "", XALQ, pay, "4821190;40000000000;", "Расход", 2025],
        [9002, "Расход", "2", "26.12.2025", 600000000, "", XALQ, pay, "4821190;60000000000;", "Расход", 2025],
        [9003, "Поступление", "3", "29.12.2025", 100000000, TREASURY, TREASURY, back, "4821190;10000000000;", "Возврат", 2025],
    ]  # fmt: skip


def deposit_rows() -> list[list]:
    put = "СТИР 311937149: Yoshlar tadbirkorligi jamgarmasi сог.заявке№12136 от 22.10.2025. депозит"
    ret = "Возврат основной суммы в бюджет BT12136 от 22.10.2025 под 14.1 % до 20.12.2025г"
    return [
        [9101, "Расход", "1", "22.10.2025", 50000000000, "", ANOR, put, "4911100;5000000000000;", "Расход", 2025],
        [9102, "Поступление", "2", "22.12.2025", 50000000000, TREASURY, TREASURY, ret, "4911100;5000000000000;", "Возврат", 2025],
    ]  # fmt: skip


def usd_rows() -> list[list]:
    cap = "PQ-60-son qarori 2-ilova 1.3 bandiga asosan jamg`armaga o`tkazilmoqda"
    conv = "Средства для конвертации по электронной заявке ID=6029"
    rep = "JSCB MICROCREDITBANK BOSH KEL. YILLIK 2 FOIZDAN JALB QIL. KREDITDAN FOIZ TO`LOVI"
    return [
        [9201, "Поступление", "1", "07.03.2025", 1000000, TREASURY, TREASURY, cap, "", "Поступление", 2025],
        [9202, "Расход", "2", "23.09.2025", 400000, "", TREASURY, conv, "4821190;40000000;", "Расход", 2025],
        [9203, "Расход", "3", "23.09.2025", 400000, "", TREASURY, conv, "4821190;40000000;", "Расход", 2025],
        [9204, "Поступление", "4", "23.09.2025", 400000, TREASURY, TREASURY, "Возврат средств", "", "Возврат", 2025],
        [9205, "Поступление", "5", "31.07.2025", 1500.5, TREASURY, TREASURY, rep, "", "Поступление", 2025],
    ]  # fmt: skip


# ---------- разбор файла ----------


def test_parse_classifies_credit_rows():
    statement = parse_statement(workbook(UZS_ACCOUNT, credit_rows()))
    assert statement.account_number == UZS_ACCOUNT
    assert statement.currency == "UZS"
    assert str(statement.period_from) == "2025-01-01"
    assert [line.category for line in statement.lines] == [
        "credit_to_bank",
        "credit_to_bank",
        "credit_returned",
    ]
    assert statement.lines[0].bank == "Xalq banki"


def test_parse_splits_multi_article_rows():
    rows = [
        [9301, "Расход", "1", "02.09.2025", 142754231, "", XALQ, "з/п", "4111100;14172225000;4111230;103198100;", "Расход", 2025],
    ]  # fmt: skip
    statement = parse_statement(workbook("307910860299999047908225009", rows))
    assert [(line.budget_code, float(line.amount)) for line in statement.lines] == [
        ("4111100", 141722250.0),
        ("4111230", 1031981.0),
    ]
    assert {line.category for line in statement.lines} == {"opex_salary"}


def test_parse_usd_and_rejects_other_files():
    statement = parse_statement(workbook(USD_ACCOUNT, usd_rows()))
    assert statement.currency == "USD"
    assert [line.category for line in statement.lines] == [
        "usd_capital",
        "usd_conversion",
        "usd_conversion",
        "usd_conversion_return",
        "usd_repay_interest",
    ]

    wb = Workbook()
    wb.active.append(["Just a table"])
    out = BytesIO()
    wb.save(out)
    from src.treasury.statement import StatementError

    with pytest.raises(StatementError) as exc:
        parse_statement(out.getvalue())
    assert exc.value.code == "not_treasury_statement"
    with pytest.raises(StatementError) as exc:
        parse_statement(b"not an excel file")
    assert exc.value.code == "bad_file"


def test_account_name_from_file():
    assert (
        account_name_from_file(
            "307910860262777047908225004_100_mln_so'mgacha_imtiyozli_kredit_Yoshlar.xlsm",
            UZS_ACCOUNT,
            "UZS",
        )
        == "100 mln so'mgacha imtiyozli kredit"
    )
    assert (
        account_name_from_file(
            "307910840262777047908225001_Yoshlar_ishlari.xlsm", USD_ACCOUNT, "USD"
        )
        == "Hisob raqam …225001 (USD)"
    )


# ---------- API ----------


@pytest.fixture
def clean():
    def run_cleanup():
        async def run(session):
            await session.execute(
                text(
                    "DELETE FROM treasury_accounts WHERE account_number LIKE '30791086029999%' "
                    "OR account_number LIKE '30791084029999%'"
                )
            )

        db_run(run)

    run_cleanup()
    yield
    run_cleanup()


def upload(client, headers, *files):
    return client.post(
        f"{BASE}/statements",
        headers=headers,
        files=[("files", (name, content, "application/vnd.ms-excel")) for name, content in files],
    )


def test_upload_dashboard_and_replace(client, superadmin, clean):
    r = upload(
        client,
        superadmin,
        (f"{UZS_ACCOUNT}_100_mln_kredit_Yoshlar.xlsx", workbook(UZS_ACCOUNT, credit_rows())),
        (f"{DEP_ACCOUNT}_DEPOZIT_Yoshlar.xlsx", workbook(DEP_ACCOUNT, deposit_rows())),
        (f"{USD_ACCOUNT}_Yoshlar.xlsx", workbook(USD_ACCOUNT, usd_rows())),
        ("notes.xlsx", b"junk"),
    )
    assert r.status_code == 200, r.text
    result = data(r)
    assert [u["rows"] for u in result["uploaded"]] == [3, 2, 5]
    assert result["failed"] == [{"file_name": "notes.xlsx", "error": "bad_file"}]

    assert 2025 in data(client.get(f"{BASE}/years", headers=superadmin))

    # Повторная загрузка того же счёта не задваивает операции
    again = data(upload(client, superadmin, ("again.xlsx", workbook(UZS_ACCOUNT, credit_rows()))))
    assert again["uploaded"][0]["replaced"] == 3
    statements = [
        s for s in data(client.get(f"{BASE}/statements", headers=superadmin))
        if s["account_number"] == UZS_ACCOUNT
    ]  # fmt: skip
    assert len(statements) == 1 and statements[0]["file_name"] == "again.xlsx"

    page = data(
        client.get(
            f"{BASE}/transactions",
            headers=superadmin,
            params={"account": UZS_ACCOUNT, "category": "credit_to_bank"},
        )
    )
    assert page["pagination"]["total"] == 2
    assert page["items"][0]["date"] == "2025-12-26"

    dash = data(client.get(f"{BASE}/dashboard", headers=superadmin, params={"year": 2025}))
    k = dash["kpis"]
    assert k["credit_out"] >= 1_000_000_000
    assert any(b["bank"] == "Xalq banki" for b in dash["banks"])
    codes = {f["code"] for f in dash["findings"]}
    assert {"duplicate_conversion", "unused_credit", "deposit_interest"} <= codes
    contract = next(c for c in dash["deposits"]["contracts"] if c["contract"] == "BT12136")
    assert contract["days"] == 61 and contract["bank"] == "Anor bank"
    usd = next(a for a in dash["accounts"] if a["account_number"] == USD_ACCOUNT)
    assert usd["currency"] == "USD" and usd["count"] == 5

    r = client.patch(
        f"{BASE}/accounts/{UZS_ACCOUNT}", headers=superadmin, json={"name": "Kredit ≤100 mln"}
    )
    assert data(r)["name"] == "Kredit ≤100 mln"

    r = client.delete(f"{BASE}/statements/{statements[0]['id']}", headers=superadmin)
    assert r.status_code == 200
    page = data(
        client.get(f"{BASE}/transactions", headers=superadmin, params={"account": UZS_ACCOUNT})
    )
    assert page["pagination"]["total"] == 0


def test_requires_permission(client, api, role_ids, clean):
    headers, _ = api.staff(role_id=role_ids["HR_MANAGER"], full_name="TEST HR")
    assert (
        client.get(f"{BASE}/dashboard", headers=headers, params={"year": 2025}).status_code == 403
    )
    r = upload(client, headers, ("a.xlsx", workbook(UZS_ACCOUNT, credit_rows())))
    assert r.status_code == 403
