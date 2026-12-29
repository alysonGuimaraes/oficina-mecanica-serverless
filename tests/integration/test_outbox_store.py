"""Reserva, envio e falha da outbox contra um PostgreSQL 15 real, com as migrations do repositório de banco.

Requer Docker. As migrations vêm de DB_MIGRATIONS_DIR (padrão: ../oficina-mecanica-db/migrations).
"""

import glob
import os
from pathlib import Path

import psycopg
import pytest
from testcontainers.community.postgres import PostgresContainer

from src.send_notifications.outbox import PostgresOutboxStore

DEFAULT_MIGRATIONS = Path(__file__).resolve().parents[3] / "oficina-mecanica-db" / "migrations"
MIGRATIONS_DIR = Path(os.environ.get("DB_MIGRATIONS_DIR", DEFAULT_MIGRATIONS))

PENDING_ID = "c0000000-0000-4000-8000-00000000000%d"

INSERT_MESSAGE = """
    INSERT INTO outbox ("Id", "Channel", "Recipient", "Subject", "Body")
    VALUES (%(id)s, 1, 'ana@autogarage.local', 'titulo', 'corpo')
"""


@pytest.fixture(scope="module")
def database():
    if not MIGRATIONS_DIR.is_dir():
        pytest.skip(f"Migrations não encontradas em {MIGRATIONS_DIR}")

    with PostgresContainer("postgres:15", username="postgres", password="postgres", dbname="autogarage") as postgres:
        options = {
            "host": postgres.get_container_host_ip(),
            "port": int(postgres.get_exposed_port(5432)),
            "dbname": "autogarage",
            "user": "postgres",
            "password": "postgres",
        }
        with psycopg.connect(**options, autocommit=True) as connection:
            for path in sorted(glob.glob(str(MIGRATIONS_DIR / "V*.sql"))):
                connection.execute(Path(path).read_text(encoding="utf-8"))
        yield options


@pytest.fixture()
def clean_outbox(database):
    with psycopg.connect(**database, autocommit=True) as connection:
        connection.execute('DELETE FROM outbox')
    return database


def add_messages(options, count):
    ids = [PENDING_ID % i for i in range(1, count + 1)]
    with psycopg.connect(**options, autocommit=True) as connection:
        for message_id in ids:
            connection.execute(INSERT_MESSAGE, {"id": message_id})
    return ids


def row(options, message_id):
    with psycopg.connect(**options) as connection:
        return connection.execute(
            'SELECT "Sent", "SentAt", "Attempts", "LastError", "NextAttemptAt" > now() FROM outbox WHERE "Id" = %s',
            (message_id,),
        ).fetchone()


def test_claim_returns_pending_messages_and_leases_them(clean_outbox):
    add_messages(clean_outbox, 2)
    store = PostgresOutboxStore(clean_outbox)

    first = store.claim(limit=10, max_attempts=5, lease_seconds=300)
    second = store.claim(limit=10, max_attempts=5, lease_seconds=300)

    assert len(first) == 2
    assert {m.recipient for m in first} == {"ana@autogarage.local"}
    assert second == []


def test_claim_respects_batch_limit(clean_outbox):
    add_messages(clean_outbox, 3)

    claimed = PostgresOutboxStore(clean_outbox).claim(limit=2, max_attempts=5, lease_seconds=300)

    assert len(claimed) == 2


def test_claim_skips_rows_locked_by_another_session(clean_outbox):
    ids = add_messages(clean_outbox, 2)
    locked_options = dict(clean_outbox)

    with psycopg.connect(**locked_options) as holder:
        holder.execute('SELECT 1 FROM outbox WHERE "Id" = %s FOR UPDATE', (ids[0],)).fetchone()

        claimed = PostgresOutboxStore(clean_outbox).claim(limit=10, max_attempts=5, lease_seconds=300)

    assert [m.id for m in claimed] == [ids[1]]


def test_mark_sent_sets_flag_and_timestamp(clean_outbox):
    (message_id,) = add_messages(clean_outbox, 1)
    store = PostgresOutboxStore(clean_outbox)
    store.claim(limit=10, max_attempts=5, lease_seconds=300)

    store.mark_sent(message_id)

    sent, sent_at, attempts, last_error, _ = row(clean_outbox, message_id)
    assert sent is True
    assert sent_at is not None
    assert attempts == 0
    assert last_error is None


def test_mark_failed_records_attempt_error_and_future_retry(clean_outbox):
    (message_id,) = add_messages(clean_outbox, 1)
    store = PostgresOutboxStore(clean_outbox)
    store.claim(limit=10, max_attempts=5, lease_seconds=300)

    store.mark_failed(message_id, attempts=1, error="Brevo returned status 500.", delay_seconds=120)

    sent, _, attempts, last_error, next_is_future = row(clean_outbox, message_id)
    assert sent is False
    assert attempts == 1
    assert last_error == "Brevo returned status 500."
    assert next_is_future is True


def test_messages_at_attempt_limit_are_not_claimed(clean_outbox):
    (message_id,) = add_messages(clean_outbox, 1)
    store = PostgresOutboxStore(clean_outbox)

    store.mark_failed(message_id, attempts=5, error="Brevo request failed.", delay_seconds=0)

    assert store.claim(limit=10, max_attempts=5, lease_seconds=300) == []
