"""Reusable lazy Groq AI client with timeouts, safe JSON parsing, and graceful degradation."""

from __future__ import annotations

import json
import logging
import math
import os
import re
from typing import Any

from flask import current_app, has_app_context

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "llama-3.1-8b-instant"


class AIUnavailableError(RuntimeError):
    """Raised when Groq is not configured or fails to return a valid response."""


def _get_setting(key: str, default: str = "") -> str:
    if has_app_context():
        val = current_app.config.get(key)
        if val is not None:
            return str(val).strip()
    return os.getenv(key, default).strip()


def is_groq_configured() -> bool:
    """Return True if a non-placeholder GROQ_API_KEY is configured."""
    key = _get_setting("GROQ_API_KEY")
    return bool(key and len(key) > 10 and "your_groq_api_key" not in key.lower())


def get_model_name() -> str:
    """Return configured Groq model name."""
    return _get_setting("GROQ_MODEL", DEFAULT_MODEL) or DEFAULT_MODEL


def get_timeout_seconds() -> float:
    """Return configured Groq request timeout bounded safely to [1.0, 60.0]."""
    raw = _get_setting("GROQ_TIMEOUT_SECONDS", "12")
    try:
        val = float(raw)
        if not math.isfinite(val):
            return 12.0
        return max(1.0, min(60.0, val))
    except ValueError:
        return 12.0


def create_groq_client():
    """Lazily instantiate a Groq client with request timeout; never crashes at import time."""
    if not is_groq_configured():
        raise AIUnavailableError("GROQ_API_KEY is not configured")
    from groq import Groq  # lazy import so startup succeeds cleanly even without API key

    return Groq(
        api_key=_get_setting("GROQ_API_KEY"),
        timeout=get_timeout_seconds(),
    )


def call_groq_chat(
    messages: list[dict[str, str]],
    temperature: float = 0.4,
    model: str | None = None,
) -> str:
    """Send chat completion request to Groq and return trimmed text content.

    Never leaks raw API errors, headers, or API keys to callers or logs.
    """
    client = create_groq_client()
    chosen_model = model or get_model_name()
    try:
        response = client.chat.completions.create(
            model=chosen_model,
            temperature=temperature,
            messages=messages,
        )
    except Exception as exc:
        exc_type = type(exc).__name__
        status_code = getattr(exc, "status_code", None)
        if status_code == 401 or "auth" in exc_type.lower():
            logger.warning("Groq API authentication error (model=%s, type=%s)", chosen_model, exc_type)
        elif status_code == 429 or "ratelimit" in exc_type.lower():
            logger.warning("Groq API rate limit hit (model=%s, type=%s)", chosen_model, exc_type)
        elif "timeout" in exc_type.lower():
            logger.warning("Groq API timeout (model=%s, type=%s)", chosen_model, exc_type)
        else:
            logger.warning(
                "Groq API call failed (model=%s, type=%s, status=%s)",
                chosen_model,
                exc_type,
                status_code,
            )
        raise AIUnavailableError("AI service temporarily unavailable") from exc

    choices = getattr(response, "choices", None) or []
    if not choices:
        raise AIUnavailableError("AI service returned empty choices")
    message = getattr(choices[0], "message", None)
    content = getattr(message, "content", None)
    if not isinstance(content, str) or not content.strip():
        raise AIUnavailableError("AI service returned empty response")
    return content.strip()


def extract_json_payload(raw_text: str) -> Any:
    """Safely parse JSON from model output, stripping markdown code fences if present."""
    text = (raw_text or "").strip()
    if not text:
        raise ValueError("Empty JSON response")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        cleaned = re.sub(r"```(?:json)?|```", "", text).strip()
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            match = re.search(r"(\[.*\]|\{.*\})", cleaned, flags=re.DOTALL)
            if not match:
                raise
            return json.loads(match.group(1))
