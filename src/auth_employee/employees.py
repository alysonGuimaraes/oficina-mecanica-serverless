"""Consulta do funcionário pelo e-mail, com o usuário de banco da função (somente leitura em employees)."""

from dataclasses import dataclass
from typing import Protocol

import psycopg

ACTIVE_STATUS = 1

FIND_EMPLOYEE_BY_EMAIL = """
    SELECT "Id", "Email", "Role", "Status", "PasswordHash"
    FROM employees
    WHERE LOWER("Email") = LOWER(%(email)s)
"""


@dataclass(frozen=True)
class EmployeeRecord:
    id: str
    email: str
    role: int
    status: int
    password_hash: str

    @property
    def is_active(self) -> bool:
        return self.status == ACTIVE_STATUS


class EmployeeRepository(Protocol):
    def find_by_email(self, email: str) -> EmployeeRecord | None: ...


class PostgresEmployeeRepository:
    def __init__(self, connection_options: dict) -> None:
        self._connection_options = connection_options

    def find_by_email(self, email: str) -> EmployeeRecord | None:
        with psycopg.connect(**self._connection_options) as connection:
            row = connection.execute(FIND_EMPLOYEE_BY_EMAIL, {"email": email}).fetchone()

        if row is None:
            return None
        return EmployeeRecord(
            id=str(row[0]),
            email=row[1],
            role=row[2],
            status=row[3],
            password_hash=row[4],
        )
