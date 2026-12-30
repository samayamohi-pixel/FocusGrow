"""AI task-conversion service with schema validation and deterministic fallback."""

from __future__ import annotations

import logging
import re
from typing import Any

from app.services.ai_client import AIUnavailableError, call_groq_chat, extract_json_payload
from app.validation import validate_ai_tasks

logger = logging.getLogger(__name__)

TASK_SYSTEM_PROMPT = """
You are a productivity assistant inside an app called FocusGrow.
The user gives you a messy brain-dump of things on their mind.

Convert it into a structured JSON task list.

For EACH task return an object with EXACTLY these keys:
  - "task"      : clean action title, starts with a verb, max 6 words
  - "priority"  : "High" | "Medium" | "Low"
  - "time_est"  : realistic estimate e.g. "30 min"
  - "quadrant"  : one of these four ONLY:
                    "Do First"   (Urgent + Important)
                    "Schedule"   (Not Urgent + Important)
                    "Delegate"   (Urgent + Not Important)
                    "Eliminate"  (Not Urgent + Not Important)
  - "type"      : "static" or "physical"
  - "reason"    : one sentence why you chose that quadrant, max 12 words

STRICT RULES:
  - Return ONLY a valid JSON array. No explanation, no markdown, no code fences.
  - If input has duplicates, merge them into one task.
  - If something is vague, make a sensible assumption.
  - Give the time_est in multiples of 30 min.
"""

_PHYSICAL_KEYWORDS = (
    "walk", "run", "gym", "workout", "exercise", "jog", "yoga",
    "swim", "sport", "clean", "cook", "grocery", "errand", "stretch",
)
_URGENT_KEYWORDS = ("urgent", "today", "now", "deadline", "asap", "exam", "tomorrow", "due")


def _fallback_tasks(user_input: str) -> list[dict[str, Any]]:
    parts = [p.strip() for p in re.split(r"[,;\n]+|\band\b", user_input, flags=re.IGNORECASE) if p.strip()]
    if not parts:
        parts = [user_input.strip()[:80]]

    tasks: list[dict[str, Any]] = []
    for raw in parts[:6]:
        lower = raw.lower()
        is_physical = any(kw in lower for kw in _PHYSICAL_KEYWORDS)
        is_urgent = any(kw in lower for kw in _URGENT_KEYWORDS)
        title = raw[:80].strip().capitalize()
        tasks.append(
            {
                "task": title,
                "priority": "High" if is_urgent else "Medium",
                "time_est": "30 min",
                "estimated_mins": 30,
                "quadrant": "Do First" if is_urgent else "Schedule",
                "type": "physical" if is_physical else "static",
                "reason": "Rule-based fallback while AI is unavailable.",
            }
        )
    return tasks


def generate_tasks(user_input: str) -> tuple[list[dict[str, Any]], str]:
    """Convert raw text into validated tasks. Returns (tasks, generation_source)."""
    try:
        raw = call_groq_chat(
            [
                {"role": "system", "content": TASK_SYSTEM_PROMPT},
                {"role": "user", "content": user_input},
            ],
            temperature=0.3,
        )
        parsed = extract_json_payload(raw)
        return validate_ai_tasks(parsed), "ai"
    except (AIUnavailableError, ValueError) as exc:
        logger.info("Using fallback task parser: %s", exc)
        return _fallback_tasks(user_input), "fallback"
