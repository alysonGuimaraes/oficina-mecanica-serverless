"""Adaptador HTTP da função de autenticação de cliente.

Contrato:
- POST com corpo JSON {"cpf": "..."}.
- 200 com {"access_token", "token_type", "expires_in"} quando o cliente existe e está ativo.
- 401 com {"error": "invalid_credentials"} para CPF inválido, inexistente ou inativo. A resposta é a mesma nos três casos.
- 400 para corpo que não é um objeto JSON com o campo "cpf" em texto.
- 405 para métodos que não sejam POST.

Nenhum CPF é gravado em log nem devolvido na resposta.
"""

from typing import Any, Protocol

from .service import CustomerAuthenticator

JSON_HEADERS = {"Content-Type": "application/json", "Cache-Control": "no-store"}


class RequestLike(Protocol):
    method: str

    def get_json(self, silent: bool = False) -> Any: ...


def _response(body: dict[str, Any], status: int) -> tuple[dict[str, Any], int, dict[str, str]]:
    return body, status, JSON_HEADERS


def handle(request: RequestLike, authenticator: CustomerAuthenticator):
    if request.method != "POST":
        return _response({"error": "method_not_allowed"}, 405)

    body = request.get_json(silent=True)
    if not isinstance(body, dict) or not isinstance(body.get("cpf"), str):
        return _response({"error": "invalid_request"}, 400)

    token = authenticator.authenticate(body["cpf"])
    if token is None:
        return _response({"error": "invalid_credentials"}, 401)

    return _response(
        {
            "access_token": token.access_token,
            "token_type": "Bearer",
            "expires_in": token.expires_in,
        },
        200,
    )
