"""Caso de uso: autenticação de cliente pelo CPF.

Regras:
- CPF com formato ou dígitos verificadores inválidos não consulta o banco.
- Cliente inexistente ou inativo recebe o mesmo resultado (None), sem revelar qual dos dois casos ocorreu.
- A chave de assinatura só é lida quando o cliente é válido (lazy), para não buscar segredos à toa.
"""

import datetime as dt
from collections.abc import Callable

from . import cpf
from .customers import CustomerRepository
from .tokens import IssuedToken, issue_customer_token


class CustomerAuthenticator:
    def __init__(
        self,
        *,
        repository: CustomerRepository,
        issuer: str,
        signing_key: Callable[[], str],
        ttl_minutes: int,
        clock: Callable[[], dt.datetime] = lambda: dt.datetime.now(dt.timezone.utc),
    ) -> None:
        self._repository = repository
        self._issuer = issuer
        self._signing_key = signing_key
        self._ttl_minutes = ttl_minutes
        self._clock = clock

    def authenticate(self, raw_cpf: str) -> IssuedToken | None:
        digits = cpf.parse(raw_cpf)
        if digits is None or not cpf.is_valid(digits):
            return None

        customer_id = self._repository.find_active_id_by_cpf(digits)
        if customer_id is None:
            return None

        return issue_customer_token(
            customer_id=customer_id,
            issuer=self._issuer,
            signing_key=self._signing_key(),
            ttl_minutes=self._ttl_minutes,
            now=self._clock(),
        )
