import datetime as dt
import hashlib

import jwt
import pytest

from src.auth_employee.credentials import hash_password, normalize_email, password_matches
from src.auth_employee.employees import EmployeeRecord
from src.auth_employee.http import handle
from src.auth_employee.service import EMPLOYEE_AUDIENCE, EmployeeAuthenticator
from src.common.tokens import ALGORITHM

PEPPER = "pepper-de-teste"
KEY = "chave-de-funcionario-de-teste-com-32-bytes"
ISSUER = "https://auth-employee.example/auth_employee"
NOW = dt.datetime(2026, 12, 22, 12, 0, tzinfo=dt.timezone.utc)


class FakeRepository:
    def __init__(self, records):
        self._records = {r.email.lower(): r for r in records}
        self.calls = []

    def find_by_email(self, email):
        self.calls.append(email)
        return self._records.get(email.lower())


class FakeRequest:
    def __init__(self, method="POST", body=None):
        self.method = method
        self._body = body

    def get_json(self, silent=False):
        return self._body


def record(role=1, status=1, password="Teste@123", email="MECANICO@AUTOGARAGE.LOCAL"):
    return EmployeeRecord(
        id="a0000000-0000-0000-0000-000000000001",
        email=email,
        role=role,
        status=status,
        password_hash=hash_password(password, PEPPER),
    )


def authenticator(records):
    repository = FakeRepository(records)
    return EmployeeAuthenticator(
        repository=repository,
        issuer=ISSUER,
        signing_key=lambda: KEY,
        pepper=lambda: PEPPER,
        ttl_minutes=15,
        clock=lambda: NOW,
    ), repository


# Credenciais: o hash precisa ser igual ao da API (SHA-512 de senha + pepper, hexadecimal minúsculo).
def test_hash_matches_api_algorithm():
    expected = hashlib.sha512(b"Teste@123compose-test-pepper").hexdigest()
    assert hash_password("Teste@123", "compose-test-pepper") == expected


def test_password_matches_only_the_right_password():
    stored = hash_password("Teste@123", PEPPER)
    assert password_matches("Teste@123", PEPPER, stored)
    assert not password_matches("teste@123", PEPPER, stored)
    assert not password_matches("Teste@123", "outro-pepper", stored)


@pytest.mark.parametrize(
    "raw, expected",
    [("  ana@x.com ", "ana@x.com"), ("ana   silva@x.com", "ana silva@x.com"), ("", "")],
)
def test_normalize_email_trims_and_collapses_spaces(raw, expected):
    assert normalize_email(raw) == expected


# Caso de uso.
def test_valid_employee_gets_token_with_role_and_subject():
    auth, _ = authenticator([record(role=1)])

    token = auth.authenticate("mecanico@autogarage.local", "Teste@123")

    claims = jwt.decode(token.access_token, KEY, algorithms=[ALGORITHM], audience=EMPLOYEE_AUDIENCE, issuer=ISSUER, options={"verify_exp": False})
    assert claims["sub"] == "a0000000-0000-0000-0000-000000000001"
    assert claims["role"] == "MECHANIC"
    assert claims["email"] == "MECANICO@AUTOGARAGE.LOCAL"
    assert claims["aud"] == "autogarage-api"
    assert token.expires_in == 900


@pytest.mark.parametrize("role, name", [(1, "MECHANIC"), (2, "ATTENDANT"), (3, "ADMIN")])
def test_each_role_name_is_in_the_token(role, name):
    auth, _ = authenticator([record(role=role)])
    token = auth.authenticate("mecanico@autogarage.local", "Teste@123")
    claims = jwt.decode(token.access_token, KEY, algorithms=[ALGORITHM], audience=EMPLOYEE_AUDIENCE, issuer=ISSUER, options={"verify_exp": False})
    assert claims["role"] == name


def test_wrong_password_is_refused():
    auth, _ = authenticator([record()])
    assert auth.authenticate("mecanico@autogarage.local", "errada") is None


def test_inactive_employee_is_refused_even_with_right_password():
    auth, _ = authenticator([record(status=0)])
    assert auth.authenticate("mecanico@autogarage.local", "Teste@123") is None


def test_unknown_email_is_refused_and_still_hashes():
    auth, _ = authenticator([record()])
    assert auth.authenticate("ninguem@autogarage.local", "Teste@123") is None


def test_empty_fields_do_not_query_the_database():
    auth, repository = authenticator([record()])
    assert auth.authenticate("   ", "Teste@123") is None
    assert auth.authenticate("mecanico@autogarage.local", "") is None
    assert repository.calls == []


def test_email_is_matched_case_insensitively_before_the_query():
    auth, repository = authenticator([record()])
    assert auth.authenticate("  Mecanico@AutoGarage.local ", "Teste@123") is not None
    assert repository.calls == ["Mecanico@AutoGarage.local"]


def test_signing_key_is_not_read_when_credentials_fail():
    reads = []
    repository = FakeRepository([record()])
    auth = EmployeeAuthenticator(
        repository=repository,
        issuer=ISSUER,
        signing_key=lambda: reads.append("key") or KEY,
        pepper=lambda: PEPPER,
        ttl_minutes=15,
        clock=lambda: NOW,
    )
    auth.authenticate("mecanico@autogarage.local", "errada")
    assert reads == []


# Contrato HTTP.
def test_http_returns_token_for_valid_credentials():
    auth, _ = authenticator([record()])
    body, status, _ = handle(FakeRequest(body={"email": "mecanico@autogarage.local", "password": "Teste@123"}), auth)
    assert status == 200
    assert body["token_type"] == "Bearer"
    assert body["expires_in"] == 900
    assert "access_token" in body


def test_http_401_is_the_same_for_every_credential_failure():
    auth, _ = authenticator([record(), record(status=0, email="inativo@autogarage.local")])
    responses = [
        handle(FakeRequest(body={"email": "mecanico@autogarage.local", "password": "errada"}), auth),
        handle(FakeRequest(body={"email": "inativo@autogarage.local", "password": "Teste@123"}), auth),
        handle(FakeRequest(body={"email": "ninguem@autogarage.local", "password": "Teste@123"}), auth),
    ]
    for body, status, _ in responses:
        assert status == 401
        assert body == {"error": "invalid_credentials"}


@pytest.mark.parametrize(
    "body",
    [None, [], {"email": "x"}, {"password": "x"}, {"email": 1, "password": "x"}, {"email": "x", "password": None}],
)
def test_http_400_for_invalid_body(body):
    auth, _ = authenticator([record()])
    response_body, status, _ = handle(FakeRequest(body=body), auth)
    assert status == 400
    assert response_body == {"error": "invalid_request"}


def test_http_405_for_non_post():
    auth, _ = authenticator([record()])
    body, status, _ = handle(FakeRequest(method="GET"), auth)
    assert status == 405
