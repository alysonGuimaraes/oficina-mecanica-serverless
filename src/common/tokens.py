"""Emissão de JWT (HS256) compartilhada pelas funções de autenticação.

Cada função assina com a própria chave e usa o próprio issuer. A API valida cada token pelo par
issuer, audience e chave, e nunca emite token de cliente.
"""

import datetime as dt
import uuid
from dataclasses import dataclass
from typing import Any

import jwt

ALGORITHM = "HS256"


@dataclass(frozen=True)
class IssuedToken:
    access_token: str
    expires_in: int


def issue_token(
    *,
    subject: str,
    issuer: str,
    audience: str,
    signing_key: str,
    ttl_minutes: int,
    now: dt.datetime,
    claims: dict[str, Any],
) -> IssuedToken:
    issued_at = int(now.timestamp())
    lifetime_seconds = ttl_minutes * 60
    payload = {
        **claims,
        "iss": issuer,
        "aud": audience,
        "sub": subject,
        "iat": issued_at,
        "exp": issued_at + lifetime_seconds,
        "jti": str(uuid.uuid4()),
    }
    token = jwt.encode(payload, signing_key, algorithm=ALGORITHM)
    return IssuedToken(access_token=token, expires_in=lifetime_seconds)
