"""AI reflection-analysis service with validation and deterministic fallback."""

from __future__ import annotations

import logging
import re
from typing import Any

from app.services.ai_client import AIUnavailableError, call_groq_chat, extract_json_payload
from app.validation import validate_ai_reflection

logger = logging.getLogger(__name__)

REFLECTION_SYSTEM_PROMPT = """
You are a mindful growth coach inside an app called FocusGrow.
The user shares a raw personal reflection — something they noticed, felt, or learned today.

Your job is to analyse it and return a JSON array of insights.

For EACH insight return an object with EXACTLY these keys:
  - "insight"   : rewritten as a clear first-person learning sentence,
                  starts with "I learned" or "I realised", max 20 words
  - "category"  : one of these ONLY: "Social" | "Physical" | "Emotional" | "Mental" | "Spiritual"
  - "intensity" : integer 1 to 5
  - "nudge"     : one short motivational sentence, max 12 words

STRICT RULES:
  - Return ONLY a valid JSON array. No explanation, no markdown, no code fences.
  - Never repeat the same category twice in one response.
"""


def _detect_category(text: str) -> str:
    lower = text.lower()
    if re.search(r"friend|talk|meet|social|family|connect|team", lower):
        return "Social"
    if re.search(r"workout|run|walk|gym|exercise|sleep|eat|body|health|tired", lower):
        return "Physical"
    if re.search(r"feel|emotion|sad|happy|anxious|joy|love|fear|mood|stress", lower):
        return "Emotional"
    if re.search(r"meditat|peace|soul|purpose|meaning|gratitude|mindful", lower):
        return "Spiritual"
    return "Mental"


def _fallback_reflection(user_input: str) -> list[dict[str, Any]]:
    snippet = user_input.strip()[:180]
    cat = _detect_category(snippet)
    return [
        {
            "insight": f"I realised: {snippet}" if not snippet.lower().startswith("i ") else snippet,
            "category": cat,
            "intensity": 3,
            "nudge": "Keep reflecting daily to spot patterns in your focus.",
        }
    ]


def generate_reflection(user_input: str) -> tuple[list[dict[str, Any]], str]:
    """Analyse reflection text into validated insights. Returns (insights, source)."""
    try:
        raw = call_groq_chat(
            [
                {"role": "system", "content": REFLECTION_SYSTEM_PROMPT},
                {"role": "user", "content": user_input},
            ],
            temperature=0.4,
        )
        parsed = extract_json_payload(raw)
        return validate_ai_reflection(parsed), "ai"
    except (AIUnavailableError, ValueError) as exc:
        logger.info("Using fallback reflection analysis: %s", exc)
        return _fallback_reflection(user_input), "fallback"
