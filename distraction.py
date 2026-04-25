from flask import Blueprint, request, jsonify
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

from features5_distraction import generate_break_task, verify_answer
from database import log_distraction

distraction_bp = Blueprint("distraction", __name__)


# ── 1. GENERATE BREAK TASK ────────────────────────────────────────────────────
@distraction_bp.route("/break-task", methods=["POST"])
def get_break_task():
    """
    Called when user breaks a Pomodoro session early.

    Body: {
        "minutes_elapsed": 10,
        "task_name": "Study for exam",
        "user_id": 1,          ← optional, for DB logging
        "task_id": 3           ← optional, for DB logging
    }
    """
    data = request.get_json()

    try:
        minutes_elapsed = int(data.get("minutes_elapsed", 10))
    except (TypeError, ValueError):
        return jsonify({"error": "'minutes_elapsed' must be an integer"}), 400

    task_name = data.get("task_name", "your task").strip()

    # optional — log distraction event to DB
    user_id = data.get("user_id")
    task_id = data.get("task_id")
    if user_id and task_id:
        try:
            log_distraction(
                user_id=user_id,
                task_id=task_id,
                app_name=data.get("app_name", "unknown"),
                challenge_completed=False   # not yet — updated after verify
            )
        except Exception:
            pass   # don't fail the whole request if logging fails

    try:
        result = generate_break_task(
            minutes_elapsed=minutes_elapsed,
            task_name=task_name
        )
        return jsonify(result), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── 2. VERIFY USER ANSWER ─────────────────────────────────────────────────────
@distraction_bp.route("/verify", methods=["POST"])
def verify_break_answer():
    """
    Verifies the user's answer to the break task.
    Frontend should pass back the full break_task object it received.

    Body: {
        "break_task": { ...full object from /break-task... },
        "user_answer": "FOCUSED",
        "user_id": 1,     ← optional, updates DB log on pass
        "task_id": 3      ← optional
    }
    """
    data = request.get_json()

    break_task = data.get("break_task")
    user_answer = data.get("user_answer", "").strip()

    if not break_task:
        return jsonify({"error": "'break_task' object is required"}), 400
    if not user_answer:
        return jsonify({"error": "'user_answer' is required"}), 400

    try:
        result = verify_answer(break_task, user_answer)

        # if passed, update the distraction log in DB
        if result["passed"]:
            user_id = data.get("user_id")
            task_id = data.get("task_id")
            if user_id and task_id:
                try:
                    from database import get_db
                    db = get_db()
                    db.execute(
                        """UPDATE distraction_events
                           SET challenge_completed = 1
                           WHERE user_id = ? AND task_id = ?
                           ORDER BY timestamp DESC LIMIT 1""",
                        (user_id, task_id)
                    )
                    db.commit()
                except Exception:
                    pass

        return jsonify(result), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500