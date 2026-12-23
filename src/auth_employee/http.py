"""Adaptador HTTP da função de autenticação de funcionário.

Contrato:
- POST com corpo JSON {"email": "...", "password": "..."}.
- 200 com {"access_token", "token_type", "expires_in"} quando as credenciais são válidas e o funcionário está ativo.
- 401 com {"error": "invalid_credentials"} para qualquer falha de credencial. A resposta é a mesma em todos os casos.
- 400 quando o corpo não é um objeto JSON com "email" e "password" em texto.
- 405 para métodos que não sejam POST.

Nem e-mail nem senha são gravados em log ou devolvidos na resposta.
"""

from typing import Any, Protocol

from .service import EmployeeAuthenticator

JSON_HEADERS = {"Content-Type": "application/json", "Cache-Control": "no-store"}


class RequestLike(Protocol):
    method: str

    def get_json(self, silent: bool = False) -> Any: ...


def _response(body: dict[str, Any], status: int) -> tuple[dict[str, Any], int, dict[str, str]]:
    return body, status, JSON_HEADERS


def handle(request: RequestLike, authenticator: EmployeeAuthenticator):
    if request.method != "POST":
        return _response({"error": "method_not_allowed"}, 405)

    body = request.get_json(silent=True)
    if (
        not isinstance(body, dict)
        or not isinstance(body.get("email"), str)
        or not isinstance(body.get("password"), str)
    ):
        return _response({"error": "invalid_request"}, 400)

    token = authenticator.authenticate(body["email"], body["password"])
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
