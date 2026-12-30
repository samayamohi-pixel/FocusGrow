"""Pomodoro session lifecycle endpoints with ownership checks."""

from __future__ import annotations

from flask import Blueprint, jsonify

from app.auth import require_user
from app.database import end_pomodoro, get_pomodoros_for_task, get_task, start_pomodoro
from app.validation import clean_int, get_json_body, json_error

sessions_bp = Blueprint("sessions", __name__)


@sessions_bp.route("/start", methods=["POST"])
def start_session_route():
    """Start a Pomodoro session for a task owned by the authenticated user."""
    uid, err = require_user()
    if err:
        return err

    data = get_json_body(required=True)
    task_id = clean_int(data.get("task_id"), "task_id", 1, 10**9, required=True)
    task = get_task(task_id)
    if not task:
        return json_error("Task not found", 404)
    if task["user_id"] != uid:
        return json_error("Forbidden: cannot start a session for another user's task", 403)

    pomodoro_number = clean_int(data.get("pomodoro_number", 1), "pomodoro_number", 1, 50, default=1)
    duration_mins = clean_int(data.get("duration_mins", 25), "duration_mins", 1, 180, default=25)
    session_id = start_pomodoro(uid, task_id, pomodoro_number, duration_mins)
    return jsonify({"session_id": session_id, "message": "Pomodoro session started"}), 201


@sessions_bp.route("/<int:session_id>/end", methods=["POST"])
def end_session_route(session_id: int):
    """End a Pomodoro session owned by the authenticated user."""
    uid, err = require_user()
    if err:
        return err

    data = get_json_body(required=False)
    outcome, payload = end_pomodoro(
        session_id=session_id,
        user_id=uid,
        completed=bool(data.get("completed", False)),
        distraction_detected=bool(data.get("distraction_detected", False)),
        app_lock_triggered=bool(data.get("app_lock_triggered", False)),
        app_unlocked=bool(data.get("app_unlocked", False)),
    )
    status_map = {"ok": 200, "not_found": 404, "forbidden": 403}
    return jsonify(payload), status_map[outcome]


@sessions_bp.route("/task/<int:task_id>", methods=["GET"])
def list_sessions_route(task_id: int):
    """List Pomodoro sessions for a task owned by the authenticated user."""
    uid, err = require_user()
    if err:
        return err
    task = get_task(task_id)
    if not task:
        return json_error("Task not found", 404)
    if task["user_id"] != uid:
        return json_error("Forbidden: cannot access another user's sessions", 403)
    return jsonify({"sessions": get_pomodoros_for_task(task_id, uid)}), 200
