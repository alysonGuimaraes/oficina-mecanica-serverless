from src.send_notifications.service import (
    CHANNEL_EMAIL,
    OutboxMessage,
    SendError,
    process_batch,
    retry_delay_seconds,
)

MESSAGE_ID = "b0000000-0000-4000-8000-000000000001"


def message(message_id=MESSAGE_ID, channel=CHANNEL_EMAIL, attempts=0):
    return OutboxMessage(
        id=message_id,
        channel=channel,
        recipient="ana@autogarage.local",
        subject="Ordem de serviço: recebida",
        body="Olá, Ana.",
        attempts=attempts,
    )


class FakeStore:
    def __init__(self, messages=()):
        self._messages = list(messages)
        self.claim_args = None
        self.sent = []
        self.failed = []

    def claim(self, limit, max_attempts, lease_seconds):
        self.claim_args = (limit, max_attempts, lease_seconds)
        return self._messages

    def mark_sent(self, message_id):
        self.sent.append(message_id)

    def mark_failed(self, message_id, attempts, error, delay_seconds):
        self.failed.append((message_id, attempts, error, delay_seconds))


class FakeSender:
    def __init__(self, failures=None):
        self._failures = failures or {}
        self.sent_ids = []

    def send(self, msg):
        if msg.id in self._failures:
            raise self._failures[msg.id]
        self.sent_ids.append(msg.id)


def run(store, sender, batch_size=20, max_attempts=5, lease_seconds=300):
    return process_batch(store, sender, batch_size, max_attempts, lease_seconds)


def test_claim_receives_batch_size_attempt_limit_and_lease():
    store = FakeStore()

    run(store, FakeSender(), batch_size=7, max_attempts=3, lease_seconds=120)

    assert store.claim_args == (7, 3, 120)


def test_sent_messages_are_marked_sent_and_counted():
    store = FakeStore([message("id-1"), message("id-2")])
    sender = FakeSender()

    result = run(store, sender)

    assert sender.sent_ids == ["id-1", "id-2"]
    assert store.sent == ["id-1", "id-2"]
    assert store.failed == []
    assert (result.claimed, result.sent, result.failed) == (2, 2, 0)


def test_send_error_is_recorded_with_next_attempt_and_its_message():
    store = FakeStore([message(attempts=0)])
    sender = FakeSender({MESSAGE_ID: SendError("Brevo returned status 500.")})

    result = run(store, sender)

    assert store.sent == []
    assert store.failed == [(MESSAGE_ID, 1, "Brevo returned status 500.", retry_delay_seconds(1))]
    assert (result.claimed, result.sent, result.failed) == (1, 0, 1)


def test_unexpected_exception_stores_only_its_type_not_its_text():
    store = FakeStore([message()])
    sender = FakeSender({MESSAGE_ID: RuntimeError("corpo: Olá, Ana")})

    run(store, sender)

    _, _, error, _ = store.failed[0]
    assert error == "RuntimeError"
    assert "Ana" not in error


def test_unsupported_channel_is_recorded_as_failure_without_sending():
    store = FakeStore([message(channel=99)])
    sender = FakeSender()

    result = run(store, sender)

    assert sender.sent_ids == []
    assert store.failed[0][2] == "Unsupported outbox channel."
    assert result.failed == 1


def test_one_failure_does_not_stop_the_rest_of_the_batch():
    store = FakeStore([message("id-1"), message("id-2")])
    sender = FakeSender({"id-1": SendError("Brevo request failed.")})

    result = run(store, sender)

    assert store.sent == ["id-2"]
    assert [f[0] for f in store.failed] == ["id-1"]
    assert (result.sent, result.failed) == (1, 1)


def test_retry_delay_doubles_from_two_minutes_and_is_capped_at_one_hour():
    assert retry_delay_seconds(1) == 120
    assert retry_delay_seconds(2) == 240
    assert retry_delay_seconds(3) == 480
    assert retry_delay_seconds(10) == 3600
