from flask import Blueprint, request, jsonify


from features4_physical_nudges import generate_physical_nudge, timed_nudge

physical_bp = Blueprint("physical", __name__)

VALID_TASK_TYPES = {"fitness", "errands", "study", "work", "general"}


# ── 1. NUDGE BY PROGRESS (0.0 to 1.0) ────────────────────────────────────────
@physical_bp.route("/nudge", methods=["POST"])
def nudge_by_progress():
    """
    Returns a contextual nudge based on task type and progress.

    Body: {
        "task_type": "fitness",   ← fitness | errands | study | work | general
        "progress": 0.45          ← 0.0 (start) to 1.0 (done)
    }
    """
    data = request.get_json()

    task_type = data.get("task_type", "general").strip().lower()
    if task_type not in VALID_TASK_TYPES:
        task_type = "general"   # silently fall back, no error

    try:
        progress = float(data.get("progress", 0.0))
        progress = max(0.0, min(1.0, progress))   # clamp to [0, 1]
    except (TypeError, ValueError):
        return jsonify({"error": "'progress' must be a number between 0.0 and 1.0"}), 400

    try:
        result = generate_physical_nudge(task_type, progress)
        return jsonify(result), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── 2. NUDGE BY TIME ELAPSED ──────────────────────────────────────────────────
@physical_bp.route("/nudge/timed", methods=["POST"])
def nudge_by_time():
    """
    Calculates progress from elapsed/total time, then returns a nudge.
    Useful when the frontend tracks a timer rather than a 0–1 value.

    Body: {
        "task_type": "study",
        "minutes_elapsed": 20,
        "total_minutes": 45
    }
    """
    data = request.get_json()

    task_type = data.get("task_type", "general").strip().lower()

    try:
        minutes_elapsed = int(data.get("minutes_elapsed", 0))
        total_minutes   = int(data.get("total_minutes", 1))
        if total_minutes <= 0:
            raise ValueError
    except (TypeError, ValueError):
        return jsonify({"error": "'minutes_elapsed' and 'total_minutes' must be positive integers"}), 400

    try:
        result = timed_nudge(task_type, minutes_elapsed, total_minutes)
        return jsonify(result), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500