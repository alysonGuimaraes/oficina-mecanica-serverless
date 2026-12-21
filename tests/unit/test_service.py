import datetime as dt

import jwt

from src.auth_customer.service import CustomerAuthenticator
from src.auth_customer.tokens import ALGORITHM, CUSTOMER_AUDIENCE

ISSUER = "https://autogarage-auth.example.run.app"
KEY = "test-customer-key-with-enough-length-0123456789"
CUSTOMER_ID = "a1b2c3d4-0000-4000-8000-000000000001"
VALID_CPF = "529.982.247-25"
NOW = dt.datetime(2026, 12, 21, 12, 0, 0, tzinfo=dt.timezone.utc)


class FakeRepository:
    def __init__(self, customers_by_cpf=None):
        self._customers = customers_by_cpf or {}
        self.calls = []

    def find_active_id_by_cpf(self, cpf_digits):
        self.calls.append(cpf_digits)
        return self._customers.get(cpf_digits)


def _authenticator(repository, key_reads=None):
    def signing_key():
        if key_reads is not None:
            key_reads.append(True)
        return KEY

    return CustomerAuthenticator(
        repository=repository,
        issuer=ISSUER,
        signing_key=signing_key,
        ttl_minutes=60,
        clock=lambda: NOW,
    )


def test_active_customer_with_valid_cpf_receives_a_token():
    repository = FakeRepository({"52998224725": CUSTOMER_ID})

    issued = _authenticator(repository).authenticate(VALID_CPF)

    assert issued is not None
    claims = jwt.decode(issued.access_token, KEY, algorithms=[ALGORITHM], audience=CUSTOMER_AUDIENCE, issuer=ISSUER, options={"verify_exp": False})
    assert claims["sub"] == CUSTOMER_ID
    assert repository.calls == ["52998224725"]


def test_cpf_with_wrong_check_digits_is_rejected_without_querying_the_database():
    repository = FakeRepository({"52998224726": CUSTOMER_ID})

    assert _authenticator(repository).authenticate("529.982.247-26") is None
    assert repository.calls == []


def test_unknown_or_inactive_customer_is_rejected_the_same_way():
    repository = FakeRepository({})

    assert _authenticator(repository).authenticate(VALID_CPF) is None
    assert repository.calls == ["52998224725"]


def test_signing_key_is_not_read_when_the_customer_is_rejected():
    key_reads = []
    repository = FakeRepository({})

    _authenticator(repository, key_reads).authenticate(VALID_CPF)

    assert key_reads == []


def test_signing_key_is_read_when_the_customer_is_accepted():
    key_reads = []
    repository = FakeRepository({"52998224725": CUSTOMER_ID})

    _authenticator(repository, key_reads).authenticate(VALID_CPF)

    assert key_reads == [True]
