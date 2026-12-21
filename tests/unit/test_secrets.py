import pytest

from src.auth_customer import secrets


@pytest.fixture(autouse=True)
def _clear_cache():
    secrets.read_secret.cache_clear()
    yield
    secrets.read_secret.cache_clear()


def test_env_resource_reads_the_variable(monkeypatch):
    monkeypatch.setenv("TEST_LOCAL_SECRET", "valor-local")

    assert secrets.read_secret("env://TEST_LOCAL_SECRET") == "valor-local"


def test_env_resource_fails_when_the_variable_is_missing(monkeypatch):
    monkeypatch.delenv("TEST_LOCAL_SECRET_MISSING", raising=False)

    with pytest.raises(RuntimeError, match="TEST_LOCAL_SECRET_MISSING"):
        secrets.read_secret("env://TEST_LOCAL_SECRET_MISSING")
