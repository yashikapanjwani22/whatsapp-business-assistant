"""Admin sign-in through Supabase Auth (FR-14, TC-18.1).

The admin signs in with an email and password stored in Supabase Auth (created in the
Supabase dashboard). The app calls Supabase's password-grant endpoint with the project's
public anon key and accepts the user only if Supabase confirms the password **and** the
email is the configured admin. The app keeps the email in the session, never the password.
"""

from __future__ import annotations

from pydantic import SecretStr


class AuthError(RuntimeError):
    """Sign-in failed. The message is safe to show (no secrets, no server detail)."""


def sign_in(
    supabase_url: str,
    anon_key: SecretStr,
    email: str,
    password: SecretStr,
    allowed_email: str | None,
    timeout_s: float = 20.0,
) -> str:
    """Return the signed-in admin's email, or raise AuthError."""
    import requests

    email = email.strip().lower()
    if not allowed_email or email != allowed_email.strip().lower():
        raise AuthError("Wrong email or password")  # same message: don't reveal who's admin
    try:
        response = requests.post(
            f"{supabase_url.rstrip('/')}/auth/v1/token",
            params={"grant_type": "password"},
            json={"email": email, "password": password.get_secret_value()},
            headers={"apikey": anon_key.get_secret_value()},
            timeout=timeout_s,
        )
    except requests.RequestException:
        raise AuthError("Sign-in service unreachable, try again") from None
    if response.status_code != 200:
        raise AuthError("Wrong email or password")
    user_email = str(response.json().get("user", {}).get("email", "")).lower()
    if user_email != email:
        raise AuthError("Wrong email or password")
    return user_email
