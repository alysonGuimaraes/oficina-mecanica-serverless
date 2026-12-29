"""Processamento de um lote da outbox: reserva as linhas pendentes, envia cada uma e registra o resultado.

Entrega pelo menos uma vez. Uma linha só vira `Sent = true` depois do envio aceito pelo provedor. Se a função
cair depois do envio e antes de gravar, a linha volta quando o lease expira e a mensagem sai de novo.

Nenhum conteúdo da mensagem (destinatário, título ou corpo) vai para log ou para `LastError`.
"""

import logging
from dataclasses import dataclass
from typing import Protocol

logger = logging.getLogger(__name__)

CHANNEL_EMAIL = 1
MAX_ERROR_LENGTH = 500
MIN_RETRY_SECONDS = 60
MAX_RETRY_SECONDS = 3600


class SendError(Exception):
    """Falha de envio com mensagem segura para guardar em `LastError`."""


@dataclass(frozen=True)
class OutboxMessage:
    id: str
    channel: int
    recipient: str
    subject: str
    body: str
    attempts: int


@dataclass(frozen=True)
class BatchResult:
    claimed: int
    sent: int
    failed: int


class OutboxStore(Protocol):
    def claim(self, limit: int, max_attempts: int, lease_seconds: int) -> list[OutboxMessage]: ...

    def mark_sent(self, message_id: str) -> None: ...

    def mark_failed(self, message_id: str, attempts: int, error: str, delay_seconds: int) -> None: ...


class MessageSender(Protocol):
    def send(self, message: OutboxMessage) -> None: ...


def retry_delay_seconds(attempts: int) -> int:
    """Espera antes da próxima tentativa, em segundos: 2, 4, 8... minutos, limitada a uma hora.

    `attempts` é o número de tentativas já feitas, contando a que acabou de falhar.
    """
    return min(MIN_RETRY_SECONDS * 2**attempts, MAX_RETRY_SECONDS)


def process_batch(
    store: OutboxStore,
    sender: MessageSender,
    batch_size: int,
    max_attempts: int,
    lease_seconds: int,
) -> BatchResult:
    messages = store.claim(batch_size, max_attempts, lease_seconds)
    sent = 0
    failed = 0

    for message in messages:
        try:
            if message.channel != CHANNEL_EMAIL:
                raise SendError("Unsupported outbox channel.")
            sender.send(message)
        except Exception as exception:  # noqa: BLE001 - toda falha vira tentativa registrada, nunca uma linha perdida
            failed += 1
            error = _safe_error(exception)
            attempts = message.attempts + 1
            store.mark_failed(message.id, attempts, error, retry_delay_seconds(attempts))
            logger.warning("Outbox message %s failed on attempt %d: %s", message.id, attempts, error)
            continue

        store.mark_sent(message.id)
        sent += 1

    return BatchResult(claimed=len(messages), sent=sent, failed=failed)


def _safe_error(exception: Exception) -> str:
    if isinstance(exception, SendError):
        text = str(exception)
    else:
        # Exceções inesperadas podem carregar dados da mensagem; guarda só o tipo.
        text = type(exception).__name__
    return text[:MAX_ERROR_LENGTH]
