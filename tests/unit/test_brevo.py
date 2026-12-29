import json
import urllib.error

import pytest

from src.send_notifications.brevo import BREVO_URL, TIMEOUT_SECONDS, BrevoEmailSender
from src.send_notifications.service import OutboxMessage, SendError

API_KEY = "xkeysib-chave-de-teste-nao-real"
FROM_EMAIL = "nao-responder@autogarage.local"
RECIPIENT = "ana@autogarage.local"


def message():
    return OutboxMessage(
        id="b0000000-0000-4000-8000-000000000001",
        channel=1,
        recipient=RECIPIENT,
        subject="Ordem de serviço: recebida",
        body="Olá, Ana.",
        attempts=0,
    )


class FakeResponse:
    def __init__(self, status):
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeOpener:
    def __init__(self, status=201, raises=None):
        self._status = status
        self._raises = raises
        self.request = None
        self.timeout = None

    def __call__(self, request, timeout):
        self.request = request
        self.timeout = timeout
        if self._raises is not None:
            raise self._raises
        return FakeResponse(self._status)


def sender(opener):
    return BrevoEmailSender(api_key=API_KEY, from_email=FROM_EMAIL, from_name="AutoGarage", opener=opener)


def test_posts_message_to_brevo_with_api_key_and_sender():
    opener = FakeOpener(status=201)

    sender(opener).send(message())

    request = opener.request
    assert request.full_url == BREVO_URL
    assert request.get_method() == "POST"
    assert request.get_header("Api-key") == API_KEY
    assert request.get_header("Content-type") == "application/json"
    assert opener.timeout == TIMEOUT_SECONDS
    assert json.loads(request.data) == {
        "sender": {"email": FROM_EMAIL, "name": "AutoGarage"},
        "to": [{"email": RECIPIENT}],
        "subject": "Ordem de serviço: recebida",
        "textContent": "Olá, Ana.",
    }


@pytest.mark.parametrize("status", [200, 201, 202])
def test_accepted_statuses_do_not_raise(status):
    sender(FakeOpener(status=status)).send(message())


def test_http_error_becomes_send_error_without_key_or_recipient():
    error = urllib.error.HTTPError(BREVO_URL, 400, "bad request", {}, None)

    with pytest.raises(SendError) as raised:
        sender(FakeOpener(raises=error)).send(message())

    text = str(raised.value)
    assert text == "Brevo returned status 400."
    assert API_KEY not in text
    assert RECIPIENT not in text


def test_network_failure_becomes_send_error_without_details():
    error = urllib.error.URLError(f"timed out for {RECIPIENT}")

    with pytest.raises(SendError) as raised:
        sender(FakeOpener(raises=error)).send(message())

    assert str(raised.value) == "Brevo request failed."
    assert RECIPIENT not in str(raised.value)


def test_timeout_becomes_send_error():
    with pytest.raises(SendError):
        sender(FakeOpener(raises=TimeoutError())).send(message())
