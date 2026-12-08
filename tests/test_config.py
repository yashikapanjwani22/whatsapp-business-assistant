import pytest
from pydantic import ValidationError

from prepwise.config import Environment, Settings


def test_defaults_without_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ("PREPWISE_DATABASE_URL", "PREPWISE_ENVIRONMENT", "PREPWISE_TIMEZONE"):
        monkeypatch.delenv(key, raising=False)
    settings = Settings(_env_file=None)
    assert settings.environment is Environment.LOCAL
    assert settings.timezone == "Asia/Kolkata"
    assert settings.database_url is None


def test_reads_prefixed_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PREPWISE_ENVIRONMENT", "ci")
    monkeypatch.setenv("PREPWISE_DATABASE_URL", "postgresql://u:p@localhost/db")
    settings = Settings(_env_file=None)
    assert settings.environment is Environment.CI
    assert settings.require_database().get_secret_value().startswith("postgresql://")


def test_secrets_are_masked(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PREPWISE_BREVO_API_KEY", "xkeysib-very-secret")
    settings = Settings(_env_file=None)
    assert "very-secret" not in repr(settings)
    assert "very-secret" not in str(settings.model_dump())


def test_rejects_unknown_timezone() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, timezone="Mars/Olympus")


def test_rejects_bad_log_level() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, log_level="LOUD")


def test_require_database_fails_clearly(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PREPWISE_DATABASE_URL", raising=False)
    with pytest.raises(RuntimeError, match="PREPWISE_DATABASE_URL"):
        Settings(_env_file=None).require_database()
