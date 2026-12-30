"""Distraction recovery break-task and verification endpoints."""

from __future__ import annotations

from flask import Blueprint, jsonify

from app.auth import get_authenticated_user_id, require_user
from app.constants import MAX_APP_NAME_LEN, MAX_TASK_TITLE_LEN
from app.database import (
    get_distractions_for_user,
    get_task,
    log_distraction,
    mark_latest_distraction_completed,
)
from app.services.distraction_service import generate_break_task, verify_answer
from app.validation import clean_int, clean_str, get_json_body, json_error

distraction_bp = Blueprint("distraction", __name__)


@distraction_bp.route("/break-task", methods=["POST"])
def get_break_task_route():
    """Generate an adaptive re-engagement micro-task when a session is interrupted."""
    data = get_json_body(required=True)
    minutes_elapsed = clean_int(data.get("minutes_elapsed", 10), "minutes_elapsed", 0, 180, default=10)
    task_name = clean_str(data.get("task_name"), "task_name", MAX_TASK_TITLE_LEN, default="your task") or "your task"
    app_name = clean_str(data.get("app_name"), "app_name", MAX_APP_NAME_LEN, default="unknown") or "unknown"

    # Log to DB only when the caller is authenticated and owns the referenced task
    auth_uid = get_authenticated_user_id()
    task_id_raw = data.get("task_id")
    if auth_uid is not None and task_id_raw not in (None, ""):
        try:
            task_id = int(task_id_raw)
            task = get_task(task_id)
            if task and task["user_id"] == auth_uid:
                log_distraction(auth_uid, task_id, app_name, challenge_completed=False)
        except (TypeError, ValueError):
            pass

    result = generate_break_task(minutes_elapsed=minutes_elapsed, task_name=task_name)
    return jsonify(result), 200


@distraction_bp.route("/verify", methods=["POST"])
def verify_break_answer_route():
    """Verify the user's answer to a break task safely and case-insensitively."""
    data = get_json_body(required=True)
    break_task = data.get("break_task")
    if not isinstance(break_task, dict):
        return json_error("'break_task' object is required", 400)
    user_answer = clean_str(data.get("user_answer"), "user_answer", 300, required=True)

    result = verify_answer(break_task, user_answer)
    if result["passed"]:
        auth_uid = get_authenticated_user_id()
        task_id_raw = data.get("task_id")
        if auth_uid is not None and task_id_raw not in (None, ""):
            try:
                task_id = int(task_id_raw)
                task = get_task(task_id)
                if task and task["user_id"] == auth_uid:
                    mark_latest_distraction_completed(auth_uid, task_id)
            except (TypeError, ValueError):
                pass
    return jsonify(result), 200


@distraction_bp.route("/events", methods=["GET"])
def list_distractions_route():
    """List distraction events belonging to the authenticated user."""
    uid, err = require_user()
    if err:
        return err
    return jsonify({"events": get_distractions_for_user(uid)}), 200
