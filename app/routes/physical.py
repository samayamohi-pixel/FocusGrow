"""Physical-task nudge endpoints."""

from __future__ import annotations

import math

from flask import Blueprint, jsonify

from app.constants import ALLOWED_PHYSICAL_TASK_TYPES
from app.services.physical_service import generate_physical_nudge, timed_nudge
from app.validation import clean_int, clean_str, get_json_body, json_error

physical_bp = Blueprint("physical", __name__)


@physical_bp.route("/nudge", methods=["POST"])
def nudge_by_progress():
    """Return a contextual nudge for progress strictly in [0.0, 1.0]."""
    data = get_json_body(required=True)
    task_type = clean_str(data.get("task_type"), "task_type", 30, default="general").lower()
    if task_type not in ALLOWED_PHYSICAL_TASK_TYPES:
        task_type = "general"

    raw_progress = data.get("progress", 0.0)
    if isinstance(raw_progress, bool):
        return json_error("'progress' must be a number between 0.0 and 1.0", 400)
    try:
        progress = float(raw_progress)
    except (TypeError, ValueError):
        return json_error("'progress' must be a number between 0.0 and 1.0", 400)
    if not math.isfinite(progress) or progress < 0.0 or progress > 1.0:
        return json_error("'progress' must be between 0.0 and 1.0", 400)

    return jsonify(generate_physical_nudge(task_type, progress)), 200


@physical_bp.route("/nudge/timed", methods=["POST"])
def nudge_by_time():
    """Compute progress from elapsed and total minutes (> 0) and return a nudge."""
    data = get_json_body(required=True)
    task_type = clean_str(data.get("task_type"), "task_type", 30, default="general").lower()
    if task_type not in ALLOWED_PHYSICAL_TASK_TYPES:
        task_type = "general"

    minutes_elapsed = clean_int(data.get("minutes_elapsed", 0), "minutes_elapsed", 0, 1440)
    total_minutes = clean_int(data.get("total_minutes"), "total_minutes", 1, 1440, required=True)
    return jsonify(timed_nudge(task_type, minutes_elapsed, total_minutes)), 200
