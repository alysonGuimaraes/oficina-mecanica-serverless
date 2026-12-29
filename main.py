"""Pontos de entrada das funções no Cloud Functions (gen2).

Entry points: `auth_customer` (cliente, por CPF), `auth_employee` (funcionário, por e-mail e senha) e
`send_notifications` (envio da outbox, chamado pelo Cloud Scheduler).
A configuração e as conexões são criadas na primeira chamada de cada instância e reaproveitadas nas seguintes.
"""

import datetime as dt
from typing import Callable

import functions_framework

from src.auth_customer.config import Settings as CustomerSettings
from src.auth_customer.customers import PostgresCustomerRepository
from src.auth_customer.http import handle as handle_customer
from src.auth_customer.service import CustomerAuthenticator
from src.auth_employee.config import Settings as EmployeeSettings
from src.auth_employee.employees import PostgresEmployeeRepository
from src.auth_employee.http import handle as handle_employee
from src.auth_employee.service import EmployeeAuthenticator
from src.common.secrets import read_secret
from src.send_notifications.brevo import BrevoEmailSender
from src.send_notifications.config import Settings as NotificationSettings
from src.send_notifications.http import handle as handle_notifications
from src.send_notifications.outbox import PostgresOutboxStore
from src.send_notifications.service import BatchResult, process_batch

_customer_authenticator: CustomerAuthenticator | None = None
_employee_authenticator: EmployeeAuthenticator | None = None
_notification_runner: Callable[[], BatchResult] | None = None


def _build_customer_authenticator() -> CustomerAuthenticator:
    settings = CustomerSettings.from_env()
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


def _build_employee_authenticator() -> EmployeeAuthenticator:
    settings = EmployeeSettings.from_env()
    repository = PostgresEmployeeRepository(
        {
            "host": settings.db_host,
            "port": settings.db_port,
            "dbname": settings.db_name,
            "user": settings.db_user,
            "password": read_secret(settings.db_password_secret),
            "connect_timeout": 5,
        }
    )
    return EmployeeAuthenticator(
        repository=repository,
        issuer=settings.token_issuer,
        signing_key=lambda: read_secret(settings.jwt_key_secret),
        pepper=lambda: read_secret(settings.pepper_secret),
        ttl_minutes=settings.token_ttl_minutes,
        clock=lambda: dt.datetime.now(dt.timezone.utc),
    )


def _build_notification_runner() -> Callable[[], BatchResult]:
    settings = NotificationSettings.from_env()
    store = PostgresOutboxStore(
        {
            "host": settings.db_host,
            "port": settings.db_port,
            "dbname": settings.db_name,
            "user": settings.db_user,
            "password": read_secret(settings.db_password_secret),
            "connect_timeout": 5,
        }
    )
    sender = BrevoEmailSender(
        api_key=settings.brevo_api_key,
        from_email=settings.brevo_from_email,
        from_name=settings.brevo_from_name,
    )
    return lambda: process_batch(
        store,
        sender,
        batch_size=settings.batch_size,
        max_attempts=settings.max_attempts,
        lease_seconds=settings.lease_seconds,
    )


@functions_framework.http
def send_notifications(request):
    global _notification_runner
    if _notification_runner is None:
        _notification_runner = _build_notification_runner()
    return handle_notifications(request, _notification_runner)


@functions_framework.http
def auth_customer(request):
    global _customer_authenticator
    if _customer_authenticator is None:
        _customer_authenticator = _build_customer_authenticator()
    return handle_customer(request, _customer_authenticator)


@functions_framework.http
def auth_employee(request):
    global _employee_authenticator
    if _employee_authenticator is None:
        _employee_authenticator = _build_employee_authenticator()
    return handle_employee(request, _employee_authenticator)
