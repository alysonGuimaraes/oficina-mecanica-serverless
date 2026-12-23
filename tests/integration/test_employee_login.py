"""Login de funcionário contra um PostgreSQL 15 real, com as migrations do repositório de banco.

Requer Docker. As migrations vêm de DB_MIGRATIONS_DIR (padrão: ../oficina-mecanica-db/migrations).
"""

import datetime as dt
import glob
import os
from pathlib import Path

import jwt
import pytest
from testcontainers.community.postgres import PostgresContainer

from src.auth_employee.credentials import hash_password
from src.auth_employee.employees import PostgresEmployeeRepository
from src.auth_employee.http import handle
from src.auth_employee.service import EMPLOYEE_AUDIENCE, EmployeeAuthenticator
from src.common.tokens import ALGORITHM

PEPPER = "pepper-de-teste"
KEY = "chave-de-funcionario-de-teste-com-32-bytes"
ISSUER = "https://auth-employee.example/auth_employee"
DEFAULT_MIGRATIONS = Path(__file__).resolve().parents[3] / "oficina-mecanica-db" / "migrations"
MIGRATIONS_DIR = Path(os.environ.get("DB_MIGRATIONS_DIR", DEFAULT_MIGRATIONS))


class FakeRequest:
    def __init__(self, body):
        self.method = "POST"
        self._body = body

    def get_json(self, silent=False):
        return self._body


@pytest.fixture(scope="module")
def database():
    if not MIGRATIONS_DIR.is_dir():
        pytest.skip(f"Migrations não encontradas em {MIGRATIONS_DIR}")

    with PostgresContainer("postgres:15", username="postgres", password="postgres", dbname="autogarage") as postgres:
        options = {
            "host": postgres.get_container_host_ip(),
            "port": int(postgres.get_exposed_port(5432)),
            "dbname": "autogarage",
            "user": "postgres",
            "password": "postgres",
        }
        import psycopg

        with psycopg.connect(**options, autocommit=True) as connection:
            for path in sorted(glob.glob(str(MIGRATIONS_DIR / "V*.sql"))):
                connection.execute(Path(path).read_text(encoding="utf-8"))
            connection.execute(
                """
                INSERT INTO employees ("Id", "CreatedAt", "UpdatedAt", "Status", "Name", "Email", "PasswordHash", "Role")
                VALUES
                  ('a0000000-0000-0000-0000-000000000001', now(), NULL, 1, 'Mecânico', 'mecanico@autogarage.local', %(mec)s, 1),
                  ('a0000000-0000-0000-0000-000000000002', now(), NULL, 1, 'Admin', 'admin@autogarage.local', %(adm)s, 3),
                  ('a0000000-0000-0000-0000-000000000003', now(), now(), 0, 'Inativo', 'inativo@autogarage.local', %(ina)s, 2)
                """,
                {
                    "mec": hash_password("Teste@123", PEPPER),
                    "adm": hash_password("Admin@123456", PEPPER),
                    "ina": hash_password("Teste@123", PEPPER),
                },
            )
        yield options


def _authenticator(options):
    repository = PostgresEmployeeRepository(options)
    return EmployeeAuthenticator(
        repository=repository,
        issuer=ISSUER,
        signing_key=lambda: KEY,
        pepper=lambda: PEPPER,
        ttl_minutes=15,
        clock=lambda: dt.datetime.now(dt.timezone.utc),
    )


def test_mechanic_logs_in_and_token_is_verifiable(database):
    body, status, _ = handle(
        FakeRequest({"email": "mecanico@autogarage.local", "password": "Teste@123"}),
        _authenticator(database),
    )

    assert status == 200
    claims = jwt.decode(body["access_token"], KEY, algorithms=[ALGORITHM], audience=EMPLOYEE_AUDIENCE, issuer=ISSUER)
    assert claims["role"] == "MECHANIC"
    assert claims["sub"] == "a0000000-0000-0000-0000-000000000001"


def test_admin_token_carries_admin_role(database):
    body, status, _ = handle(
        FakeRequest({"email": "ADMIN@autogarage.local", "password": "Admin@123456"}),
        _authenticator(database),
    )

    assert status == 200
    claims = jwt.decode(body["access_token"], KEY, algorithms=[ALGORITHM], audience=EMPLOYEE_AUDIENCE, issuer=ISSUER)
    assert claims["role"] == "ADMIN"


@pytest.mark.parametrize(
    "email, password",
    [
        ("mecanico@autogarage.local", "errada"),
        ("inativo@autogarage.local", "Teste@123"),
        ("ninguem@autogarage.local", "Teste@123"),
    ],
)
def test_refused_logins_return_401(database, email, password):
    body, status, _ = handle(FakeRequest({"email": email, "password": password}), _authenticator(database))

    assert status == 401
    assert body == {"error": "invalid_credentials"}
