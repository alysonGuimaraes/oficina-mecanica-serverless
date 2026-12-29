from src.send_notifications.http import handle
from src.send_notifications.service import BatchResult


class FakeRequest:
    def __init__(self, method="POST"):
        self.method = method


def test_post_runs_one_batch_and_returns_counts():
    calls = []

    def run_batch():
        calls.append(True)
        return BatchResult(claimed=3, sent=2, failed=1)

    body, status, headers = handle(FakeRequest("POST"), run_batch)

    assert calls == [True]
    assert status == 200
    assert body == {"claimed": 3, "sent": 2, "failed": 1}
    assert headers["Cache-Control"] == "no-store"


def test_other_methods_are_rejected_without_running_a_batch():
    calls = []

    body, status, _ = handle(FakeRequest("GET"), lambda: calls.append(True))

    assert calls == []
    assert status == 405
    assert body == {"error": "method_not_allowed"}
