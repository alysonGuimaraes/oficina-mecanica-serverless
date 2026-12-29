"""Configuração da função de notificações, lida do ambiente.

A chave do Brevo vem como variável de ambiente no deploy (secret do GitHub, como era na API).
A senha do banco vem do Secret Manager, pelo nome do recurso.
"""

import os
from dataclasses import dataclass


def _required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"Variável de ambiente obrigatória ausente: {name}")
    return value


@dataclass(frozen=True)
class Settings:
    db_host: str
    db_port: int
    db_name: str
    db_user: str
    db_password_secret: str
    brevo_api_key: str
    brevo_from_email: str
    brevo_from_name: str
    batch_size: int
    max_attempts: int
    lease_seconds: int

    @classmethod
    def from_env(cls) -> "Settings":
        settings = cls(
            db_host=_required("DB_HOST"),
            db_port=int(os.environ.get("DB_PORT", "5432")),
            db_name=os.environ.get("DB_NAME", "autogarage"),
            db_user=os.environ.get("DB_USER", "autogarage_notifier"),
            db_password_secret=_required("DB_PASSWORD_SECRET"),
            brevo_api_key=_required("BREVO_API_KEY"),
            brevo_from_email=_required("BREVO_FROM_EMAIL"),
            brevo_from_name=os.environ.get("BREVO_FROM_NAME", "AutoGarage"),
            batch_size=int(os.environ.get("OUTBOX_BATCH_SIZE", "20")),
            max_attempts=int(os.environ.get("OUTBOX_MAX_ATTEMPTS", "5")),
            lease_seconds=int(os.environ.get("OUTBOX_LEASE_SECONDS", "300")),
        )
        if settings.batch_size <= 0 or settings.max_attempts <= 0 or settings.lease_seconds <= 0:
            raise RuntimeError("OUTBOX_BATCH_SIZE, OUTBOX_MAX_ATTEMPTS e OUTBOX_LEASE_SECONDS devem ser inteiros positivos")
        return settings
