"""Central input validation and AI-output schema validation."""

from __future__ import annotations

import re
from datetime import date as date_cls
from typing import Any

from flask import jsonify, request

from app.constants import (
    ALLOWED_BREAK_TASK_TYPES,
    ALLOWED_INPUT_METHODS,
    ALLOWED_PRIORITIES,
    ALLOWED_QUADRANTS,
    ALLOWED_REFLECTION_CATEGORIES,
    ALLOWED_TASK_TYPES,
    ALLOWED_VERIFY_TYPES,
    MAX_BREAK_TIME_LIMIT_SECS,
    MAX_ESTIMATED_MINS,
    MIN_BREAK_TIME_LIMIT_SECS,
)

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class ValidationError(ValueError):
    """Raised when incoming request data fails validation."""


def get_json_body(required: bool = True) -> dict[str, Any]:
    """Parse JSON body strictly as a dict; raise ValidationError otherwise."""
    data = request.get_json(silent=True)
    if data is None:
        if required:
            raise ValidationError("Request body must be valid JSON")
        return {}
    if not isinstance(data, dict):
        raise ValidationError("Request body must be a JSON object")
    return data


def clean_str(
    value: Any,
    field: str,
    max_len: int,
    required: bool = False,
    default: str = "",
) -> str:
    """Validate and strip a string field with an enforced maximum length."""
    if value is None:
        if required:
            raise ValidationError(f"'{field}' is required")
        return default
    if not isinstance(value, str):
        raise ValidationError(f"'{field}' must be a string")
    text = value.strip()
    if required and not text:
        raise ValidationError(f"'{field}' cannot be empty")
    if len(text) > max_len:
        raise ValidationError(f"'{field}' must be at most {max_len} characters")
    return text


def clean_int(
    value: Any,
    field: str,
    min_val: int,
    max_val: int,
    default: int | None = None,
    required: bool = False,
) -> int:
    """Validate an integer field within [min_val, max_val]."""
    if value is None or value == "":
        if required:
            raise ValidationError(f"'{field}' is required")
        if default is not None:
            return default
        raise ValidationError(f"'{field}' must be an integer")
    if isinstance(value, bool):
        raise ValidationError(f"'{field}' must be an integer")
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        raise ValidationError(f"'{field}' must be an integer")
    if parsed < min_val or parsed > max_val:
        raise ValidationError(f"'{field}' must be between {min_val} and {max_val}")
    return parsed


def clean_date(value: Any, field: str = "date") -> str:
    """Validate YYYY-MM-DD calendar date string."""
    text = clean_str(value, field, max_len=10, required=True)
    if not DATE_RE.match(text):
        raise ValidationError(f"'{field}' must be in YYYY-MM-DD format")
    try:
        date_cls.fromisoformat(text)
    except ValueError:
        raise ValidationError(f"'{field}' is not a valid calendar date")
    return text


def parse_time_estimate_mins(time_est: Any) -> int:
    """Convert strings like '30 min' or '1.5 hr' into safe bounded integer minutes."""
    if isinstance(time_est, (int, float)) and not isinstance(time_est, bool):
        return max(5, min(MAX_ESTIMATED_MINS, int(time_est)))
    raw = str(time_est or "").strip().lower()
    match = re.search(r"[\d.]+", raw)
    if not match:
        return 30
    try:
        num = float(match.group())
    except ValueError:
        return 30
    mins = int(num * 60) if ("hr" in raw or "hour" in raw) else int(num)
    return max(5, min(MAX_ESTIMATED_MINS, mins))


def json_error(message: str, status: int = 400):
    """Return a consistent JSON error tuple."""
    return jsonify({"error": message}), status


# ── AI OUTPUT VALIDATORS ──────────────────────────────────────────────────────

def validate_ai_tasks(raw: Any) -> list[dict[str, Any]]:
    """Validate and normalize AI-generated task list."""
    if not isinstance(raw, list) or len(raw) == 0:
        raise ValueError("AI task output must be a non-empty list")

    cleaned: list[dict[str, Any]] = []
    for item in raw[:12]:
        if not isinstance(item, dict):
            continue
        title = str(item.get("task", "")).strip()[:120]
        if not title:
            continue
        priority = str(item.get("priority", "Medium")).strip().title()
        if priority not in ALLOWED_PRIORITIES:
            priority = "Medium"
        quadrant = str(item.get("quadrant", "Schedule")).strip()
        if quadrant not in ALLOWED_QUADRANTS:
            quadrant = "Schedule"
        task_type = str(item.get("type", "static")).strip().lower()
        if task_type not in ALLOWED_TASK_TYPES:
            task_type = "static"
        mins = parse_time_estimate_mins(item.get("time_est", "30 min"))
        reason = str(item.get("reason", "")).strip()[:200]
        cleaned.append(
            {
                "task": title,
                "priority": priority,
                "time_est": f"{mins} min",
                "estimated_mins": mins,
                "quadrant": quadrant,
                "type": task_type,
                "reason": reason,
            }
        )
    if not cleaned:
        raise ValueError("AI returned no valid tasks")
    return cleaned


def validate_ai_reflection(raw: Any) -> list[dict[str, Any]]:
    """Validate and normalize AI-generated reflection insights."""
    if not isinstance(raw, list) or len(raw) == 0:
        raise ValueError("AI reflection output must be a non-empty list")

    seen_categories: set[str] = set()
    cleaned: list[dict[str, Any]] = []
    for item in raw[:5]:
        if not isinstance(item, dict):
            continue
        insight = str(item.get("insight", "")).strip()[:240]
        if not insight:
            continue
        category = str(item.get("category", "Mental")).strip().title()
        if category not in ALLOWED_REFLECTION_CATEGORIES:
            category = "Mental"
        if category in seen_categories:
            continue
        seen_categories.add(category)
        try:
            intensity = int(item.get("intensity", 3))
        except (TypeError, ValueError):
            intensity = 3
        intensity = max(1, min(5, intensity))
        nudge = str(item.get("nudge", "Keep building on this awareness.")).strip()[:160]
        cleaned.append(
            {
                "insight": insight,
                "category": category,
                "intensity": intensity,
                "nudge": nudge,
            }
        )
    if not cleaned:
        raise ValueError("AI returned no valid reflection insights")
    return cleaned


def validate_ai_notification(raw: Any) -> dict[str, str]:
    """Validate AI-generated notification messages with word-limit clipping."""
    if not isinstance(raw, dict):
        raise ValueError("AI notification output must be a dict")
    required_keys = ("half_time", "30_min", "10_min")
    cleaned: dict[str, str] = {}
    for key in required_keys:
        val = raw.get(key)
        if not isinstance(val, str) or not val.strip():
            raise ValueError(f"Missing notification key: {key}")
        words = val.strip().split()
        cleaned[key] = " ".join(words[:12])
    return cleaned


def validate_ai_break_task(raw: Any) -> dict[str, Any]:
    """Validate AI-generated distraction recovery task."""
    if not isinstance(raw, dict):
        raise ValueError("AI break task output must be a dict")
    task_type = str(raw.get("task_type", "")).strip().lower()
    if task_type not in ALLOWED_BREAK_TASK_TYPES:
        raise ValueError(f"Unsupported break task_type: {task_type}")
    verify_type = str(raw.get("verify_type", "")).strip().lower()
    if verify_type not in ALLOWED_VERIFY_TYPES:
        raise ValueError(f"Unsupported verify_type: {verify_type}")
    title = str(raw.get("title", "")).strip()[:80]
    instruction = str(raw.get("instruction", "")).strip()[:300]
    if not title or not instruction:
        raise ValueError("Break task missing title or instruction")

    answer = raw.get("answer")
    if verify_type != "submitted" and (answer is None or str(answer).strip() == ""):
        raise ValueError("Verifiable break task must include a non-empty answer")
    if answer is not None:
        answer = str(answer).strip()[:120]

    try:
        limit_secs = int(raw.get("time_limit_seconds", 60))
    except (TypeError, ValueError):
        limit_secs = 60
    limit_secs = max(MIN_BREAK_TIME_LIMIT_SECS, min(MAX_BREAK_TIME_LIMIT_SECS, limit_secs))
    hint = raw.get("hint")
    hint_str = str(hint).strip()[:160] if isinstance(hint, str) and hint.strip() else None

    return {
        "task_type": task_type,
        "title": title,
        "instruction": instruction,
        "answer": answer if verify_type != "submitted" else None,
        "verify_type": verify_type,
        "time_limit_seconds": limit_secs,
        "hint": hint_str,
    }


def validate_input_method(value: Any) -> str:
    """Validate task input_method enum."""
    method = clean_str(value, "input_method", max_len=20, default="manual").lower()
    return method if method in ALLOWED_INPUT_METHODS else "manual"
