"""Physical/real-world task nudge service with strict progress bounds."""

from __future__ import annotations

import random
from typing import Any

from app.constants import ALLOWED_PHYSICAL_TASK_TYPES
from app.database import utc_now_iso
from prompts.physical_prompt import DEFAULT_NUDGES


def get_task_stage(progress: float) -> str:
    """Map normalized progress in [0.0, 1.0] to a behavioral coaching stage."""
    if progress <= 0.05:
        return "start"
    if progress < 0.7:
        return "mid"
    return "end"


def generate_physical_nudge(task_type: str, progress: float = 0.0) -> dict[str, Any]:
    """Return a contextual nudge for a physical task at the given progress [0.0, 1.0]."""
    normalized_type = str(task_type or "general").strip().lower()
    if normalized_type not in ALLOWED_PHYSICAL_TASK_TYPES or normalized_type not in DEFAULT_NUDGES:
        normalized_type = "general"

    clamped = max(0.0, min(1.0, float(progress)))
    stage = get_task_stage(clamped)
    messages = DEFAULT_NUDGES[normalized_type].get(stage) or DEFAULT_NUDGES["general"]["start"]
    return {
        "task_type": normalized_type,
        "stage": stage,
        "progress": round(clamped, 3),
        "timestamp": utc_now_iso(),
        "nudge": random.choice(messages),
    }


def timed_nudge(task_type: str, minutes_elapsed: float, total_minutes: float) -> dict[str, Any]:
    """Compute progress from elapsed/total minutes (preventing division by zero)."""
    if total_minutes <= 0:
        raise ValueError("total_minutes must be greater than zero")
    if minutes_elapsed < 0:
        raise ValueError("minutes_elapsed cannot be negative")
    progress = min(minutes_elapsed / total_minutes, 1.0)
    return generate_physical_nudge(task_type, progress)
