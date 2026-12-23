"""Configuração da função de funcionário, lida do ambiente.

Os valores sensíveis não ficam no ambiente: ele guarda só o nome do recurso do Secret Manager.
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
    token_issuer: str
    token_ttl_minutes: int
    jwt_key_secret: str
    pepper_secret: str
    db_host: str
    db_port: int
    db_name: str
    db_user: str
    db_password_secret: str

    @classmethod
    def from_env(cls) -> "Settings":
        ttl = int(os.environ.get("EMPLOYEE_TOKEN_TTL_MINUTES", "15"))
        if ttl <= 0:
            raise RuntimeError("EMPLOYEE_TOKEN_TTL_MINUTES deve ser um inteiro positivo")
        return cls(
            token_issuer=_required("EMPLOYEE_TOKEN_ISSUER"),
            token_ttl_minutes=ttl,
            jwt_key_secret=_required("EMPLOYEE_JWT_KEY_SECRET"),
            pepper_secret=_required("PASSWORD_PEPPER_SECRET"),
            db_host=_required("DB_HOST"),
            db_port=int(os.environ.get("DB_PORT", "5432")),
            db_name=os.environ.get("DB_NAME", "autogarage"),
            db_user=os.environ.get("DB_USER", "autogarage_employee_auth"),
            db_password_secret=_required("DB_PASSWORD_SECRET"),
        )
