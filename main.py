"""Ponto de entrada da função no Cloud Functions (gen2).

Entry point: `auth_customer`. A configuração e as conexões são criadas na primeira chamada
de cada instância e reaproveitadas nas seguintes.
"""

import datetime as dt

import functions_framework

from src.auth_customer.config import Settings
from src.auth_customer.customers import PostgresCustomerRepository
from src.auth_customer.http import handle
from src.auth_customer.secrets import read_secret
from src.auth_customer.service import CustomerAuthenticator

_authenticator: CustomerAuthenticator | None = None


def _build_authenticator() -> CustomerAuthenticator:
    settings = Settings.from_env()
    repository = PostgresCustomerRepository(
        {
            "host": settings.db_host,
            "port": settings.db_port,
            "dbname": settings.db_name,
            "user": settings.db_user,
            "password": read_secret(settings.db_password_secret),
            "connect_timeout": 5,
        }
    )
    return CustomerAuthenticator(
        repository=repository,
        issuer=settings.token_issuer,
        signing_key=lambda: read_secret(settings.jwt_key_secret),
        ttl_minutes=settings.token_ttl_minutes,
        clock=lambda: dt.datetime.now(dt.timezone.utc),
    )


@functions_framework.http
def auth_customer(request):
    global _authenticator
    if _authenticator is None:
        _authenticator = _build_authenticator()
    return handle(request, _authenticator)
