"""Normalização do e-mail e verificação da senha, iguais às da API.

A API guarda a senha como SHA-512 hexadecimal de (senha + pepper). Esta função precisa gerar o mesmo
valor, por isso o algoritmo não pode mudar sem migrar os hashes de todos os funcionários.
"""

import hashlib
import hmac
import re

_WHITESPACE = re.compile(r"\s+")


def normalize_email(raw: str) -> str:
    """Espaços extras viram um só e as bordas são removidas. A comparação com o banco ignora maiúsculas."""
    return _WHITESPACE.sub(" ", raw).strip()


def hash_password(password: str, pepper: str) -> str:
    return hashlib.sha512(f"{password}{pepper}".encode("utf-8")).hexdigest()


def password_matches(password: str, pepper: str, stored_hash: str) -> bool:
    return hmac.compare_digest(hash_password(password, pepper), stored_hash)
