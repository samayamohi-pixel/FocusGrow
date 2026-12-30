"""Distraction-recovery adaptive break-task generator and answer verifier."""

from __future__ import annotations

import logging
import math
from typing import Any

from app.database import utc_now_iso
from app.services.ai_client import AIUnavailableError, call_groq_chat, extract_json_payload
from app.validation import validate_ai_break_task

logger = logging.getLogger(__name__)


def get_difficulty_tier(minutes_elapsed: int) -> dict[str, Any]:
    """Map how early focus broke to a difficulty tier (earlier break = harder task)."""
    if minutes_elapsed <= 5:
        return {
            "tier": "hard",
            "label": "Hard",
            "score": 5,
            "broke_at": f"{minutes_elapsed} min",
            "guidance": (
                "The user broke focus very early (first 5 minutes). Give a cognitively "
                "demanding task (multi-step arithmetic, memory recall, lateral riddle, or "
                "reverse-typing) taking 90–180 seconds."
            ),
        }
    if minutes_elapsed <= 12:
        return {
            "tier": "medium_hard",
            "label": "Medium-Hard",
            "score": 4,
            "broke_at": f"{minutes_elapsed} min",
            "guidance": (
                "The user broke focus early (6–12 minutes). Give a moderately challenging "
                "task (7–8 letter anagram, analogy, percentage calc, or sentence retype) "
                "taking 60–90 seconds."
            ),
        }
    if minutes_elapsed <= 20:
        return {
            "tier": "medium",
            "label": "Medium",
            "score": 3,
            "broke_at": f"{minutes_elapsed} min",
            "guidance": (
                "The user broke focus mid-session (13–20 minutes). Give a moderate task "
                "(5–6 letter anagram, odd-one-out, or simple arithmetic) taking 45–75 seconds."
            ),
        }
    if minutes_elapsed <= 25:
        return {
            "tier": "easy_medium",
            "label": "Easy-Medium",
            "score": 2,
            "broke_at": f"{minutes_elapsed} min",
            "guidance": (
                "The user was nearly through the session (21–25 minutes). Give an easy task "
                "(simple riddle, 3-item sequence, 4-letter anagram, or true/false) taking 30–45 seconds."
            ),
        }
    return {
        "tier": "easy",
        "label": "Easy",
        "score": 1,
        "broke_at": f"{minutes_elapsed} min",
        "guidance": (
            "The user was almost done (26–29 minutes). Give a very easy re-entry task "
            "(micro-commitment sentence, single true/false, or 1-step arithmetic) taking 20–35 seconds."
        ),
    }


# Fixed memory_grid bug: sequence "8, 3, 7, 1, 5, 9, 2" now matches answer "8371592" (previously "8317592")
FALLBACK_TASKS: dict[str, dict[str, Any]] = {
    "hard": {
        "task_type": "memory_grid",
        "title": "Memory Grid Recall",
        "instruction": "Memorize this sequence: 8, 3, 7, 1, 5, 9, 2. Now type the digits back in order (no spaces).",
        "answer": "8371592",
        "verify_type": "exact_match",
        "time_limit_seconds": 120,
        "hint": "Chunk the numbers into pairs: 83 | 71 | 59 | 2",
    },
    "medium_hard": {
        "task_type": "anagram",
        "title": "Unscramble the Word",
        "instruction": "Unscramble this: F O C S U E D",
        "answer": "FOCUSED",
        "verify_type": "exact_match",
        "time_limit_seconds": 90,
        "hint": "It's something you're trying to be right now.",
    },
    "medium": {
        "task_type": "odd_one_out",
        "title": "Odd One Out",
        "instruction": "Which word doesn't belong? Apple, Mango, Carrot, Banana",
        "answer": "Carrot",
        "verify_type": "exact_match",
        "time_limit_seconds": 60,
        "hint": "Think about which category each belongs to.",
    },
    "easy_medium": {
        "task_type": "riddle",
        "title": "Quick Riddle",
        "instruction": "I have hands but cannot clap. What am I?",
        "answer": "clock",
        "verify_type": "contains",
        "time_limit_seconds": 45,
        "hint": "Think about something that tells time.",
    },
    "easy": {
        "task_type": "micro_commitment",
        "title": "Re-entry Commitment",
        "instruction": "Type this out: 'I will return to my task and work for the remaining time without stopping.'",
        "answer": None,
        "verify_type": "submitted",
        "time_limit_seconds": 30,
        "hint": None,
    },
}

BREAK_TASK_SYSTEM_PROMPT = """
You are a focus recovery assistant inside FocusGrow.
Generate ONE screen-completable re-engagement micro-task as a JSON object with EXACTLY these keys:
  - "task_type": "arithmetic" | "sequence" | "anagram" | "memory_recall" | "odd_one_out" | "analogy" | "fix_sentence" | "riddle" | "typing_accuracy" | "true_false" | "micro_commitment"
  - "title": short display title, max 5 words
  - "instruction": clear and unambiguous task instruction
  - "answer": objectively verifiable answer string (null for micro_commitment)
  - "verify_type": "exact_match" | "contains" | "numeric" | "submitted"
  - "time_limit_seconds": integer (20 to 180)
  - "hint": one-line hint string or null
Return ONLY valid JSON. No markdown, no code fences.
"""


def generate_break_task(minutes_elapsed: int, task_name: str = "your task") -> dict[str, Any]:
    """Generate a validated adaptive break task with static fallback."""
    clamped_mins = max(0, min(int(minutes_elapsed), 29))
    tier_info = get_difficulty_tier(clamped_mins)

    user_context = (
        f"The user was working on: '{task_name}'. "
        f"They broke focus at {clamped_mins} minutes into a 30-minute Pomodoro. "
        f"Difficulty tier: {tier_info['label']}. "
        f"Guidance: {tier_info['guidance']}"
    )

    try:
        raw = call_groq_chat(
            [
                {"role": "system", "content": BREAK_TASK_SYSTEM_PROMPT},
                {"role": "user", "content": user_context},
            ],
            temperature=0.6,
        )
        parsed = extract_json_payload(raw)
        task = validate_ai_break_task(parsed)
        source = "ai"
    except (AIUnavailableError, ValueError) as exc:
        logger.info("Using fallback break task: %s", exc)
        task = dict(FALLBACK_TASKS[tier_info["tier"]])
        source = "fallback"

    return {
        "feature": "focus_break_task",
        "timestamp": utc_now_iso(),
        "session_context": {
            "task_name": task_name,
            "minutes_elapsed": clamped_mins,
            "pomodoro_duration": 30,
            "broke_at_percent": round((clamped_mins / 30) * 100, 1),
        },
        "difficulty": {
            "tier": tier_info["tier"],
            "label": tier_info["label"],
            "score": tier_info["score"],
        },
        "break_task": task,
        "generation_source": source,
    }


def verify_answer(break_task: dict[str, Any], user_answer: str) -> dict[str, Any]:
    """Verify user_answer against a break_task dict safely and case-insensitively."""
    inner = break_task.get("break_task") if isinstance(break_task.get("break_task"), dict) else break_task
    verify_type = str(inner.get("verify_type", "")).strip().lower()
    correct_answer = inner.get("answer")
    answer_clean = str(user_answer or "").strip()
    answer_lower = answer_clean.lower()

    if not answer_clean:
        return {
            "passed": False,
            "message": "Please enter an answer to continue.",
            "verify_type": verify_type or "exact_match",
            "user_answer": "",
            "correct_answer": correct_answer,
        }

    if verify_type == "submitted":
        passed = len(answer_clean) >= 3
        msg = "Good. Now get back to it." if passed else "Please write a short response to continue."
    elif verify_type == "exact_match":
        if correct_answer is None:
            passed = False
            msg = "Task configuration missing an expected answer."
        else:
            norm_user = "".join(answer_lower.split())
            norm_expected = "".join(str(correct_answer).strip().lower().split())
            passed = norm_user == norm_expected
            msg = (
                "Correct. Focus mode re-engaged."
                if passed
                else f"Not quite. The answer was: {correct_answer}"
            )
    elif verify_type == "contains":
        if correct_answer is None:
            passed = False
            msg = "Task configuration missing an expected answer."
        else:
            expected_clean = str(correct_answer).strip().lower()
            passed = expected_clean in answer_lower
            msg = (
                "Correct. Focus mode re-engaged."
                if passed
                else f"Not quite. The answer was: {correct_answer}"
            )
    elif verify_type == "numeric":
        try:
            u_num = float(answer_clean)
            c_num = float(correct_answer)
            if not (math.isfinite(u_num) and math.isfinite(c_num)):
                raise ValueError("Non-finite number")
            passed = abs(u_num - c_num) < 0.01
            msg = (
                "Correct. Focus mode re-engaged."
                if passed
                else f"Not quite. The answer was: {correct_answer}"
            )
        except (TypeError, ValueError):
            passed = False
            msg = "Please enter a numeric answer."
    else:
        return {
            "passed": False,
            "message": "Unsupported verification type.",
            "verify_type": verify_type,
            "user_answer": answer_clean,
            "correct_answer": correct_answer,
        }

    return {
        "passed": passed,
        "message": msg,
        "verify_type": verify_type,
        "user_answer": answer_clean,
        "correct_answer": correct_answer,
    }
