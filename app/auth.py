"""Signed user session tokens so API endpoints never trust arbitrary client user_id."""

from __future__ import annotations

from flask import Request, current_app, jsonify, request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from app.database import get_user

TOKEN_SALT = "focusgrow-user-session-v1"


def _serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt=TOKEN_SALT)


def issue_user_token(user_id: int) -> str:
    """Create a signed token bound to user_id."""
    return _serializer().dumps({"uid": int(user_id)})


def extract_token(req: Request) -> str | None:
    """Extract bearer token from Authorization header or X-User-Token header."""
    auth_header = req.headers.get("Authorization", "").strip()
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
        if token:
            return token
    alt = req.headers.get("X-User-Token", "").strip()
    return alt or None


def get_authenticated_user_id() -> int | None:
    """Verify the request's signed session token and confirm the user still exists."""
    token = extract_token(request)
    if not token:
        return None
    try:
        payload = _serializer().loads(
            token, max_age=int(current_app.config.get("SESSION_TOKEN_MAX_AGE", 2592000))
        )
        uid = int(payload["uid"])
    except (BadSignature, SignatureExpired, KeyError, TypeError, ValueError):
        return None
    return uid if get_user(uid) is not None else None


def require_user() -> tuple[int | None, tuple | None]:
    """Return (user_id, None) when authenticated, or (None, (response, 401)) otherwise."""
    uid = get_authenticated_user_id()
    if uid is None:
        return None, (
            jsonify({"error": "Authentication required. Create a user session first."}),
            401,
        )
    return uid, None
