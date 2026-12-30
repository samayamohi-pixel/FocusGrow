"""AI Pomodoro notification service with validation and fallback templates."""

from __future__ import annotations

import logging

from app.services.ai_client import AIUnavailableError, call_groq_chat, extract_json_payload
from app.validation import validate_ai_notification
from prompts.static_prompt import STATIC_NOTIFICATION_PROMPT

logger = logging.getLogger(__name__)


def _fallback_notifications(task_name: str, event: str) -> dict[str, str]:
    short = " ".join(task_name.strip().split()[:4]) or "your task"
    if event == "session_end":
        return {
            "half_time": f"Great momentum on {short}!",
            "30_min": f"Wrapping up {short} smoothly.",
            "10_min": f"Final push on {short}!",
        }
    return {
        "half_time": f"Halfway through {short} — keep steady 🌿",
        "30_min": f"Stay focused on {short} — 30 min left.",
        "10_min": f"Final 10 min on {short} — finish strong!",
    }


def generate_notification(
    task_name: str,
    event: str = "session_start",
    priority: str = "High",
    quadrant: str = "Do First",
    time_est: str = "30 min",
) -> tuple[dict[str, str], str]:
    """Generate Pomodoro focus notifications. Returns (notification_dict, source)."""
    prompt = STATIC_NOTIFICATION_PROMPT.format(
        task=task_name,
        priority=priority,
        quadrant=quadrant,
        time_est=time_est,
    )
    try:
        raw = call_groq_chat([{"role": "user", "content": prompt}], temperature=0.5)
        parsed = extract_json_payload(raw)
        return validate_ai_notification(parsed), "ai"
    except (AIUnavailableError, ValueError) as exc:
        logger.info("Using fallback notifications: %s", exc)
        return _fallback_notifications(task_name, event), "fallback"
