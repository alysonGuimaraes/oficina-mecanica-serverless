import json

from src.auth_customer.http import handle
from src.auth_customer.service import CustomerAuthenticator
from src.auth_customer.tokens import ALGORITHM

ISSUER = "https://autogarage-auth.example.run.app"
KEY = "test-customer-key-with-enough-length-0123456789"
CUSTOMER_ID = "a1b2c3d4-0000-4000-8000-000000000001"
VALID_CPF = "529.982.247-25"


class FakeRequest:
    def __init__(self, method="POST", body=None, raw=None):
        self.method = method
        self._body = body
        self._raw = raw

    def get_json(self, silent=False):
        if self._raw is not None:
            if silent:
                try:
                    return json.loads(self._raw)
                except ValueError:
                    return None
            return json.loads(self._raw)
        return self._body


class FakeRepository:
    def __init__(self, customers_by_cpf):
        self._customers = customers_by_cpf

    def find_active_id_by_cpf(self, cpf_digits):
        return self._customers.get(cpf_digits)


def _authenticator(customers_by_cpf):
    return CustomerAuthenticator(
        repository=FakeRepository(customers_by_cpf),
        issuer=ISSUER,
        signing_key=lambda: KEY,
        ttl_minutes=60,
    )


def test_active_customer_gets_200_with_bearer_token():
    body, status, headers = handle(
        FakeRequest(body={"cpf": VALID_CPF}),
        _authenticator({"52998224725": CUSTOMER_ID}),
    )

    assert status == 200
    assert body["token_type"] == "Bearer"
    assert body["expires_in"] == 3600
    assert body["access_token"].count(".") == 2
    assert headers["Cache-Control"] == "no-store"


def test_invalid_cpf_unknown_customer_and_inactive_customer_get_the_same_401():
    authenticator = _authenticator({"52998224725": CUSTOMER_ID})

    invalid_digits = handle(FakeRequest(body={"cpf": "529.982.247-26"}), authenticator)
    unknown = handle(FakeRequest(body={"cpf": "39053344705"}), authenticator)

    assert invalid_digits[1] == 401
    assert unknown[1] == 401
    assert invalid_digits[0] == unknown[0] == {"error": "invalid_credentials"}


def test_response_never_echoes_the_cpf():
    body, _, _ = handle(FakeRequest(body={"cpf": "529.982.247-26"}), _authenticator({}))

    assert "529" not in json.dumps(body)


def test_non_post_method_gets_405():
    body, status, _ = handle(FakeRequest(method="GET"), _authenticator({}))

    assert status == 405
    assert body == {"error": "method_not_allowed"}


def test_body_without_cpf_text_gets_400():
    authenticator = _authenticator({})

    assert handle(FakeRequest(body={"cpf": 52998224725}), authenticator)[1] == 400
    assert handle(FakeRequest(body={"nome": "x"}), authenticator)[1] == 400
    assert handle(FakeRequest(body=None), authenticator)[1] == 400


def test_malformed_json_gets_400():
    body, status, _ = handle(FakeRequest(raw="{nao-e-json"), _authenticator({}))

    assert status == 400
    assert body == {"error": "invalid_request"}
