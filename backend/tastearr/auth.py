import hmac

from fastapi import Header, HTTPException
from tastearr.config import get_settings

# Placeholder shipped in docker-compose.yml / .env.example; treat as unset.
_PLACEHOLDER_PASSWORDS = {"change-me"}


def weak_password_reason(password: str) -> str | None:
    """Why `password` leaves the API effectively open, or None if it is set."""
    if not password:
        return "APP_PASSWORD is empty: the API (including settings) is open to anyone who can reach it"
    if password in _PLACEHOLDER_PASSWORDS:
        return "APP_PASSWORD is still the example placeholder; set a real one"
    return None


def require_auth(x_app_password: str | None = Header(default=None)) -> None:
    expected = get_settings().app_password
    if not expected:
        return
    if not hmac.compare_digest((x_app_password or "").encode(), expected.encode()):
        raise HTTPException(status_code=401, detail="unauthorized")
