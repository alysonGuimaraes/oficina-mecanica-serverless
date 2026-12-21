"""Testes de integração da função contra PostgreSQL 15 com o schema real das migrations.

As migrations são lidas de `DB_MIGRATIONS_DIR` (por padrão, um checkout irmão de oficina-mecanica-db).
Se elas não existirem, os testes são pulados. Requer Docker, para o Testcontainers.

Cobrem os três casos do aceite: cliente ativo recebe token, CPF inválido ou inexistente recebe 401,
cliente inativo recebe 401 com a mesma resposta.
"""

import os
import uuid
from pathlib import Path

import jwt
import pytest
import psycopg

from src.auth_customer.customers import PostgresCustomerRepository
from src.auth_customer.http import handle
from src.auth_customer.service import CustomerAuthenticator
from src.auth_customer.tokens import ALGORITHM, CUSTOMER_AUDIENCE

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MIGRATIONS = ROOT.parent / "oficina-mecanica-db" / "migrations"
MIGRATIONS_DIR = Path(os.environ.get("DB_MIGRATIONS_DIR", DEFAULT_MIGRATIONS))

ISSUER = "https://autogarage-auth.example.run.app"
KEY = "test-customer-key-with-enough-length-0123456789"
ACTIVE_CPF = "529.982.247-25"
INACTIVE_CPF = "390.533.447-05"
UNKNOWN_CPF = "111.444.777-35"

pytestmark = pytest.mark.skipif(
    not MIGRATIONS_DIR.is_dir(),
    reason=f"migrations não encontradas em {MIGRATIONS_DIR} (defina DB_MIGRATIONS_DIR)",
)


def _apply_migrations(connection):
    for script in sorted(MIGRATIONS_DIR.glob("V*.sql")):
        connection.execute(script.read_text(encoding="utf-8"))


def _insert_customer(connection, document, status):
    connection.execute(
        """
        INSERT INTO customers ("Id", "CreatedAt", "UpdatedAt", "Status", "Name", "Document",
                               "DocumentType", "Email", "Ddd", "PhoneNumber")
        VALUES (%(id)s, now(), NULL, %(status)s, 'Cliente Teste', %(document)s,
                1, %(email)s, '41', '999990001')
        """,
        {
            "id": str(uuid.uuid4()),
            "status": status,
            "document": document,
            "email": f"{document}@autogarage.local",
        },
    )


@pytest.fixture(scope="module")
def database_options():
    from testcontainers.community.postgres import PostgresContainer

    with PostgresContainer("postgres:15", username="postgres", password="postgres", dbname="autogarage") as container:
        options = {
            "host": container.get_container_host_ip(),
            "port": int(container.get_exposed_port(5432)),
            "dbname": "autogarage",
            "user": "postgres",
            "password": "postgres",
        }
        with psycopg.connect(**options, autocommit=True) as connection:
            _apply_migrations(connection)
            _insert_customer(connection, "52998224725", status=1)  # ativo
            _insert_customer(connection, "39053344705", status=0)  # inativo
        yield options


@pytest.fixture(scope="module")
def authenticator(database_options):
    return CustomerAuthenticator(
        repository=PostgresCustomerRepository(database_options),
        issuer=ISSUER,
        signing_key=lambda: KEY,
        ttl_minutes=60,
    )


def test_active_customer_with_valid_cpf_gets_a_token_that_the_api_can_validate(authenticator):
    body, status, _ = handle(FakeRequest({"cpf": ACTIVE_CPF}), authenticator)

    assert status == 200
    claims = jwt.decode(
        body["access_token"],
        KEY,
        algorithms=[ALGORITHM],
        audience=CUSTOMER_AUDIENCE,
        issuer=ISSUER,
    )
    assert claims["role"] == "CUSTOMER"


def test_inactive_customer_gets_401(authenticator):
    body, status, _ = handle(FakeRequest({"cpf": INACTIVE_CPF}), authenticator)

    assert status == 401
    assert body == {"error": "invalid_credentials"}


def test_unknown_customer_and_invalid_cpf_get_the_same_401(authenticator):
    unknown = handle(FakeRequest({"cpf": UNKNOWN_CPF}), authenticator)
    invalid = handle(FakeRequest({"cpf": "529.982.247-26"}), authenticator)

    assert unknown[1] == invalid[1] == 401
    assert unknown[0] == invalid[0]


class FakeRequest:
    method = "POST"

    def __init__(self, body):
        self._body = body

    def get_json(self, silent=False):
        return self._body
