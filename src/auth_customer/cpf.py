"""Validação de CPF pelos dígitos verificadores.

A regra é reimplementada aqui, e não importada da API: a função não compartilha código de domínio
com a API. Os testes deste módulo cobrem os casos de referência.
"""

import re

_CPF_PATTERN = re.compile(r"^(\d{11}|\d{3}\.\d{3}\.\d{3}-\d{2})$")


def parse(value: str) -> str | None:
    """Devolve os 11 dígitos do CPF, ou None se o formato for inválido.

    Aceita só dígitos ou o formato com pontos e traço. Qualquer outro caractere é recusado.
    """
    if not isinstance(value, str):
        return None
    candidate = value.strip()
    if not _CPF_PATTERN.match(candidate):
        return None
    return re.sub(r"\D", "", candidate)


def is_valid(digits: str) -> bool:
    """Confere os dígitos verificadores de um CPF já normalizado (11 dígitos)."""
    if len(digits) != 11 or not digits.isdigit():
        return False
    if digits == digits[0] * 11:
        return False

    for position in (9, 10):
        total = sum(int(digits[i]) * (position + 1 - i) for i in range(position))
        expected = (total * 10) % 11 % 10
        if expected != int(digits[position]):
            return False
    return True
