"""Envio de e-mail pela API transacional do Brevo (POST /v3/smtp/email), só com a biblioteca padrão.

A chave da API nunca aparece em mensagem de erro. O destinatário também não.
"""

import json
import urllib.error
import urllib.request
from typing import Callable

from .service import OutboxMessage, SendError

BREVO_URL = "https://api.brevo.com/v3/smtp/email"
TIMEOUT_SECONDS = 5
ACCEPTED_STATUSES = (200, 201, 202)

Opener = Callable[..., object]


class BrevoEmailSender:
    def __init__(self, api_key: str, from_email: str, from_name: str, opener: Opener = urllib.request.urlopen) -> None:
        self._api_key = api_key
        self._from_email = from_email
        self._from_name = from_name
        self._opener = opener

    def send(self, message: OutboxMessage) -> None:
        payload = {
            "sender": {"email": self._from_email, "name": self._from_name},
            "to": [{"email": message.recipient}],
            "subject": message.subject,
            "textContent": message.body,
        }
        request = urllib.request.Request(
            BREVO_URL,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "api-key": self._api_key,
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="POST",
        )

        try:
            with self._opener(request, timeout=TIMEOUT_SECONDS) as response:
                status = response.status
        except urllib.error.HTTPError as error:
            raise SendError(f"Brevo returned status {error.code}.") from None
        except (urllib.error.URLError, TimeoutError, OSError):
            raise SendError("Brevo request failed.") from None

        if status not in ACCEPTED_STATUSES:
            raise SendError(f"Brevo returned status {status}.")
