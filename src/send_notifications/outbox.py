"""Acesso à tabela `outbox` com o usuário autogarage_notifier (leitura e atualização; sem inserção).

A reserva do lote usa `FOR UPDATE SKIP LOCKED`: duas execuções simultâneas não pegam a mesma linha.
Ao reservar, a linha recebe um lease em `NextAttemptAt`; ela só volta a ser elegível depois dele.
"""

import psycopg

from .service import OutboxMessage

CLAIM_SQL = """
    WITH due AS (
        SELECT "Id"
        FROM outbox
        WHERE "Sent" = false
          AND "Attempts" < %(max_attempts)s
          AND "NextAttemptAt" <= now()
        ORDER BY "NextAttemptAt"
        LIMIT %(limit)s
        FOR UPDATE SKIP LOCKED
    )
    UPDATE outbox AS o
    SET "NextAttemptAt" = now() + make_interval(secs => %(lease_seconds)s)
    FROM due
    WHERE o."Id" = due."Id"
    RETURNING o."Id", o."Channel", o."Recipient", o."Subject", o."Body", o."Attempts"
"""

MARK_SENT_SQL = """
    UPDATE outbox
    SET "Sent" = true, "SentAt" = now(), "LastError" = NULL
    WHERE "Id" = %(id)s
"""

MARK_FAILED_SQL = """
    UPDATE outbox
    SET "Attempts" = %(attempts)s,
        "LastError" = %(error)s,
        "NextAttemptAt" = now() + make_interval(secs => %(delay_seconds)s)
    WHERE "Id" = %(id)s
"""


class PostgresOutboxStore:
    def __init__(self, connection_options: dict) -> None:
        self._connection_options = connection_options

    def claim(self, limit: int, max_attempts: int, lease_seconds: int) -> list[OutboxMessage]:
        with psycopg.connect(**self._connection_options) as connection:
            rows = connection.execute(
                CLAIM_SQL,
                {"limit": limit, "max_attempts": max_attempts, "lease_seconds": lease_seconds},
            ).fetchall()

        return [
            OutboxMessage(
                id=str(row[0]),
                channel=row[1],
                recipient=row[2],
                subject=row[3],
                body=row[4],
                attempts=row[5],
            )
            for row in rows
        ]

    def mark_sent(self, message_id: str) -> None:
        with psycopg.connect(**self._connection_options) as connection:
            connection.execute(MARK_SENT_SQL, {"id": message_id})

    def mark_failed(self, message_id: str, attempts: int, error: str, delay_seconds: int) -> None:
        with psycopg.connect(**self._connection_options) as connection:
            connection.execute(
                MARK_FAILED_SQL,
                {"id": message_id, "attempts": attempts, "error": error, "delay_seconds": delay_seconds},
            )
