"""Checks that configured services are usable. Results never contain secret values."""

from __future__ import annotations

import functools
import json
from typing import Any

from pydantic import SecretStr

GOOGLE_SCOPES = (
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive.file",
)
REQUIRED_KEY_FIELDS = ("type", "project_id", "private_key", "client_email", "token_uri")


class ServiceCheckError(RuntimeError):
    """A service is configured but not usable. The message is safe to print."""


def service_account_info(secret: SecretStr) -> dict[str, Any]:
    """Parse the one-line service-account JSON and check its shape."""
    try:
        info = json.loads(secret.get_secret_value())
    except json.JSONDecodeError as exc:
        # Report position only: the message must not echo any of the key.
        raise ServiceCheckError(
            f"service-account JSON is not valid JSON (char {exc.pos})"
        ) from None
    if not isinstance(info, dict):
        raise ServiceCheckError("service-account JSON must be an object")
    missing = [f for f in REQUIRED_KEY_FIELDS if not info.get(f)]
    if missing:
        raise ServiceCheckError(f"service-account JSON is missing: {', '.join(missing)}")
    if info["type"] != "service_account":
        raise ServiceCheckError(
            "service-account JSON has the wrong type (expected service_account)"
        )
    return info


def check_google(secret: SecretStr, timeout_s: float) -> str:
    """Exchange the key for an access token; return the service account's email."""
    from google.auth.exceptions import GoogleAuthError
    from google.auth.transport.requests import Request
    from google.oauth2.service_account import Credentials

    info = service_account_info(secret)
    try:
        creds = Credentials.from_service_account_info(info, scopes=list(GOOGLE_SCOPES))
        request = Request()
        creds.refresh(functools.partial(request, timeout=timeout_s))
    except (GoogleAuthError, ValueError) as exc:
        raise ServiceCheckError(f"Google rejected the key ({type(exc).__name__})") from None
    return str(info["client_email"])


def check_database(url: SecretStr, timeout_s: float) -> str:
    """Connect and run a trivial query; return the server's major version."""
    import psycopg

    try:
        with (
            psycopg.connect(
                url.get_secret_value(), connect_timeout=int(timeout_s), prepare_threshold=None
            ) as conn,
            conn.cursor() as cur,
        ):
            cur.execute("SHOW server_version")
            row = cur.fetchone()
    except psycopg.Error as exc:
        # psycopg messages can include host and user but never the password; keep only the class.
        raise ServiceCheckError(f"database connection failed ({type(exc).__name__})") from None
    version = str(row[0]) if row else "unknown"
    return version.split()[0]


BREVO_API = "https://api.brevo.com/v3"


def check_brevo(api_key: SecretStr, sender_email: str | None, timeout_s: float) -> str:
    """List senders (no email is sent); confirm the configured sender is active."""
    import requests

    try:
        response = requests.get(
            f"{BREVO_API}/senders",
            headers={"api-key": api_key.get_secret_value(), "accept": "application/json"},
            timeout=timeout_s,
        )
    except requests.RequestException as exc:
        raise ServiceCheckError(f"Brevo unreachable ({type(exc).__name__})") from None
    if response.status_code != 200:
        # Brevo's error body is a code and a short message (e.g. "Key not found"); no key in it.
        try:
            reason = str(response.json().get("message", ""))[:80]
        except ValueError:
            reason = ""
        detail = f": {reason}" if reason else ""
        raise ServiceCheckError(f"Brevo rejected the key (HTTP {response.status_code}{detail})")
    senders = response.json().get("senders", [])
    if sender_email is None:
        return f"key OK; PREPWISE_BREVO_SENDER_EMAIL not set ({len(senders)} senders)"
    match = [s for s in senders if str(s.get("email", "")).lower() == sender_email.lower()]
    if not match:
        raise ServiceCheckError("key OK, but the sender email is not a Brevo sender")
    if not match[0].get("active", False):
        raise ServiceCheckError("key OK, but the sender is not verified yet")
    return "key OK, sender verified"
