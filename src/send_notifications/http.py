"""Adaptador HTTP da função de notificações. Quem chama é o Cloud Scheduler, com identidade de serviço.

Contrato:
- POST: executa um lote da outbox e responde 200 com {"claimed", "sent", "failed"}.
- 405 para métodos que não sejam POST.

A função é privada (sem acesso público). Nenhum e-mail ou conteúdo de mensagem vai para a resposta.
"""

from typing import Any, Callable

from .service import BatchResult

JSON_HEADERS = {"Content-Type": "application/json", "Cache-Control": "no-store"}


def handle(request: Any, run_batch: Callable[[], BatchResult]):
    if request.method != "POST":
        return {"error": "method_not_allowed"}, 405, JSON_HEADERS

    result = run_batch()
    return {"claimed": result.claimed, "sent": result.sent, "failed": result.failed}, 200, JSON_HEADERS
