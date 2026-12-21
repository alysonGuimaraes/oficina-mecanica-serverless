"""Consulta de cliente ativo pelo CPF, com o usuário de banco somente leitura.

A consulta lê apenas a tabela `customers`. Os valores de enum vêm do schema das migrations:
DocumentType 1 = CPF, Status 1 = ACTIVE.
"""

from typing import Any, Protocol

import psycopg

FIND_ACTIVE_CUSTOMER_ID_BY_CPF = """
    SELECT "Id"
    FROM customers
    WHERE "Document" = %(document)s
      AND "DocumentType" = 1
      AND "Status" = 1
"""


class CustomerRepository(Protocol):
    def find_active_id_by_cpf(self, cpf_digits: str) -> str | None:
        """Devolve o identificador do cliente ativo com esse CPF, ou None."""


class PostgresCustomerRepository:
    def __init__(self, connection_options: dict[str, Any]) -> None:
        self._connection_options = connection_options

    def find_active_id_by_cpf(self, cpf_digits: str) -> str | None:
        with psycopg.connect(**self._connection_options) as connection:
            row = connection.execute(
                FIND_ACTIVE_CUSTOMER_ID_BY_CPF,
                {"document": cpf_digits},
            ).fetchone()
        return str(row[0]) if row else None
