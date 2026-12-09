"""Service checks: run without network; secrets must never reach output."""

import json
from collections.abc import Iterator
from typing import Any

import psycopg
import pytest
from google.auth.exceptions import RefreshError
from pydantic import SecretStr
from typer.testing import CliRunner

from prepwise import connectivity
from prepwise.cli import app
from prepwise.config import Settings, get_settings
from prepwise.connectivity import ServiceCheckError

FAKE_KEY = "-----BEGIN PRIVATE KEY-----\nNOT-A-REAL-KEY\n-----END PRIVATE KEY-----\n"


def key_json(**overrides: Any) -> SecretStr:
    info = {
        "type": "service_account",
        "project_id": "demo",
        "private_key": FAKE_KEY,
        "client_email": "bot@demo.iam.gserviceaccount.com",
        "token_uri": "https://oauth2.googleapis.com/token",
    }
    info.update(overrides)
    return SecretStr(json.dumps(info))


def test_service_account_info_accepts_valid_key() -> None:
    assert connectivity.service_account_info(key_json())["project_id"] == "demo"


@pytest.mark.parametrize(
    ("secret", "message"),
    [
        (SecretStr('{"private_key": "abc'), "not valid JSON"),
        (SecretStr("[1, 2]"), "must be an object"),
        (key_json(client_email=""), "missing: client_email"),
        (key_json(type="authorized_user"), "wrong type"),
    ],
)
def test_service_account_info_rejects_bad_keys(secret: SecretStr, message: str) -> None:
    with pytest.raises(ServiceCheckError, match=message) as err:
        connectivity.service_account_info(secret)
    assert "abc" not in str(err.value)


def test_check_google_returns_email_when_token_issued(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, Any] = {}

    class FakeCreds:
        def refresh(self, request: Any) -> None:
            seen["timeout"] = request.keywords["timeout"]

    monkeypatch.setattr(
        "google.oauth2.service_account.Credentials.from_service_account_info",
        lambda info, scopes: FakeCreds(),
    )
    assert connectivity.check_google(key_json(), 7.0) == "bot@demo.iam.gserviceaccount.com"
    assert seen["timeout"] == 7.0


def test_check_google_hides_error_details(monkeypatch: pytest.MonkeyPatch) -> None:
    class FailingCreds:
        def refresh(self, request: Any) -> None:
            raise RefreshError("invalid_grant: secret detail")

    monkeypatch.setattr(
        "google.oauth2.service_account.Credentials.from_service_account_info",
        lambda info, scopes: FailingCreds(),
    )
    with pytest.raises(ServiceCheckError, match="RefreshError") as err:
        connectivity.check_google(key_json(), 1.0)
    assert "secret detail" not in str(err.value)


class FakeCursor:
    def __enter__(self) -> "FakeCursor":
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def execute(self, sql: str) -> None:
        assert sql == "SHOW server_version"

    def fetchone(self) -> tuple[str]:
        return ("17.12 (Ubuntu)",)


class FakeConnection(FakeCursor):
    def cursor(self) -> FakeCursor:
        return FakeCursor()


def test_check_database_returns_version(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: dict[str, Any] = {}

    def fake_connect(url: str, **kwargs: Any) -> FakeConnection:
        calls.update(kwargs, url=url)
        return FakeConnection()

    monkeypatch.setattr(psycopg, "connect", fake_connect)
    assert connectivity.check_database(SecretStr("postgresql://u:pw@h/db"), 5.0) == "17.12"
    assert calls["connect_timeout"] == 5
    assert calls["prepare_threshold"] is None  # safe behind a transaction pooler


def test_check_database_hides_error_details(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(url: str, **kwargs: Any) -> None:
        raise psycopg.OperationalError("password authentication failed for user pw-leak")

    monkeypatch.setattr(psycopg, "connect", fail)
    with pytest.raises(ServiceCheckError, match="OperationalError") as err:
        connectivity.check_database(SecretStr("postgresql://u:pw@h/db"), 5.0)
    assert "pw-leak" not in str(err.value)


def test_blank_env_values_count_as_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PREPWISE_BREVO_API_KEY", "")
    assert Settings(_env_file=None).brevo_api_key is None


@pytest.fixture
def isolated_settings(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Settings from the test's env vars only, never from a developer's .env."""
    monkeypatch.setattr(
        "prepwise.cli.get_settings", lambda: Settings(_env_file=None, http_timeout_s=3)
    )
    for key in ("DATABASE_URL", "GOOGLE_SERVICE_ACCOUNT_JSON", "BREVO_API_KEY"):
        monkeypatch.delenv(f"PREPWISE_{key}", raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_check_config_live_reports_each_service(
    monkeypatch: pytest.MonkeyPatch, isolated_settings: None
) -> None:
    monkeypatch.setenv("PREPWISE_DATABASE_URL", "postgresql://u:hunter2@h/db")
    monkeypatch.setenv("PREPWISE_GOOGLE_SERVICE_ACCOUNT_JSON", key_json().get_secret_value())
    monkeypatch.setattr(connectivity, "check_database", lambda s, t: "17.12")
    monkeypatch.setattr(connectivity, "check_google", lambda s, t: "bot@demo")

    result = CliRunner().invoke(app, ["check-config", "--live"])

    assert result.exit_code == 0
    assert "database: OK (Postgres 17.12)" in result.stdout
    assert "google_sheets: OK (bot@demo)" in result.stdout
    assert "brevo_email: not configured" in result.stdout
    assert "hunter2" not in result.stdout and "NOT-A-REAL-KEY" not in result.stdout


def test_check_config_live_fails_with_exit_code(
    monkeypatch: pytest.MonkeyPatch, isolated_settings: None
) -> None:
    monkeypatch.setenv("PREPWISE_DATABASE_URL", "postgresql://u:hunter2@h/db")
    monkeypatch.setenv("PREPWISE_BREVO_API_KEY", "xkeysib-secret")

    def broken(secret: SecretStr, timeout: float) -> str:
        raise ServiceCheckError("database connection failed (OperationalError)")

    monkeypatch.setattr(connectivity, "check_database", broken)
    monkeypatch.setattr(connectivity, "check_brevo", lambda s, e, t: "brevo fine")
    result = CliRunner().invoke(app, ["check-config", "--live"])

    assert result.exit_code == 1
    assert "database: FAILED (database connection failed (OperationalError))" in result.stdout
    assert "brevo_email: OK (brevo fine)" in result.stdout
    assert "xkeysib-secret" not in result.stdout


class FakeBrevoResponse:
    def __init__(self, status: int, senders: list[dict[str, Any]] | None = None) -> None:
        self.status_code = status
        self._senders = senders or []

    def json(self) -> dict[str, Any]:
        return {"senders": self._senders}


@pytest.mark.parametrize(
    ("status", "senders", "email", "expected"),
    [
        (200, [{"email": "Me@x.com", "active": True}], "me@x.com", "key OK, sender verified"),
        (200, [], None, "key OK; PREPWISE_BREVO_SENDER_EMAIL not set (0 senders)"),
    ],
)
def test_check_brevo_ok(
    monkeypatch: pytest.MonkeyPatch,
    status: int,
    senders: list[dict[str, Any]],
    email: str | None,
    expected: str,
) -> None:
    seen: dict[str, Any] = {}

    def fake_get(url: str, headers: dict[str, str], timeout: float) -> FakeBrevoResponse:
        seen.update(url=url, key=headers["api-key"], timeout=timeout)
        return FakeBrevoResponse(status, senders)

    monkeypatch.setattr("requests.get", fake_get)
    assert connectivity.check_brevo(SecretStr("xkeysib-1"), email, 4.0) == expected
    assert seen == {"url": "https://api.brevo.com/v3/senders", "key": "xkeysib-1", "timeout": 4.0}


@pytest.mark.parametrize(
    ("status", "senders", "message"),
    [
        (401, [], "HTTP 401"),
        (200, [{"email": "other@x.com", "active": True}], "not a Brevo sender"),
        (200, [{"email": "me@x.com", "active": False}], "not verified yet"),
    ],
)
def test_check_brevo_failures(
    monkeypatch: pytest.MonkeyPatch, status: int, senders: list[dict[str, Any]], message: str
) -> None:
    monkeypatch.setattr("requests.get", lambda *a, **k: FakeBrevoResponse(status, senders))
    with pytest.raises(ServiceCheckError, match=message) as err:
        connectivity.check_brevo(SecretStr("xkeysib-secret"), "me@x.com", 1.0)
    assert "xkeysib-secret" not in str(err.value)


def test_check_brevo_network_error(monkeypatch: pytest.MonkeyPatch) -> None:
    import requests

    def boom(*args: object, **kwargs: object) -> None:
        raise requests.ConnectionError("dns failure for secret-host")

    monkeypatch.setattr("requests.get", boom)
    with pytest.raises(ServiceCheckError, match=r"unreachable \(ConnectionError\)"):
        connectivity.check_brevo(SecretStr("k"), None, 1.0)
