from flask import Blueprint, request, jsonify
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

from features3_static_notifications import generate_notification

notifications_bp = Blueprint("notifications", __name__)


# ── 1. GENERATE NOTIFICATION FOR A TASK EVENT ─────────────────────────────────
@notifications_bp.route("/generate", methods=["POST"])
def generate_notification_route():
    """
    Generates a Pomodoro-style AI notification for a task.

    Body: {
        "task_name": "Study for exam",
        "event": "session_start",       ← optional, default: session_start
        "priority": "High",             ← optional, default: High
        "quadrant": "Do First",         ← optional, default: Do First
        "time_est": "30 min"            ← optional, default: 30 min
    }
    """
    data = request.get_json()

    task_name = data.get("task_name", "").strip()
    if not task_name:
        return jsonify({"error": "'task_name' is required"}), 400

    VALID_EVENTS = {"session_start", "mid_session", "ten_min_warning", "session_end"}
    event = data.get("event", "session_start")
    if event not in VALID_EVENTS:
        return jsonify({"error": f"'event' must be one of {VALID_EVENTS}"}), 400

    try:
        notification = generate_notification(
            task_name = task_name,
            event     = event,
            priority  = data.get("priority", "High"),
            quadrant  = data.get("quadrant", "Do First"),
            time_est  = data.get("time_est", "30 min")
        )
        return jsonify({"notification": notification}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── 2. QUICK SHORTCUT — SESSION START ─────────────────────────────────────────
@notifications_bp.route("/start", methods=["POST"])
def session_start_notification():
    """
    Shortcut for the most common case: Pomodoro session just started.

    Body: { "task_name": "Study for exam", "priority": "High",
            "quadrant": "Do First", "time_est": "25 min" }
    """
    data = request.get_json()
    task_name = data.get("task_name", "").strip()
    if not task_name:
        return jsonify({"error": "'task_name' is required"}), 400

    try:
        notification = generate_notification(
            task_name = task_name,
            event     = "session_start",
            priority  = data.get("priority", "High"),
            quadrant  = data.get("quadrant", "Do First"),
            time_est  = data.get("time_est", "25 min")
        )
        return jsonify({"notification": notification}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500