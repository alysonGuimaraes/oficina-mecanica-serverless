"""Leitura de segredos, com cache por instância da função.

Formatos aceitos:
- projects/<projeto>/secrets/<nome>/versions/<versão>: lido do Secret Manager (implantação).
- env://<NOME>: lido da variável de ambiente NOME. Usado só para teste local; não use em implantação.
"""

import os
from functools import lru_cache

from google.cloud import secretmanager

LOCAL_PREFIX = "env://"


@lru_cache(maxsize=None)
def read_secret(resource_name: str) -> str:
    if resource_name.startswith(LOCAL_PREFIX):
        return _read_local(resource_name[len(LOCAL_PREFIX):])

    client = secretmanager.SecretManagerServiceClient()
    response = client.access_secret_version(request={"name": resource_name})
    return response.payload.data.decode("utf-8")


def _read_local(variable_name: str) -> str:
    value = os.environ.get(variable_name, "")
    if not value:
        raise RuntimeError(f"Variável de ambiente do segredo local ausente: {variable_name}")
    return value
