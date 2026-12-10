"""Задачи: права, жизненный цикл с оценкой, доска, файлы, отчёты, KPI, уведомления."""

import asyncio
import io
from datetime import datetime, timedelta

import pytest
from sqlalchemy import text

from src.database import async_session_maker_null_pool
from src.task.enums import TASHKENT_TZ
from src.task.scheduler import remind
from src.task.services.common import is_workday, today
from tests.conftest import data, db_run, db_scalar, png_bytes, tr

TASKS = "/api/v1/tasks"
REPORTS = "/api/v1/daily-reports"
NOTIFICATIONS = "/api/v1/notifications"
ROLE_CODE = "TEST_TASKS_DIRECTOR"
ALL_TASKS = ["tasks.create", "tasks.read", "tasks.update", "tasks.delete", "tasks.approve"]


@pytest.fixture(scope="module")
def director_role(client, superadmin):
    body = {
        "code": ROLE_CODE,
        "translations": tr("TEST Директор задач", "TEST Direktor", "TEST Director"),
        "permissions": ALL_TASKS,
    }
    r = client.post("/api/v1/roles", headers=superadmin, json=body)
    assert r.status_code == 201, r.text
    yield data(r)["id"]

    async def run(session):
        await session.execute(
            text("DELETE FROM users WHERE role_id = (SELECT id FROM roles WHERE code = :c)"),
            {"c": ROLE_CODE},
        )
        await session.execute(text("DELETE FROM roles WHERE code = :c"), {"c": ROLE_CODE})

    db_run(run)


@pytest.fixture
def people(api, role_ids, director_role):
    """Директор с tasks.*, два сотрудника без прав на задачи, заявитель."""
    director, director_me = api.staff(
        role_id=director_role, permissions=ALL_TASKS, full_name="TEST Direktor"
    )
    worker, worker_me = api.staff(role_id=role_ids["MARKETING"], full_name="TEST Ishchi")
    other, other_me = api.staff(role_id=role_ids["MARKETING"], full_name="TEST Boshqa")
    login, _ = api.sso_login(full_name="TEST Applicant")
    cards: list[int] = []
    yield {
        "director": (director, director_me["id"]),
        "worker": (worker, worker_me["id"]),
        "other": (other, other_me["id"]),
        "applicant": (login["headers"], None),
        "cards": cards,
    }

    async def run(session):
        if cards:
            await session.execute(
                text("DELETE FROM hr_employees WHERE id = ANY(:ids)"), {"ids": cards}
            )

    db_run(run)


def hr_card(people, user_id: int) -> None:
    """Активная карточка в кадрах — человек обязан писать ежедневный отчёт."""

    async def run(session):
        return (
            await session.execute(
                text(
                    "INSERT INTO hr_employees (kind, status, user_id, full_name, education, "
                    "experience, languages, duties) VALUES ('STAFF', 'ACTIVE', :u, 'TEST Card', "
                    "'[]', '[]', '[]', '[]') RETURNING id"
                ),
                {"u": user_id},
            )
        ).scalar_one()

    people["cards"].append(db_run(run))


def create(client, headers, **body):
    body.setdefault("title", "TEST vazifa")
    r = client.post(TASKS, headers=headers, json=body)
    assert r.status_code == 201, r.text
    return data(r)


def notifications(client, headers) -> list[dict]:
    return data(client.get(NOTIFICATIONS, headers=headers))["items"]


def test_permissions(client, people):
    director, director_id = people["director"]
    worker, worker_id = people["worker"]
    other, other_id = people["other"]
    applicant, _ = people["applicant"]

    # Себе — без прав; другому — нужно tasks.create.
    mine = create(client, worker, title="TEST oʻzimga")
    assert mine["assignee"]["id"] == worker_id and mine["creator"]["id"] == worker_id
    r = client.post(TASKS, headers=worker, json={"title": "TEST boshqaga", "assignee_id": other_id})
    assert r.status_code == 403

    # Заявитель — не сотрудник.
    assert client.get(TASKS, headers=applicant).status_code == 403
    assert client.post(TASKS, headers=applicant, json={"title": "TEST x"}).status_code == 403

    # Чужая задача без tasks.read — 404; «все» без tasks.read — 403.
    assert client.get(f"{TASKS}/{mine['id']}", headers=other).status_code == 404
    assert client.get(TASKS, headers=other, params={"scope": "all"}).status_code == 403
    assert client.get(f"{TASKS}/{mine['id']}", headers=director).status_code == 200
    ids = [
        t["id"] for t in data(client.get(TASKS, headers=director, params={"scope": "all"}))["items"]
    ]
    assert mine["id"] in ids

    # Заявителя нельзя назначить исполнителем.
    applicant_id = db_scalar(
        text("SELECT id FROM users WHERE full_name = 'TEST Applicant' ORDER BY id DESC LIMIT 1")
    )
    r = client.post(TASKS, headers=director, json={"title": "TEST z", "assignee_id": applicant_id})
    assert r.status_code == 400 and r.json()["code"] == "task_assignee"

    # Исполнитель не может быть своим проверяющим.
    r = client.post(
        TASKS,
        headers=director,
        json={"title": "TEST z", "assignee_id": worker_id, "reviewer_id": worker_id},
    )
    assert r.status_code == 400 and r.json()["code"] == "task_self_review"

    # Постановщик удаляет свою задачу, пока она не начата; чужую — нельзя.
    assert client.delete(f"{TASKS}/{mine['id']}", headers=other).status_code == 404
    assert client.delete(f"{TASKS}/{mine['id']}", headers=worker).status_code == 200


def test_lifecycle_with_grading(client, people):
    director, director_id = people["director"]
    worker, worker_id = people["worker"]
    other, _ = people["other"]
    due = (today() + timedelta(days=3)).isoformat()

    task = create(
        client,
        director,
        title="TEST Hisobot",
        assignee_id=worker_id,
        priority="HIGH",
        due_date=due,
        checklist=["Maʼlumot", "Jadval"],
        labels=["moliya", "Moliya"],
    )
    assert task["reviewer"]["id"] == director_id  # постановщик — проверяющий по умолчанию
    assert task["labels"] == ["moliya"]
    assert task["checklist_total"] == 2 and task["status"] == "TODO"
    tid = task["id"]
    assert any(n["type"] == "TASK_ASSIGNED" for n in notifications(client, worker))

    # Посторонний не видит и не двигает.
    assert client.post(f"{TASKS}/{tid}/start", headers=other).status_code == 404

    r = client.put(f"{TASKS}/{tid}/progress", headers=worker, json={"progress": 30})
    assert data(r)["status"] == "IN_PROGRESS" and data(r)["progress"] == 30
    item = data(r)["checklist"][0]
    r = client.patch(f"{TASKS}/{tid}/checklist/{item['id']}", headers=worker, json={"done": True})
    assert data(r)["checklist_done"] == 1

    # Исполнитель сдаёт — не может принять сам.
    r = client.post(f"{TASKS}/{tid}/submit", headers=worker, json={"result_note": "Tayyor"})
    assert data(r)["status"] == "REVIEW" and data(r)["progress"] == 100
    assert any(n["type"] == "TASK_SUBMITTED" for n in notifications(client, director))
    r = client.post(f"{TASKS}/{tid}/accept", headers=worker, json={"score": 100})
    assert r.status_code == 400 and r.json()["code"] == "task_self_review"
    review = [
        t["id"]
        for t in data(client.get(TASKS, headers=director, params={"scope": "review"}))["items"]
    ]
    assert tid in review

    # Возврат на доработку, повторная сдача, приём с оценкой.
    r = client.post(f"{TASKS}/{tid}/return", headers=director, json={"comment": "Jadval yoʻq"})
    assert data(r)["status"] == "RETURNED" and data(r)["rework_count"] == 1
    assert any(n["type"] == "TASK_RETURNED" for n in notifications(client, worker))
    client.post(f"{TASKS}/{tid}/submit", headers=worker, json={})
    r = client.post(
        f"{TASKS}/{tid}/accept", headers=director, json={"score": 85, "comment": "Yaxshi"}
    )
    done = data(r)
    # Один возврат — минус 10 баллов (настройка по умолчанию): 85 → 75.
    assert done["status"] == "DONE" and done["score"] == 75 and done["on_time"] is True
    assert done["score_penalty"] == 10 and done["review_outcome"] == "GOOD"
    assert done["reviewed_by"]["id"] == director_id
    assert any(
        n["type"] == "TASK_ACCEPTED" and n["params"]["score"] == 75
        for n in notifications(client, worker)
    )
    # Повторно принять нельзя; переоткрыть — оценка сбрасывается.
    r = client.post(f"{TASKS}/{tid}/accept", headers=director, json={"score": 10})
    assert r.status_code == 400 and r.json()["code"] == "task_transition"
    r = client.post(f"{TASKS}/{tid}/reopen", headers=director)
    assert data(r)["status"] == "IN_PROGRESS" and data(r)["score"] is None
    assert data(r)["score_penalty"] is None and data(r)["review_outcome"] is None

    events = [e["type"] for e in data(client.get(f"{TASKS}/{tid}/events", headers=worker))]
    assert events[:2] == ["CREATED", "PROGRESS"] and "ACCEPTED" in events and "REOPENED" in events


def test_late_submission_is_not_on_time(client, people):
    director, _ = people["director"]
    worker, worker_id = people["worker"]
    yesterday = (today() - timedelta(days=1)).isoformat()
    task = create(client, director, title="TEST kech", assignee_id=worker_id, due_date=yesterday)
    assert task["overdue"] is True
    ids = [
        t["id"]
        for t in data(client.get(TASKS, headers=worker, params={"overdue": "true"}))["items"]
    ]
    assert task["id"] in ids
    client.post(f"{TASKS}/{task['id']}/submit", headers=worker, json={})
    r = client.post(f"{TASKS}/{task['id']}/accept", headers=director, json={"score": 70})
    assert data(r)["on_time"] is False


def test_self_task_without_reviewer_graded_by_approver(client, people):
    director, _ = people["director"]
    worker, _ = people["worker"]
    other, _ = people["other"]
    task = create(client, worker, title="TEST oʻzimga")
    assert task["reviewer"] is None
    client.post(f"{TASKS}/{task['id']}/submit", headers=worker, json={})
    # Без tasks.approve и не проверяющий — нельзя; с tasks.approve — можно.
    assert (
        client.post(f"{TASKS}/{task['id']}/accept", headers=other, json={"score": 50}).status_code
        == 404
    )
    review = [
        t["id"]
        for t in data(client.get(TASKS, headers=director, params={"scope": "review"}))["items"]
    ]
    assert task["id"] in review
    r = client.post(f"{TASKS}/{task['id']}/accept", headers=director, json={"score": 90})
    assert data(r)["score"] == 90


def test_board_move_and_comments(client, people):
    director, _ = people["director"]
    worker, worker_id = people["worker"]
    task = create(client, director, title="TEST doska", assignee_id=worker_id)
    tid = task["id"]

    board = data(client.get(f"{TASKS}/board", headers=worker))["columns"]
    assert tid in [t["id"] for t in board["TODO"]]

    r = client.patch(
        f"{TASKS}/{tid}/move", headers=worker, json={"status": "IN_PROGRESS", "position": 5}
    )
    assert data(r)["status"] == "IN_PROGRESS" and data(r)["position"] == 5
    # В DONE перетаскиванием нельзя — только через оценку.
    r = client.patch(f"{TASKS}/{tid}/move", headers=worker, json={"status": "DONE", "position": 0})
    assert r.status_code == 400
    r = client.patch(
        f"{TASKS}/{tid}/move", headers=worker, json={"status": "REVIEW", "position": 0}
    )
    assert data(r)["status"] == "REVIEW"

    r = client.post(f"{TASKS}/{tid}/comments", headers=director, json={"text": "Koʻrib chiqaman"})
    assert r.status_code == 201
    comments = data(client.get(f"{TASKS}/{tid}/comments", headers=worker))
    assert comments[0]["text"] == "Koʻrib chiqaman"
    assert any(n["type"] == "TASK_COMMENTED" for n in notifications(client, worker))


def test_attachments(client, people):
    worker, _ = people["worker"]
    task = create(client, worker, title="TEST fayl")
    tid = task["id"]
    r = client.post(
        f"{TASKS}/{tid}/attachments",
        headers=worker,
        files={"file": ("rasm.png", io.BytesIO(png_bytes()), "image/png")},
    )
    assert r.status_code == 200, r.text
    attachment = data(r)["attachments"][0]
    r = client.get(f"{TASKS}/{tid}/attachments/{attachment['id']}", headers=worker)
    assert r.status_code == 200 and r.content == png_bytes()

    r = client.post(
        f"{TASKS}/{tid}/attachments",
        headers=worker,
        files={"file": ("virus.exe", io.BytesIO(b"MZ\x90\x00"), "application/octet-stream")},
    )
    assert r.status_code == 400

    r = client.delete(f"{TASKS}/{tid}/attachments/{attachment['id']}", headers=worker)
    assert data(r)["attachments"] == []


def test_projects(client, people):
    director, _ = people["director"]
    worker, _ = people["worker"]
    r = client.post(f"{TASKS}/projects", headers=worker, json={"name": "TEST loyiha"})
    assert r.status_code == 403
    r = client.post(
        f"{TASKS}/projects", headers=director, json={"name": "TEST loyiha", "color": "green"}
    )
    project = data(r)
    try:
        task = create(client, worker, title="TEST loyihada", project_id=project["id"])
        assert task["project"]["name"] == "TEST loyiha"
        projects = data(client.get(f"{TASKS}/projects", headers=worker))
        assert next(p for p in projects if p["id"] == project["id"])["open_tasks"] == 1
        r = client.patch(
            f"{TASKS}/projects/{project['id']}", headers=director, json={"archived": True}
        )
        assert data(r)["archived"] is True
        assert project["id"] not in [
            p["id"] for p in data(client.get(f"{TASKS}/projects", headers=worker))
        ]
    finally:
        db_run(
            lambda s: s.execute(
                text("DELETE FROM task_projects WHERE id = :id"), {"id": project["id"]}
            )
        )


def last_workday() -> str:
    day = today()
    while not is_workday(day):
        day -= timedelta(days=1)
    return day.isoformat()


def test_daily_report(client, people):
    director, director_id = people["director"]
    worker, worker_id = people["worker"]
    other, other_id = people["other"]
    hr_card(people, worker_id)
    day = last_workday()

    task = create(client, director, title="TEST hisobotdagi", assignee_id=worker_id)
    mine = data(client.get(f"{REPORTS}/me/{day}", headers=worker))
    assert mine["required"] is True and mine["editable"] is True and mine["report"] is None
    assert task["id"] in [t["id"] for t in mine["open_tasks"]]

    missing = [
        m["user"]["id"]
        for m in data(
            client.get(f"{REPORTS}/missing", headers=director, params={"report_date": day})
        )
    ]
    assert worker_id in missing and other_id not in missing  # без карточки — не обязан
    assert (
        client.get(f"{REPORTS}/missing", headers=worker, params={"report_date": day}).status_code
        == 403
    )

    body = {
        "done_text": "Jadval toʻldirildi",
        "plan_text": "Tekshiruvga topshirish",
        "hours": "7.5",
        "items": [{"task_id": task["id"], "progress": 60, "note": "yarmi"}],
    }
    r = client.put(f"{REPORTS}/me/{day}", headers=worker, json=body)
    assert r.status_code == 200, r.text
    report = data(r)["report"]
    assert report["items"][0]["progress"] == 60
    detail = data(client.get(f"{TASKS}/{task['id']}", headers=worker))
    assert detail["progress"] == 60 and detail["status"] == "IN_PROGRESS"

    # Повторное сохранение — тот же отчёт; submit сдаёт задачу.
    body["items"][0].update(progress=100, submit=True)
    report2 = data(client.put(f"{REPORTS}/me/{day}", headers=worker, json=body))["report"]
    assert report2["id"] == report["id"] and report2["items"][0]["submitted"] is True
    assert data(client.get(f"{TASKS}/{task['id']}", headers=worker))["status"] == "REVIEW"

    # Чужую задачу в отчёт нельзя; будущий день — нельзя.
    foreign = create(client, other, title="TEST begona")
    r = client.put(
        f"{REPORTS}/me/{day}",
        headers=worker,
        json={"done_text": "x", "items": [{"task_id": foreign["id"], "progress": 10}]},
    )
    assert r.status_code == 400 and r.json()["code"] == "daily_report_task"
    future = (today() + timedelta(days=7)).isoformat()
    r = client.put(f"{REPORTS}/me/{future}", headers=worker, json={"done_text": "x"})
    assert r.status_code == 400

    missing = [
        m["user"]["id"]
        for m in data(
            client.get(f"{REPORTS}/missing", headers=director, params={"report_date": day})
        )
    ]
    assert worker_id not in missing

    # Руководитель видит, комментирует и оценивает; сам себе — нельзя.
    team = data(client.get(REPORTS, headers=director, params={"report_date": day}))["items"]
    assert report["id"] in [r["id"] for r in team]
    assert client.get(REPORTS, headers=worker).status_code == 403
    r = client.post(
        f"{REPORTS}/{report['id']}/review",
        headers=director,
        json={"comment": "Yaxshi", "rating": 90},
    )
    assert data(r)["rating"] == 90 and data(r)["rated_by"]["id"] == director_id
    assert any(n["type"] == "REPORT_REVIEWED" for n in notifications(client, worker))
    assert (
        client.post(
            f"{REPORTS}/{report['id']}/review", headers=worker, json={"rating": 100}
        ).status_code
        == 403
    )

    days = data(client.get(f"{REPORTS}/me", headers=worker))
    # The calendar starts on the day the account was created (a weekend run may write an earlier day)
    assert days[-1]["report_date"] >= today().isoformat() or days[-1]["report_date"] <= day
    written = [d for d in days if d["report_date"] == day]
    assert not written or written[0]["report_id"] == report["id"]


def review(client, headers, tid, **body):
    return client.post(f"{TASKS}/{tid}/review", headers=headers, json=body)


def test_review_outcomes(client, people, superadmin, reset_settings):
    director, director_id = people["director"]
    worker, worker_id = people["worker"]
    task = create(client, director, title="TEST natija", assignee_id=worker_id)
    tid = task["id"]
    client.post(f"{TASKS}/{tid}/submit", headers=worker, json={})

    # Причина обязательна для «Rahbar qaytardi» и «Bajarilmadi»; оценка — для «Yaxshi bajarildi».
    for outcome in ("RETURNED", "NOT_DONE"):
        r = review(client, director, tid, outcome=outcome)
        assert r.status_code == 400 and r.json()["code"] == "task_review_reason_required"
        r = review(client, director, tid, outcome=outcome, comment="   ")
        assert r.status_code == 400 and r.json()["code"] == "task_review_reason_required"
    r = review(client, director, tid, outcome="GOOD")
    assert r.status_code == 400 and r.json()["code"] == "task_review_score_required"
    r = review(client, worker, tid, outcome="GOOD", score=100)
    assert r.status_code == 400 and r.json()["code"] == "task_self_review"

    # «Bajarilmadi» — задача возвращается исполнителю, счётчик провалов растёт.
    r = review(client, director, tid, outcome="NOT_DONE", comment="Hisobot topshirilmagan")
    t = data(r)
    assert t["status"] == "IN_PROGRESS" and t["fail_count"] == 1 and t["rework_count"] == 0
    assert t["review_outcome"] == "NOT_DONE" and t["review_comment"] == "Hisobot topshirilmagan"
    assert t["reviewed_by"]["id"] == director_id and t["next_penalty"] == 20
    assert any(
        n["type"] == "TASK_NOT_DONE" and n["params"]["comment"] == "Hisobot topshirilmagan"
        for n in notifications(client, worker)
    )

    # «Rahbar qaytardi».
    client.post(f"{TASKS}/{tid}/submit", headers=worker, json={})
    t = data(review(client, director, tid, outcome="RETURNED", comment="Jadval yoʻq"))
    assert (
        t["status"] == "RETURNED"
        and t["return_source"] == "CHECKER"
        and t["rework_count"] == 1
        and t["fail_count"] == 1
    )
    assert t["review_outcome"] == "RETURNED" and t["next_penalty"] == 30
    items = data(client.get(TASKS, headers=worker, params={"scope": "assigned"}))["items"]
    listed = next(i for i in items if i["id"] == tid)
    assert listed["fail_count"] == 1 and listed["review_outcome"] == "RETURNED"

    # «Yaxshi bajarildi» 90% − (10 + 20) = 60%.
    client.post(f"{TASKS}/{tid}/submit", headers=worker, json={})
    t = data(review(client, director, tid, outcome="GOOD", score=90, comment="Endi yaxshi"))
    assert t["status"] == "DONE" and t["score"] == 60 and t["score_penalty"] == 30
    assert t["review_outcome"] == "GOOD"
    events = data(client.get(f"{TASKS}/{tid}/events", headers=worker))
    types = [e["type"] for e in events]
    assert "NOT_DONE" in types and "RETURNED" in types
    accepted = next(e for e in events if e["type"] == "ACCEPTED")
    assert accepted["data"]["given"] == 90 and accepted["data"]["penalty"] == 30

    # KPI: возвраты и «не выполнено» за период.
    params = {"date_from": today().replace(day=1).isoformat(), "date_to": today().isoformat()}
    own = data(
        client.get(f"{TASKS}/dashboard", headers=worker, params={**params, "user_id": worker_id})
    )
    me = own["people"][0]
    assert me["returned"] == 1 and me["not_done"] == 1 and me["avg_score"] == 60.0
    assert own["totals"]["returned"] == 1 and own["totals"]["not_done"] == 1

    # Снижение не уходит ниже нуля; при нулевых настройках — без снижения.
    second = create(client, director, title="TEST natija 2", assignee_id=worker_id)
    client.post(f"{TASKS}/{second['id']}/submit", headers=worker, json={})
    review(client, director, second["id"], outcome="NOT_DONE", comment="Yoʻq")
    client.post(f"{TASKS}/{second['id']}/submit", headers=worker, json={})
    t = data(review(client, director, second["id"], outcome="GOOD", score=15))
    assert t["score"] == 0 and t["score_penalty"] == 15

    put_settings(client, superadmin, tasks={"return_penalty": 0, "not_done_penalty": 0})
    third = create(client, director, title="TEST natija 3", assignee_id=worker_id)
    client.post(f"{TASKS}/{third['id']}/submit", headers=worker, json={})
    client.post(f"{TASKS}/{third['id']}/return", headers=director, json={"comment": "Qayta"})
    client.post(f"{TASKS}/{third['id']}/submit", headers=worker, json={})
    r = client.post(f"{TASKS}/{third['id']}/accept", headers=director, json={"score": 90})
    assert data(r)["score"] == 90 and data(r)["score_penalty"] == 0


def test_dashboard_kpi(client, people):
    director, _ = people["director"]
    worker, worker_id = people["worker"]
    other, other_id = people["other"]

    for score in (80, 100):
        task = create(client, director, title="TEST kpi", assignee_id=worker_id)
        client.post(f"{TASKS}/{task['id']}/submit", headers=worker, json={})
        client.post(f"{TASKS}/{task['id']}/accept", headers=director, json={"score": score})
    create(client, director, title="TEST ochiq", assignee_id=worker_id)

    params = {"date_from": today().replace(day=1).isoformat(), "date_to": today().isoformat()}
    assert client.get(f"{TASKS}/dashboard", headers=other, params=params).status_code == 403
    own = data(
        client.get(f"{TASKS}/dashboard", headers=worker, params={**params, "user_id": worker_id})
    )
    assert len(own["people"]) == 1
    me = own["people"][0]
    assert me["done"] == 2 and me["avg_score"] == 90.0 and me["on_time_rate"] == 100.0
    assert me["open"] == 1 and me["workdays"] == 0 and me["report_rate"] is None
    # KPI = (0.6·90 + 0.2·100) / 0.8 — отчёт не обязателен, его часть не учитывается.
    assert me["kpi"] == 92.5

    full = data(client.get(f"{TASKS}/dashboard", headers=director, params=params))
    assert full["weights"] == {"quality": 0.6, "on_time": 0.2, "reports": 0.2}
    assert full["status_counts"]["DONE"] >= 2
    assert any(p["user"]["id"] == worker_id for p in full["people"])
    assert full["trend"] and "week_start" in full["trend"][0]


def test_new_account_not_missing_earlier_days(client, people):
    director, _ = people["director"]
    worker, worker_id = people["worker"]
    hr_card(people, worker_id)
    start = (today() - timedelta(days=20)).isoformat()
    params = {"date_from": start, "date_to": today().isoformat(), "user_id": worker_id}
    me = data(client.get(f"{TASKS}/dashboard", headers=director, params=params))["people"][0]
    # Created today: at most today counts as a workday to report on
    assert me["workdays"] == (1 if is_workday(today()) else 0)
    days = data(client.get(f"{REPORTS}/me", headers=worker))
    assert len(days) == 1 and days[0]["report_date"] == today().isoformat()


def test_notifications_read(client, people):
    director, _ = people["director"]
    worker, worker_id = people["worker"]
    create(client, director, title="TEST bildirishnoma", assignee_id=worker_id)
    count = data(client.get(f"{NOTIFICATIONS}/unread-count", headers=worker))["count"]
    assert count >= 1
    first = notifications(client, worker)[0]
    assert client.post(f"{NOTIFICATIONS}/{first['id']}/read", headers=worker).status_code == 200
    assert client.post(f"{NOTIFICATIONS}/{first['id']}/read", headers=director).status_code == 404
    client.post(f"{NOTIFICATIONS}/read-all", headers=worker)
    assert data(client.get(f"{NOTIFICATIONS}/unread-count", headers=worker))["count"] == 0


def test_scheduler_reminders_once(client, people):
    director, _ = people["director"]
    worker, worker_id = people["worker"]
    hr_card(people, worker_id)
    # Ближайший рабочий день в прошлом, 17:30 по Ташкенту.
    day = today() - timedelta(days=7)
    while not is_workday(day):
        day -= timedelta(days=1)
    now = datetime(day.year, day.month, day.day, 17, 30, tzinfo=TASHKENT_TZ)
    task = create(
        client,
        director,
        title="TEST eslatma",
        assignee_id=worker_id,
        due_date=(day + timedelta(days=1)).isoformat(),
    )

    asyncio.run(remind(now, async_session_maker_null_pool))
    asyncio.run(remind(now, async_session_maker_null_pool))
    rows = data(client.get(NOTIFICATIONS, headers=worker, params={"per_page": 100}))["items"]
    due = [n for n in rows if n["type"] == "TASK_DUE_SOON" and n["params"]["task_id"] == task["id"]]
    report = [
        n for n in rows if n["type"] == "REPORT_MISSING" and n["params"]["date"] == day.isoformat()
    ]
    assert len(due) == 1 and len(report) == 1

    async def cleanup(session):
        await session.execute(
            text("DELETE FROM notifications WHERE dedup_key LIKE :k"),
            {"k": f"report:{worker_id}:%"},
        )

    db_run(cleanup)


# ---------- настройки ----------

SETTINGS = f"{TASKS}/settings"


@pytest.fixture
def reset_settings(client, superadmin):
    yield
    assert client.delete(SETTINGS, headers=superadmin).status_code == 200


def put_settings(client, superadmin, **sections):
    current = data(client.get(SETTINGS, headers=superadmin))
    for read_only in ("exempt_users", "head_users", "updated_at", "updated_by"):
        current.pop(read_only)
    for name, values in sections.items():
        if isinstance(values, dict):
            current[name] = {**current[name], **values}
        else:
            current[name] = values
    r = client.put(SETTINGS, headers=superadmin, json=current)
    assert r.status_code == 200, r.text
    return data(r)


def test_settings_defaults_access_and_validation(client, superadmin, people, reset_settings):
    worker, _ = people["worker"]
    director, _ = people["director"]
    defaults = data(client.get(SETTINGS, headers=worker))
    assert defaults["kpi"]["quality"] == 60 and defaults["calendar"]["workdays"] == [0, 1, 2, 3, 4]
    assert defaults["reminders"]["report_hour"] == 17 and defaults["reports"]["editable_days"] == 3
    # tasks.* не даёт права менять настройки
    for read_only in ("exempt_users", "head_users", "updated_at", "updated_by"):
        defaults.pop(read_only)
    assert client.put(SETTINGS, headers=director, json=defaults).status_code == 403
    bad = {**defaults, "kpi": {**defaults["kpi"], "quality": 70}}
    assert client.put(SETTINGS, headers=superadmin, json=bad).status_code == 422
    saved = put_settings(client, superadmin, kpi={"quality": 50, "on_time": 30, "reports": 20})
    assert (
        data(client.get(SETTINGS, headers=worker))["kpi"]["quality"]
        == saved["kpi"]["quality"]
        == 50
    )


def test_settings_task_rules(client, superadmin, people, reset_settings):
    director, _ = people["director"]
    worker, worker_id = people["worker"]
    put_settings(
        client,
        superadmin,
        tasks={
            "default_priority": "HIGH",
            "require_due_date": True,
            "require_result_note": True,
            "require_accept_comment": True,
            "max_open_per_assignee": 1,
        },
    )
    due = (today() + timedelta(days=5)).isoformat()
    r = client.post(
        TASKS, headers=director, json={"title": "TEST no due", "assignee_id": worker_id}
    )
    assert r.status_code == 400 and r.json()["code"] == "task_due_date_required"
    task = create(client, director, assignee_id=worker_id, due_date=due)
    assert task["priority"] == "HIGH"
    r = client.post(
        TASKS, headers=director, json={"title": "TEST 2", "assignee_id": worker_id, "due_date": due}
    )
    assert r.status_code == 400 and r.json()["code"] == "task_open_limit"

    r = client.post(f"{TASKS}/{task['id']}/submit", headers=worker, json={})
    assert r.status_code == 400 and r.json()["code"] == "task_result_note_required"
    r = client.post(f"{TASKS}/{task['id']}/submit", headers=worker, json={"result_note": "Tayyor"})
    assert r.status_code == 200, r.text
    r = client.post(f"{TASKS}/{task['id']}/accept", headers=director, json={"score": 90})
    assert r.status_code == 400 and r.json()["code"] == "task_accept_comment_required"
    r = client.post(
        f"{TASKS}/{task['id']}/accept", headers=director, json={"score": 90, "comment": "Yaxshi"}
    )
    assert r.status_code == 200, r.text


def test_settings_calendar_and_reports(client, superadmin, people, reset_settings):
    worker, worker_id = people["worker"]
    hr_card(people, worker_id)
    day = today()
    while not is_workday(day):
        day -= timedelta(days=1)
    body = {"done_text": "TEST ish"}

    put_settings(
        client, superadmin, calendar={"holidays": [{"date": day.isoformat(), "name": "TEST"}]}
    )
    mine = data(client.get(f"{REPORTS}/me/{day.isoformat()}", headers=worker))
    assert mine["workday"] is False and mine["editable"] is False

    put_settings(
        client,
        superadmin,
        calendar={"holidays": []},
        reports={"require_plan": True, "require_hours": True},
    )
    r = client.put(f"{REPORTS}/me/{day.isoformat()}", headers=worker, json=body)
    assert r.status_code == 400 and r.json()["code"] == "daily_report_plan_required"
    r = client.put(
        f"{REPORTS}/me/{day.isoformat()}",
        headers=worker,
        json={**body, "plan_text": "Ertaga"},
    )
    assert r.status_code == 400 and r.json()["code"] == "daily_report_hours_required"

    saved = put_settings(client, superadmin, reports={"exempt_user_ids": [worker_id]})
    assert [u["id"] for u in saved["exempt_users"]] == [worker_id]
    mine = data(client.get(f"{REPORTS}/me/{day.isoformat()}", headers=worker))
    assert mine["required"] is False


def test_settings_disable_notifications_and_reminders(client, superadmin, people, reset_settings):
    director, _ = people["director"]
    worker, worker_id = people["worker"]
    put_settings(client, superadmin, disabled_notifications=["TASK_ASSIGNED"])
    task = create(client, director, title="TEST jim", assignee_id=worker_id)
    assert not [
        n
        for n in notifications(client, worker)
        if n["type"] == "TASK_ASSIGNED" and n["params"]["task_id"] == task["id"]
    ]

    day = today() - timedelta(days=14)
    while not is_workday(day):
        day -= timedelta(days=1)
    now = datetime(day.year, day.month, day.day, 18, 0, tzinfo=TASHKENT_TZ)
    put_settings(client, superadmin, reminders={"enabled": False})
    assert asyncio.run(remind(now, async_session_maker_null_pool)) == 0


def test_department_tasks(client, people):
    """Задача отделу: её получает глава, он передаёт сотруднику отдела и продолжает видеть."""
    director, director_id = people["director"]
    worker, worker_id = people["worker"]
    other, other_id = people["other"]

    async def setup(session):
        dept = (
            await session.execute(
                text(
                    "INSERT INTO hr_departments (name, sort_order) VALUES ('TEST Moliya', 0) RETURNING id"
                )
            )
        ).scalar_one()
        empty = (
            await session.execute(
                text(
                    "INSERT INTO hr_departments (name, sort_order) VALUES ('TEST Boʻsh', 0) RETURNING id"
                )
            )
        ).scalar_one()
        cards = {}
        for user_id in (worker_id, other_id):
            cards[user_id] = (
                await session.execute(
                    text(
                        "INSERT INTO hr_employees (kind, status, user_id, full_name, department_id, "
                        "education, experience, languages, duties) VALUES ('STAFF', 'ACTIVE', :u, "
                        "'TEST Card', :d, '[]', '[]', '[]', '[]') RETURNING id"
                    ),
                    {"u": user_id, "d": dept},
                )
            ).scalar_one()
        await session.execute(
            text("UPDATE hr_departments SET head_employee_id = :h WHERE id = :d"),
            {"h": cards[worker_id], "d": dept},
        )
        return dept, empty, list(cards.values())

    dept, empty, cards = db_run(setup)
    people["cards"].extend(cards)
    try:
        departments = data(client.get(f"{TASKS}/departments", headers=other))
        moliya = next(d for d in departments if d["id"] == dept)
        assert moliya["head"]["id"] == worker_id and moliya["members"] == 2
        assert next(d for d in departments if d["id"] == empty)["head"] is None
        members = data(
            client.get(f"{TASKS}/people", headers=director, params={"department_id": dept})
        )
        assert {p["id"] for p in members} == {worker_id, other_id}

        # Без tasks.create отделу не поставить; отдел без главы — ошибка.
        r = client.post(TASKS, headers=other, json={"title": "TEST x", "department_id": dept})
        assert r.status_code == 403
        r = client.post(TASKS, headers=director, json={"title": "TEST x", "department_id": empty})
        assert r.status_code == 400 and r.json()["code"] == "task_department_head"

        # Задачу отделу получает глава.
        task = create(client, director, title="TEST Moliya hisoboti", department_id=dept)
        tid = task["id"]
        assert task["assignee"]["id"] == worker_id and task["department"]["name"] == "TEST Moliya"
        assert task["reviewer"]["id"] == director_id
        assert any(
            n["type"] == "TASK_ASSIGNED" and n["params"].get("department") == "TEST Moliya"
            for n in notifications(client, worker)
        )
        head_view = data(client.get(f"{TASKS}/{tid}", headers=worker))
        assert head_view["can"]["delegate"] is True
        scoped = data(client.get(TASKS, headers=worker, params={"scope": "department"}))["items"]
        assert [t["id"] for t in scoped] == [tid]

        # Глава передаёт сотруднику отдела; постороннему — нельзя.
        r = client.post(
            f"{TASKS}/{tid}/delegate", headers=worker, json={"assignee_id": director_id}
        )
        assert r.status_code == 400 and r.json()["code"] == "task_department_member"
        r = client.post(f"{TASKS}/{tid}/delegate", headers=worker, json={"assignee_id": other_id})
        assert r.status_code == 200, r.text
        assert data(r)["assignee"]["id"] == other_id and data(r)["can"]["delegate"] is True
        assert any(n["type"] == "TASK_ASSIGNED" for n in notifications(client, other))
        # Исполнитель-сотрудник не передаёт дальше; глава задачу по-прежнему видит.
        assert data(client.get(f"{TASKS}/{tid}", headers=other))["can"]["delegate"] is False
        r = client.post(f"{TASKS}/{tid}/delegate", headers=other, json={"assignee_id": worker_id})
        assert r.status_code == 403
        assert client.get(f"{TASKS}/{tid}", headers=worker).status_code == 200
        mine = data(client.get(TASKS, headers=worker, params={"scope": "mine"}))["items"]
        assert tid in [t["id"] for t in mine]
        events = data(client.get(f"{TASKS}/{tid}/events", headers=worker))
        assert any(e["type"] == "ASSIGNED" and e["data"].get("delegated") for e in events)

        # Фильтр по отделу находит задачу отдела; работа и проверка идут как обычно.
        listed = data(
            client.get(TASKS, headers=director, params={"scope": "all", "department_id": dept})
        )
        assert tid in [t["id"] for t in listed["items"]]
        client.post(f"{TASKS}/{tid}/submit", headers=other, json={})
        r = client.post(
            f"{TASKS}/{tid}/review", headers=director, json={"outcome": "GOOD", "score": 100}
        )
        assert data(r)["status"] == "DONE"
        r = client.post(f"{TASKS}/{tid}/delegate", headers=worker, json={"assignee_id": worker_id})
        assert r.status_code == 403
    finally:

        async def cleanup(session):
            await session.execute(
                text("UPDATE tasks SET department_id = NULL WHERE department_id = ANY(:d)"),
                {"d": [dept, empty]},
            )
            await session.execute(
                text("UPDATE hr_departments SET head_employee_id = NULL WHERE id = ANY(:d)"),
                {"d": [dept, empty]},
            )
            await session.execute(
                text("UPDATE hr_employees SET department_id = NULL WHERE department_id = ANY(:d)"),
                {"d": [dept, empty]},
            )
            await session.execute(
                text("DELETE FROM hr_departments WHERE id = ANY(:d)"), {"d": [dept, empty]}
            )

        db_run(cleanup)


def test_people_only_hr_staff_by_department(client, people):
    """Pickers list only accounts with an active HR card (no test logins), sorted by department."""
    director, director_id = people["director"]
    worker, worker_id = people["worker"]
    other, other_id = people["other"]

    async def setup(session):
        ids = []
        for name in ("TEST Zeta", "TEST Alfa"):
            ids.append(
                (
                    await session.execute(
                        text(
                            "INSERT INTO hr_departments (name, sort_order) VALUES (:n, 0) RETURNING id"
                        ),
                        {"n": name},
                    )
                ).scalar_one()
            )
        cards = []
        for user_id, dept in ((worker_id, ids[0]), (other_id, ids[1])):
            cards.append(
                (
                    await session.execute(
                        text(
                            "INSERT INTO hr_employees (kind, status, user_id, full_name, "
                            "department_id, education, experience, languages, duties) VALUES "
                            "('STAFF', 'ACTIVE', :u, 'TEST Card', :d, '[]', '[]', '[]', '[]') "
                            "RETURNING id"
                        ),
                        {"u": user_id, "d": dept},
                    )
                ).scalar_one()
            )
        return ids, cards

    depts, cards = db_run(setup)
    people["cards"].extend(cards)
    try:
        found = data(client.get(f"{TASKS}/people", headers=director, params={"search": "TEST"}))
        ids = [p["id"] for p in found]
        assert director_id not in ids  # no HR card: a test/service login
        assert ids.index(other_id) < ids.index(worker_id)  # "Alfa" before "Zeta"
        by_id = {p["id"]: p for p in found}
        assert by_id[other_id]["department"] == "TEST Alfa"
        assert by_id[other_id]["department_id"] == depts[1]
    finally:

        async def cleanup(session):
            await session.execute(
                text("UPDATE hr_employees SET department_id = NULL WHERE department_id = ANY(:d)"),
                {"d": depts},
            )
            await session.execute(
                text("DELETE FROM hr_departments WHERE id = ANY(:d)"), {"d": depts}
            )

        db_run(cleanup)


REJECT_ROLE = "TEST_TASKS_REJECT"


@pytest.fixture(scope="module")
def reject_role(client, superadmin):
    body = {
        "code": REJECT_ROLE,
        "translations": tr("TEST Отказ задач", "TEST Rad etish", "TEST Reject"),
        "permissions": [*ALL_TASKS, "tasks.reject"],
    }
    r = client.post("/api/v1/roles", headers=superadmin, json=body)
    assert r.status_code == 201, r.text
    yield data(r)["id"]

    async def run(session):
        await session.execute(
            text("DELETE FROM users WHERE role_id = (SELECT id FROM roles WHERE code = :c)"),
            {"c": REJECT_ROLE},
        )
        await session.execute(text("DELETE FROM roles WHERE code = :c"), {"c": REJECT_ROLE})

    db_run(run)


def test_reject_by_head_and_on_behalf(client, api, people, reject_role, superadmin, reset_settings):
    director, director_id = people["director"]
    worker, worker_id = people["worker"]
    # Rahbar: только tasks.reject; Mehroj (проверяющий): tasks.* и tasks.reject.
    rahbar, rahbar_me = api.staff(
        role_id=reject_role, permissions=["tasks.reject"], full_name="TEST Rahbar"
    )
    checker, checker_me = api.staff(
        role_id=reject_role, permissions=[*ALL_TASKS, "tasks.reject"], full_name="TEST Mehroj"
    )
    settings = put_settings(client, superadmin, tasks={"head_user_ids": [rahbar_me["id"]]})
    assert [u["id"] for u in settings["head_users"]] == [rahbar_me["id"]]

    task = create(client, director, title="TEST rad etish", assignee_id=worker_id)
    tid = task["id"]
    # Не на проверке — нельзя; без tasks.reject — 403.
    r = client.post(f"{TASKS}/{tid}/reject", headers=checker, json={"comment": "Yoʻq"})
    assert r.status_code == 400 and r.json()["code"] == "task_transition"
    client.post(f"{TASKS}/{tid}/submit", headers=worker, json={})
    r = client.post(f"{TASKS}/{tid}/reject", headers=director, json={"comment": "Yoʻq"})
    assert r.status_code == 403
    r = client.post(f"{TASKS}/{tid}/reject", headers=checker, json={"comment": "  "})
    assert r.status_code in (400, 422)

    # Rahbar видит задачу на проверке (без tasks.read) и отказывает сам.
    review_ids = [
        t["id"]
        for t in data(client.get(TASKS, headers=rahbar, params={"scope": "review"}))["items"]
    ]
    assert tid in review_ids
    detail = data(client.get(f"{TASKS}/{tid}", headers=rahbar))
    assert detail["can"]["reject"] is True and detail["can"]["reject_on_behalf"] is False
    t = data(client.post(f"{TASKS}/{tid}/reject", headers=rahbar, json={"comment": "Qayta yozing"}))
    assert t["status"] == "RETURNED" and t["return_source"] == "HEAD"
    assert t["returned_on_behalf"] is False and t["rework_count"] == 1
    assert t["review_comment"] == "Qayta yozing"
    assert any(
        n["type"] == "TASK_RETURNED" and n["params"]["source"] == "HEAD"
        for n in notifications(client, worker)
    )

    # Исполнитель берёт в работу из RETURNED и сдаёт снова.
    t = data(client.post(f"{TASKS}/{tid}/start", headers=worker))
    assert t["status"] == "IN_PROGRESS"
    client.post(f"{TASKS}/{tid}/submit", headers=worker, json={})

    # Mehroj — от имени руководителя.
    detail = data(client.get(f"{TASKS}/{tid}", headers=checker))
    assert detail["can"]["reject"] and detail["can"]["reject_on_behalf"]
    t = data(
        client.post(
            f"{TASKS}/{tid}/reject",
            headers=checker,
            json={"comment": "Rahbar aytdi", "on_behalf_of_head": True},
        )
    )
    assert t["status"] == "RETURNED" and t["return_source"] == "HEAD"
    assert t["returned_on_behalf"] is True

    # Из RETURNED можно сразу сдать; Mehroj — от своего имени.
    r = client.post(f"{TASKS}/{tid}/submit", headers=worker, json={"result_note": "Tuzatildi"})
    assert data(r)["status"] == "REVIEW"
    t = data(client.post(f"{TASKS}/{tid}/reject", headers=checker, json={"comment": "Imlo"}))
    assert t["return_source"] == "CHECKER" and t["returned_on_behalf"] is False
    assert t["rework_count"] == 3 and t["next_penalty"] == 30

    # Доска: колонка RETURNED.
    board = data(client.get(f"{TASKS}/board", headers=worker, params={"scope": "assigned"}))
    assert tid in [c["id"] for c in board["columns"]["RETURNED"]]

    # Список «Rad etilganlar».
    rows = data(client.get(f"{TASKS}/returns", headers=director))["items"]
    mine = [r for r in rows if r["task"]["id"] == tid]
    assert [r["kind"] for r in mine] == ["CHECKER", "HEAD", "HEAD"]
    assert [r["on_behalf"] for r in mine] == [False, True, False]
    assert mine[2]["actor"]["id"] == rahbar_me["id"] and mine[2]["rejected"] is True
    head_rows = data(client.get(f"{TASKS}/returns", headers=director, params={"kind": "HEAD"}))
    assert {r["task"]["id"] for r in head_rows["items"]} >= {tid}
    assert all(r["kind"] == "HEAD" for r in head_rows["items"])
    # Исполнитель видит свои; чужой без tasks.read — нет.
    assert any(
        r["task"]["id"] == tid
        for r in data(client.get(f"{TASKS}/returns", headers=worker))["items"]
    )
    other, _ = people["other"]
    assert all(
        r["task"]["id"] != tid for r in data(client.get(f"{TASKS}/returns", headers=other))["items"]
    )

    # KPI считает отказы как возвраты.
    own = data(client.get(f"{TASKS}/dashboard", headers=worker, params={"user_id": worker_id}))
    assert own["people"][0]["returned"] == 3
    assert own["status_counts"]["RETURNED"] >= 1
    assert director_id


def test_due_time_overdue_and_on_time(client, people):
    director, _ = people["director"]
    worker, worker_id = people["worker"]
    now = datetime.now(TASHKENT_TZ)
    if now.hour == 0 or now.hour == 23:
        pytest.skip("около полуночи время срока нельзя проверить в пределах дня")
    past = (now - timedelta(minutes=30)).strftime("%H:%M")
    future = (now + timedelta(minutes=30)).strftime("%H:%M")
    day = now.date().isoformat()

    late = create(client, director, assignee_id=worker_id, due_date=day, due_time=past)
    assert late["due_time"] == f"{past}:00" and late["overdue"] is True
    soon = create(client, director, assignee_id=worker_id, due_date=day, due_time=future)
    assert soon["overdue"] is False
    ids = [
        t["id"]
        for t in data(client.get(TASKS, headers=worker, params={"overdue": "true"}))["items"]
    ]
    assert late["id"] in ids and soon["id"] not in ids

    client.post(f"{TASKS}/{late['id']}/submit", headers=worker, json={})
    r = client.post(f"{TASKS}/{late['id']}/accept", headers=director, json={"score": 80})
    assert data(r)["on_time"] is False
    client.post(f"{TASKS}/{soon['id']}/submit", headers=worker, json={})
    r = client.post(f"{TASKS}/{soon['id']}/accept", headers=director, json={"score": 80})
    assert data(r)["on_time"] is True

    # Без даты время не сохраняется; снять дату — время тоже снимается.
    t = create(client, director, assignee_id=worker_id, due_time="10:00")
    assert t["due_time"] is None
    t = create(client, director, assignee_id=worker_id, due_date=day, due_time="18:00")
    r = client.patch(f"{TASKS}/{t['id']}", headers=director, json={"due_date": None})
    assert data(r)["due_date"] is None and data(r)["due_time"] is None


def test_daily_summary(client, people):
    director, _ = people["director"]
    worker, worker_id = people["worker"]
    other, _ = people["other"]
    hr_card(people, worker_id)
    done = create(client, director, title="TEST summary done", assignee_id=worker_id)
    client.post(f"{TASKS}/{done['id']}/submit", headers=worker, json={"result_note": "Bo'ldi"})
    client.post(f"{TASKS}/{done['id']}/accept", headers=director, json={"score": 90})
    back = create(client, director, title="TEST summary back", assignee_id=worker_id)
    client.post(f"{TASKS}/{back['id']}/submit", headers=worker, json={})
    client.post(f"{TASKS}/{back['id']}/return", headers=director, json={"comment": "Qayta"})

    assert client.get(f"{TASKS}/daily-summary", headers=other).status_code == 403
    summary = data(client.get(f"{TASKS}/daily-summary", headers=director))
    assert summary["report_date"] == today().isoformat()
    people_rows = [p for d in summary["departments"] for p in d["people"]]
    me = next(p for p in people_rows if p["user"]["id"] == worker_id)
    assert {t["id"] for t in me["assigned"]} >= {done["id"], back["id"]}
    accepted = next(t for t in me["done"] if t["id"] == done["id"])
    assert accepted["score"] == 90
    returned = next(t for t in me["returned"] if t["id"] == back["id"])
    assert returned["comment"] == "Qayta" and returned["kind"] == "CHECKER"
    assert me["open"] >= 1
    totals = summary["totals"]
    assert totals["done"] >= 1 and totals["returned"] >= 1 and totals["people"] >= 1
    if summary["workday"]:
        assert me["report_required"] is True and me["report"] is None
        assert totals["reports_missing"] >= 1
