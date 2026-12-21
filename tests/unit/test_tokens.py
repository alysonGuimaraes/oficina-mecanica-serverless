import datetime as dt

import jwt
import pytest

from src.auth_customer.tokens import ALGORITHM, CUSTOMER_AUDIENCE, issue_customer_token

ISSUER = "https://autogarage-auth.example.run.app"
KEY = "test-customer-key-with-enough-length-0123456789"
CUSTOMER_ID = "a1b2c3d4-0000-4000-8000-000000000001"
NOW = dt.datetime(2026, 12, 21, 12, 0, 0, tzinfo=dt.timezone.utc)


def _issue(**overrides):
    options = {
        "customer_id": CUSTOMER_ID,
        "issuer": ISSUER,
        "signing_key": KEY,
        "ttl_minutes": 60,
        "now": NOW,
    }
    options.update(overrides)
    return issue_customer_token(**options)


def test_token_carries_issuer_audience_subject_and_customer_role():
    issued = _issue()

    claims = jwt.decode(
        issued.access_token,
        KEY,
        algorithms=[ALGORITHM],
        audience=CUSTOMER_AUDIENCE,
        issuer=ISSUER,
        options={"verify_exp": False},
    )

    assert claims["sub"] == CUSTOMER_ID
    assert claims["role"] == "CUSTOMER"
    assert claims["iss"] == ISSUER
    assert claims["aud"] == CUSTOMER_AUDIENCE


def test_token_lifetime_matches_the_configured_ttl():
    issued = _issue(ttl_minutes=30)

    claims = jwt.decode(
        issued.access_token,
        KEY,
        algorithms=[ALGORITHM],
        audience=CUSTOMER_AUDIENCE,
        options={"verify_exp": False},
    )

    assert claims["exp"] - claims["iat"] == 30 * 60
    assert issued.expires_in == 30 * 60


def test_each_token_has_its_own_jti():
    first = _issue()
    second = _issue()

    first_claims = jwt.decode(first.access_token, KEY, algorithms=[ALGORITHM], audience=CUSTOMER_AUDIENCE, options={"verify_exp": False})
    second_claims = jwt.decode(second.access_token, KEY, algorithms=[ALGORITHM], audience=CUSTOMER_AUDIENCE, options={"verify_exp": False})

    assert first_claims["jti"] != second_claims["jti"]


def test_token_is_rejected_with_another_key():
    issued = _issue()

    with pytest.raises(jwt.InvalidSignatureError):
        jwt.decode(issued.access_token, "another-key-with-enough-length-0123456789", algorithms=[ALGORITHM], audience=CUSTOMER_AUDIENCE)


def test_token_uses_hs256():
    issued = _issue()

    header = jwt.get_unverified_header(issued.access_token)

    assert header["alg"] == "HS256"
