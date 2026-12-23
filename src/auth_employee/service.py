"""Caso de uso: autenticação de funcionário por e-mail e senha.

Regras:
- E-mail ou senha vazios não consultam o banco.
- Funcionário inexistente, inativo ou com senha errada recebe o mesmo resultado (None).
- Quando o e-mail não existe, a senha ainda é comparada com um hash de referência, para que o tempo de
  resposta não revele se o e-mail está cadastrado.
- A chave de assinatura e o pepper só são lidos quando há um funcionário a verificar.
"""

import datetime as dt
from collections.abc import Callable

from src.common.tokens import IssuedToken, issue_token

from .credentials import hash_password, normalize_email, password_matches
from .employees import EmployeeRepository

EMPLOYEE_AUDIENCE = "autogarage-api"

ROLE_NAMES = {1: "MECHANIC", 2: "ATTENDANT", 3: "ADMIN"}


class EmployeeAuthenticator:
    def __init__(
        self,
        *,
        repository: EmployeeRepository,
        issuer: str,
        signing_key: Callable[[], str],
        pepper: Callable[[], str],
        ttl_minutes: int,
        clock: Callable[[], dt.datetime] = lambda: dt.datetime.now(dt.timezone.utc),
    ) -> None:
        self._repository = repository
        self._issuer = issuer
        self._signing_key = signing_key
        self._pepper = pepper
        self._ttl_minutes = ttl_minutes
        self._clock = clock

    def authenticate(self, raw_email: str, password: str) -> IssuedToken | None:
        email = normalize_email(raw_email)
        if not email or not password:
            return None

        employee = self._repository.find_by_email(email)
        pepper = self._pepper()

        if employee is None:
            # Mesmo custo de comparação do caso válido, sem revelar que o e-mail não existe.
            password_matches(password, pepper, hash_password("", pepper))
            return None

        password_ok = password_matches(password, pepper, employee.password_hash)
        if not employee.is_active or not password_ok:
            return None

        return issue_token(
            subject=employee.id,
            issuer=self._issuer,
            audience=EMPLOYEE_AUDIENCE,
            signing_key=self._signing_key(),
            ttl_minutes=self._ttl_minutes,
            now=self._clock(),
            claims={
                "email": employee.email,
                "role": ROLE_NAMES[employee.role],
            },
        )
