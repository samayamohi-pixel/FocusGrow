"""Task, user, and streak endpoints with strict ownership authorization."""

from __future__ import annotations

from flask import Blueprint, jsonify, request

from app.auth import issue_user_token, require_user
from app.constants import (
    ALLOWED_QUADRANTS,
    ALLOWED_TASK_STATUSES,
    ALLOWED_TASK_TYPES,
    DEFAULT_HP_PENALTY,
    DEFAULT_XP_REWARD,
    MAX_ACTUAL_MINS,
    MAX_AGE,
    MAX_AI_INPUT_LEN,
    MAX_ESTIMATED_MINS,
    MAX_GOALS_LEN,
    MAX_TASK_DETAILS_LEN,
    MAX_TASK_TITLE_LEN,
    MAX_USER_NAME_LEN,
)
from app.database import (
    complete_task,
    create_task,
    create_user,
    get_all_reflections,
    get_tasks_for_user,
    get_user,
    skip_task,
    update_streak,
)
from app.services.tasks_service import generate_tasks
from app.validation import (
    clean_date,
    clean_int,
    clean_str,
    get_json_body,
    json_error,
    parse_time_estimate_mins,
    validate_input_method,
)

tasks_bp = Blueprint("tasks", __name__)


@tasks_bp.route("/create-user", methods=["POST"])
def create_user_route():
    """Create a user profile and issue a signed session token."""
    data = get_json_body(required=True)
    name = clean_str(data.get("name"), "name", MAX_USER_NAME_LEN, required=True)
    age = clean_int(data.get("age"), "age", 5, MAX_AGE, default=None) if data.get("age") not in (None, "") else None
    goals = clean_str(data.get("goals"), "goals", MAX_GOALS_LEN, default="")

    user_id = create_user(name, age, goals)
    token = issue_user_token(user_id)
    user = get_user(user_id)
    return (
        jsonify(
            {
                "user_id": user_id,
                "token": token,
                "user": user,
                "message": "User created!",
            }
        ),
        201,
    )


@tasks_bp.route("/logout", methods=["POST"])
def logout_route():
    """Acknowledge client-side logout.

    Stateless signed tokens cannot be revoked server-side without a persistent token store;
    the client clears its stored token upon receiving this response.
    """
    return jsonify({"message": "Logged out. Please clear the client session token."}), 200


@tasks_bp.route("/get-user", methods=["GET"])
def get_user_route():
    """Return the authenticated user's profile, streak challenge, and reflections."""
    uid, err = require_user()
    if err:
        return err

    requested_id = request.args.get("user_id")
    if requested_id is not None:
        try:
            if int(requested_id) != uid:
                return json_error("Forbidden: cannot access another user's profile", 403)
        except ValueError:
            return json_error("'user_id' must be an integer", 400)

    user = get_user(uid)
    if not user:
        return json_error("User not found", 404)

    reflections = get_all_reflections(uid)
    tasks = get_tasks_for_user(uid)
    completed_tasks_count = sum(1 for t in tasks if t.get("status") == "completed")
    learnings = [
        {
            "text": r["key_learnings"],
            "category": r["chakra_category"],
            "date": r["date"],
            "nudge": "",
        }
        for r in reflections
    ]
    return (
        jsonify(
            {
                "user": user,
                "tasks": tasks,
                "completed_tasks_count": completed_tasks_count,
                "challenge": {
                    "day": max(1, int(user.get("habit_streak") or 1)),
                    "habit": user.get("habit_name") or "",
                },
                "learnings": learnings,
            }
        ),
        200,
    )


@tasks_bp.route("/streak", methods=["POST"])
def update_streak_route():
    """Update the authenticated user's 21-day habit streak."""
    uid, err = require_user()
    if err:
        return err

    data = get_json_body(required=True)
    day = clean_int(data.get("day"), "day", 1, 365, required=True)
    habit = clean_str(data.get("habit"), "habit", MAX_TASK_TITLE_LEN, default="")
    update_streak(uid, day, habit_name=habit if habit else None)
    return jsonify({"message": "Streak updated", "day": day, "habit": habit}), 200


@tasks_bp.route("/generate", methods=["POST"])
def generate_tasks_route():
    """Convert raw brain-dump text into structured tasks (AI with deterministic fallback)."""
    data = get_json_body(required=True)
    text = clean_str(data.get("text"), "text", MAX_AI_INPUT_LEN, required=True)
    tasks, source = generate_tasks(text)
    return jsonify({"tasks": tasks, "generation_source": source}), 200


@tasks_bp.route("/save", methods=["POST"])
def save_tasks_route():
    """Persist one or more tasks owned by the authenticated user."""
    uid, err = require_user()
    if err:
        return err

    data = get_json_body(required=True)
    body_uid = data.get("user_id")
    if body_uid is not None and clean_int(body_uid, "user_id", 1, 10**9) != uid:
        return json_error("Forbidden: cannot save tasks for another user", 403)

    tasks_payload = data.get("tasks")
    if not isinstance(tasks_payload, list) or len(tasks_payload) == 0:
        return json_error("'tasks' must be a non-empty list", 400)
    if len(tasks_payload) > 25:
        return json_error("Cannot save more than 25 tasks at once", 400)

    saved_ids: list[int] = []
    for item in tasks_payload:
        if not isinstance(item, dict):
            return json_error("Each task entry must be a JSON object", 400)
        title = clean_str(item.get("task") or item.get("title"), "task", MAX_TASK_TITLE_LEN, required=True)
        details = clean_str(item.get("reason") or item.get("details"), "details", MAX_TASK_DETAILS_LEN, default="")
        raw_due = item.get("due_date")
        due_date = clean_date(raw_due, "due_date") if raw_due not in (None, "") else None
        task_type = clean_str(item.get("type"), "type", 20, default="static").lower()
        if task_type not in ALLOWED_TASK_TYPES:
            return json_error(f"'type' must be one of {sorted(ALLOWED_TASK_TYPES)}", 400)
        quadrant = clean_str(item.get("quadrant"), "quadrant", 30, default="Schedule") or "Schedule"
        if quadrant not in ALLOWED_QUADRANTS:
            return json_error(f"'quadrant' must be one of {sorted(ALLOWED_QUADRANTS)}", 400)
        priority = clean_str(item.get("priority"), "priority", 20, default="Medium").title()
        if priority not in {"High", "Medium", "Low"}:
            priority = "Medium"
        if item.get("estimated_mins") not in (None, ""):
            est_mins = clean_int(item.get("estimated_mins"), "estimated_mins", 5, MAX_ESTIMATED_MINS)
        else:
            est_mins = parse_time_estimate_mins(item.get("time_est", "30 min"))
        input_method = validate_input_method(item.get("input_method", "ramble"))

        task_id = create_task(
            user_id=uid,
            title=title,
            details=details,
            due_date=due_date,
            input_method=input_method,
            task_type=task_type,
            quadrant=quadrant,
            priority=priority,
            estimated_mins=est_mins,
            xp_reward=DEFAULT_XP_REWARD,
            hp_penalty=DEFAULT_HP_PENALTY,
        )
        saved_ids.append(task_id)

    return jsonify({"message": "Tasks saved!", "task_ids": saved_ids}), 201


@tasks_bp.route("/user/<int:user_id>", methods=["GET"])
def get_tasks_route(user_id: int):
    """List tasks for the authenticated user (optionally filtered by ?status=)."""
    uid, err = require_user()
    if err:
        return err
    if user_id != uid:
        return json_error("Forbidden: cannot access another user's tasks", 403)

    status = request.args.get("status")
    if status is not None:
        status = status.strip().lower()
        if status not in ALLOWED_TASK_STATUSES:
            return json_error(f"'status' must be one of {sorted(ALLOWED_TASK_STATUSES)}", 400)

    tasks = get_tasks_for_user(uid, status)
    return jsonify({"tasks": tasks}), 200


@tasks_bp.route("/complete/<int:task_id>", methods=["POST"])
def complete_task_route(task_id: int):
    """Atomically mark the user's pending task as completed and award XP once."""
    uid, err = require_user()
    if err:
        return err

    data = get_json_body(required=False)
    actual_mins = clean_int(data.get("actual_mins", 0), "actual_mins", 0, MAX_ACTUAL_MINS, default=0)
    outcome, payload = complete_task(task_id, uid, actual_mins)
    status_map = {"ok": 200, "not_found": 404, "forbidden": 403, "conflict": 409}
    return jsonify(payload), status_map[outcome]


@tasks_bp.route("/skip/<int:task_id>", methods=["POST"])
def skip_task_route(task_id: int):
    """Atomically mark the user's pending task as skipped and deduct HP once."""
    uid, err = require_user()
    if err:
        return err

    outcome, payload = skip_task(task_id, uid)
    status_map = {"ok": 200, "not_found": 404, "forbidden": 403, "conflict": 409}
    return jsonify(payload), status_map[outcome]
