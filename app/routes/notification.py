"""Pomodoro notification endpoints."""

from __future__ import annotations

from flask import Blueprint, jsonify

from app.constants import (
    ALLOWED_NOTIFICATION_EVENTS,
    ALLOWED_PRIORITIES,
    ALLOWED_QUADRANTS,
    MAX_TASK_TITLE_LEN,
)
from app.services.notification_service import generate_notification
from app.validation import clean_str, get_json_body, json_error

notifications_bp = Blueprint("notifications", __name__)


@notifications_bp.route("/generate", methods=["POST"])
def generate_notification_route():
    """Generate Pomodoro coaching notifications for a focus task."""
    data = get_json_body(required=True)
    task_name = clean_str(data.get("task_name"), "task_name", MAX_TASK_TITLE_LEN, required=True)
    event = clean_str(data.get("event"), "event", 30, default="session_start")
    if event not in ALLOWED_NOTIFICATION_EVENTS:
        return json_error(f"'event' must be one of {sorted(ALLOWED_NOTIFICATION_EVENTS)}", 400)

    priority = clean_str(data.get("priority"), "priority", 20, default="High").title()
    if priority not in ALLOWED_PRIORITIES:
        priority = "High"
    quadrant = clean_str(data.get("quadrant"), "quadrant", 30, default="Do First")
    if quadrant not in ALLOWED_QUADRANTS:
        quadrant = "Do First"
    time_est = clean_str(data.get("time_est"), "time_est", 30, default="30 min")

    notification, source = generate_notification(
        task_name=task_name,
        event=event,
        priority=priority,
        quadrant=quadrant,
        time_est=time_est,
    )
    return jsonify({"notification": notification, "generation_source": source}), 200


@notifications_bp.route("/start", methods=["POST"])
def session_start_notification():
    """Shortcut endpoint for Pomodoro session_start notifications."""
    data = get_json_body(required=True)
    task_name = clean_str(data.get("task_name"), "task_name", MAX_TASK_TITLE_LEN, required=True)
    priority = clean_str(data.get("priority"), "priority", 20, default="High").title()
    if priority not in ALLOWED_PRIORITIES:
        priority = "High"
    quadrant = clean_str(data.get("quadrant"), "quadrant", 30, default="Do First")
    if quadrant not in ALLOWED_QUADRANTS:
        quadrant = "Do First"
    time_est = clean_str(data.get("time_est"), "time_est", 30, default="25 min")

    notification, source = generate_notification(
        task_name=task_name,
        event="session_start",
        priority=priority,
        quadrant=quadrant,
        time_est=time_est,
    )
    return jsonify({"notification": notification, "generation_source": source}), 200
