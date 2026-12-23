"""Emissão do JWT de cliente (HS256, com issuer e audience próprios).

O token é assinado somente com a chave de cliente. A API valida esse token pelo par issuer e audience,
e nunca emite token de cliente.
"""

import datetime as dt

from src.common.tokens import ALGORITHM, IssuedToken, issue_token

CUSTOMER_AUDIENCE = "autogarage-customer"
CUSTOMER_ROLE = "CUSTOMER"

__all__ = ["ALGORITHM", "CUSTOMER_AUDIENCE", "CUSTOMER_ROLE", "IssuedToken", "issue_customer_token"]


def issue_customer_token(
    *,
    customer_id: str,
    issuer: str,
    signing_key: str,
    ttl_minutes: int,
    now: dt.datetime,
) -> IssuedToken:
    return issue_token(
        subject=customer_id,
        issuer=issuer,
        audience=CUSTOMER_AUDIENCE,
        signing_key=signing_key,
        ttl_minutes=ttl_minutes,
        now=now,
        claims={"role": CUSTOMER_ROLE},
    )
