"""Emissão do JWT de cliente (HS256, com issuer e audience próprios).

O token é assinado somente com a chave de cliente. A API valida esse token pelo par issuer e audience,
e nunca emite token de cliente.
"""

import datetime as dt
import uuid
from dataclasses import dataclass

import jwt

CUSTOMER_AUDIENCE = "autogarage-customer"
CUSTOMER_ROLE = "CUSTOMER"
ALGORITHM = "HS256"


@dataclass(frozen=True)
class IssuedToken:
    access_token: str
    expires_in: int


def issue_customer_token(
    *,
    customer_id: str,
    issuer: str,
    signing_key: str,
    ttl_minutes: int,
    now: dt.datetime,
) -> IssuedToken:
    issued_at = int(now.timestamp())
    lifetime_seconds = ttl_minutes * 60
    payload = {
        "iss": issuer,
        "aud": CUSTOMER_AUDIENCE,
        "sub": customer_id,
        "role": CUSTOMER_ROLE,
        "iat": issued_at,
        "exp": issued_at + lifetime_seconds,
        "jti": str(uuid.uuid4()),
    }
    token = jwt.encode(payload, signing_key, algorithm=ALGORITHM)
    return IssuedToken(access_token=token, expires_in=lifetime_seconds)
