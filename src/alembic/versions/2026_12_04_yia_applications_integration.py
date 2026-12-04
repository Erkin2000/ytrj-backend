"""Интеграция заявок с YIA Portal: list (keyset), надгробия удалённых, очередь push

Revision ID: 9a4c6e8b0d1f
Revises: 7c3e5a9b1d2f
Create Date: 2026-12-04

- индекс applications (updated_at, id) для keyset-выборки list;
- yia_api_keys: ключи портала (только SHA-256);
- yia_application_tombstones: последняя версия физически удалённой заявки (is_deleted=true);
- yia_application_push_queue: очередь push (строка на заявку);
- триггеры: любое изменение заявки и связанных с ней строк (ответы, файлы, история,
  скоринг, Совет, бюллетени, профиль заявителя) поднимает applications.updated_at
  и ставит заявку в очередь push в той же транзакции.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "9a4c6e8b0d1f"
down_revision: str | Sequence[str] | None = "7c3e5a9b1d2f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Таблицы со столбцом application_id: их изменения — изменения заявки.
CHILD_TABLES = [
    "application_field_values",
    "application_field_files",
    "application_documents",
    "application_photos",
    "application_founders",
    "application_status_history",
    "application_scoring_attempts",
    "application_council_assignments",
    "demand_documents",
    "resource_allocations",
    "bulletins",
]

# Колонки users, изменение которых не меняет данные заявки (не отправляются / служебные).
USER_IGNORED = "- 'hashed_password' - 'last_login_at' - 'updated_at'"

FUNCTIONS = [
    # applications.updated_at: время изменения с точностью до микросекунд. Значение,
    # заданное явно (не now() от ORM), сохраняется; иначе — clock_timestamp(), ближе к
    # commit, чем now() начала транзакции.
    """
    CREATE OR REPLACE FUNCTION yia_applications_set_updated_at() RETURNS trigger AS $$
    BEGIN
        IF NEW.updated_at IS NOT DISTINCT FROM OLD.updated_at OR NEW.updated_at = now() THEN
            NEW.updated_at := clock_timestamp();
        END IF;
        RETURN NEW;
    END
    $$ LANGUAGE plpgsql
    """,
    """
    CREATE OR REPLACE FUNCTION yia_enqueue_application(app_id integer) RETURNS void AS $$
    BEGIN
        INSERT INTO yia_application_push_queue (application_id, version, enqueued_at, next_attempt_at)
        VALUES (app_id, 1, clock_timestamp(), clock_timestamp())
        ON CONFLICT (application_id) DO UPDATE
        SET version = yia_application_push_queue.version + 1,
            enqueued_at = EXCLUDED.enqueued_at,
            next_attempt_at = EXCLUDED.next_attempt_at,
            attempts = 0, first_failure_at = NULL, failed_at = NULL;
    END
    $$ LANGUAGE plpgsql
    """,
    """
    CREATE OR REPLACE FUNCTION yia_applications_enqueue() RETURNS trigger AS $$
    BEGIN
        PERFORM yia_enqueue_application(NEW.id);
        RETURN NULL;
    END
    $$ LANGUAGE plpgsql
    """,
    """
    CREATE OR REPLACE FUNCTION yia_tombstones_enqueue() RETURNS trigger AS $$
    BEGIN
        PERFORM yia_enqueue_application(NEW.application_id);
        RETURN NULL;
    END
    $$ LANGUAGE plpgsql
    """,
    # Строка связанной таблицы изменилась → заявка изменилась (старая и новая привязка).
    """
    CREATE OR REPLACE FUNCTION yia_touch_application() RETURNS trigger AS $$
    DECLARE
        ids integer[] := '{}';
    BEGIN
        IF TG_OP <> 'INSERT' THEN
            ids := ids || (to_jsonb(OLD) ->> 'application_id')::integer;
        END IF;
        IF TG_OP <> 'DELETE' THEN
            ids := ids || (to_jsonb(NEW) ->> 'application_id')::integer;
        END IF;
        UPDATE applications SET updated_at = clock_timestamp() WHERE id = ANY(ids);
        RETURN NULL;
    END
    $$ LANGUAGE plpgsql
    """,
    """
    CREATE OR REPLACE FUNCTION yia_touch_application_by_bulletin() RETURNS trigger AS $$
    DECLARE
        ids integer[] := '{}';
    BEGIN
        IF TG_OP <> 'INSERT' THEN
            ids := ids || OLD.bulletin_id;
        END IF;
        IF TG_OP <> 'DELETE' THEN
            ids := ids || NEW.bulletin_id;
        END IF;
        UPDATE applications SET updated_at = clock_timestamp()
        WHERE id IN (SELECT application_id FROM bulletins WHERE id = ANY(ids));
        RETURN NULL;
    END
    $$ LANGUAGE plpgsql
    """,
    """
    CREATE OR REPLACE FUNCTION yia_touch_applications_of_user() RETURNS trigger AS $$
    BEGIN
        UPDATE applications SET updated_at = clock_timestamp() WHERE applicant_id = NEW.id;
        RETURN NULL;
    END
    $$ LANGUAGE plpgsql
    """,
]


def upgrade() -> None:
    op.create_index("ix_applications_updated_at_id", "applications", ["updated_at", "id"])

    op.create_table(
        "yia_api_keys",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("key_prefix", sa.String(length=16), nullable=False),
        sa.Column("key_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_yia_api_keys")),
        sa.UniqueConstraint("key_hash", name=op.f("uq_yia_api_keys_key_hash")),
    )

    op.create_table(
        "yia_application_tombstones",
        sa.Column("application_id", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.PrimaryKeyConstraint("application_id", name=op.f("pk_yia_application_tombstones")),
    )
    op.create_index(
        "ix_yia_application_tombstones_updated_at_id",
        "yia_application_tombstones",
        ["updated_at", "application_id"],
    )

    op.create_table(
        "yia_application_push_queue",
        sa.Column("application_id", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("enqueued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("first_failure_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_http_status", sa.Integer(), nullable=True),
        sa.Column("last_request_id", sa.String(length=100), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("failed_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("application_id", name=op.f("pk_yia_application_push_queue")),
    )
    op.create_index(
        "ix_yia_application_push_queue_next_attempt_at",
        "yia_application_push_queue",
        ["next_attempt_at"],
    )

    for sql in FUNCTIONS:
        op.execute(sql)

    op.execute(
        "CREATE TRIGGER yia_applications_updated_at BEFORE UPDATE ON applications "
        "FOR EACH ROW EXECUTE FUNCTION yia_applications_set_updated_at()"
    )
    op.execute(
        "CREATE TRIGGER yia_applications_enqueue AFTER INSERT OR UPDATE ON applications "
        "FOR EACH ROW EXECUTE FUNCTION yia_applications_enqueue()"
    )
    op.execute(
        "CREATE TRIGGER yia_tombstones_enqueue AFTER INSERT OR UPDATE "
        "ON yia_application_tombstones "
        "FOR EACH ROW EXECUTE FUNCTION yia_tombstones_enqueue()"
    )
    for table in CHILD_TABLES:
        op.execute(
            f"CREATE TRIGGER yia_touch_application AFTER INSERT OR UPDATE OR DELETE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION yia_touch_application()"
        )
    op.execute(
        "CREATE TRIGGER yia_touch_application AFTER INSERT OR UPDATE OR DELETE "
        "ON bulletin_signatures "
        "FOR EACH ROW EXECUTE FUNCTION yia_touch_application_by_bulletin()"
    )
    op.execute(
        "CREATE TRIGGER yia_touch_applications AFTER UPDATE ON users FOR EACH ROW "
        f"WHEN ((to_jsonb(OLD) {USER_IGNORED}) IS DISTINCT FROM (to_jsonb(NEW) {USER_IGNORED})) "
        "EXECUTE FUNCTION yia_touch_applications_of_user()"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS yia_touch_applications ON users")
    op.execute("DROP TRIGGER IF EXISTS yia_touch_application ON bulletin_signatures")
    for table in CHILD_TABLES:
        op.execute(f"DROP TRIGGER IF EXISTS yia_touch_application ON {table}")
    op.execute("DROP TRIGGER IF EXISTS yia_tombstones_enqueue ON yia_application_tombstones")
    op.execute("DROP TRIGGER IF EXISTS yia_applications_enqueue ON applications")
    op.execute("DROP TRIGGER IF EXISTS yia_applications_updated_at ON applications")
    for name in (
        "yia_touch_applications_of_user()",
        "yia_touch_application_by_bulletin()",
        "yia_touch_application()",
        "yia_tombstones_enqueue()",
        "yia_applications_enqueue()",
        "yia_enqueue_application(integer)",
        "yia_applications_set_updated_at()",
    ):
        op.execute(f"DROP FUNCTION IF EXISTS {name}")

    op.drop_index(
        "ix_yia_application_push_queue_next_attempt_at", table_name="yia_application_push_queue"
    )
    op.drop_table("yia_application_push_queue")
    op.drop_index(
        "ix_yia_application_tombstones_updated_at_id", table_name="yia_application_tombstones"
    )
    op.drop_table("yia_application_tombstones")
    op.drop_table("yia_api_keys")
    op.drop_index("ix_applications_updated_at_id", table_name="applications")
