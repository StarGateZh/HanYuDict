from __future__ import annotations

import hashlib
import hmac
import time
from urllib.parse import quote, unquote

from fastapi import Request, Response

from app.config import APP_PASSWORD, SESSION_SECRET

COOKIE_NAME = "hanyudict_session"
SESSION_TTL_SECONDS = 60 * 60 * 24 * 14  # 14 days


def is_auth_enabled() -> bool:
    return len(APP_PASSWORD) > 0


def verify_password(candidate: str) -> bool:
    if not is_auth_enabled():
        return True
    return hmac.compare_digest(candidate.encode("utf-8"), APP_PASSWORD.encode("utf-8"))


def _sign_payload(payload: str) -> str:
    secret = f"{APP_PASSWORD}::{SESSION_SECRET}".encode("utf-8")
    return hmac.new(secret, payload.encode("utf-8"), hashlib.sha256).hexdigest()


def set_session_cookie(response: Response, request: Request) -> None:
    exp = int(time.time()) + SESSION_TTL_SECONDS
    payload = str(exp)
    token = f"{payload}.{_sign_payload(payload)}"
    is_https = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
    response.set_cookie(
        key=COOKIE_NAME,
        value=quote(token, safe=""),
        max_age=SESSION_TTL_SECONDS,
        path="/",
        httponly=True,
        samesite="lax",
        secure=is_https,
    )


def clear_session_cookie(response: Response, request: Request) -> None:
    is_https = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
    response.delete_cookie(
        key=COOKIE_NAME,
        path="/",
        httponly=True,
        samesite="lax",
        secure=is_https,
    )


def verify_session_request(request: Request) -> bool:
    if not is_auth_enabled():
        return True
    raw_token = request.cookies.get(COOKIE_NAME)
    if not raw_token:
        return False
    token = unquote(raw_token)
    if "." not in token:
        return False
    payload, sig = token.split(".", 1)
    try:
        exp = int(payload)
    except ValueError:
        return False
    if exp < int(time.time()):
        return False
    expected = _sign_payload(payload)
    return hmac.compare_digest(sig, expected)
