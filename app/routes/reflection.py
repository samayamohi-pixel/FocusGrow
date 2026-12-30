"""Daily reflection analysis and journal endpoints."""

from __future__ import annotations

import json

from flask import Blueprint, jsonify

from app.auth import require_user
from app.constants import ALLOWED_REFLECTION_CATEGORIES, MAX_REFLECTION_TEXT_LEN
from app.database import get_all_reflections, get_reflection, save_reflection
from app.services.reflection_service import generate_reflection
from app.validation import clean_date, clean_int, clean_str, get_json_body, json_error

reflection_bp = Blueprint("reflection", __name__)


@reflection_bp.route("/analyse", methods=["POST"])
def analyse_reflection_route():
    """Analyse reflection text with AI (or fallback) without saving to the database."""
    data = get_json_body(required=True)
    text = clean_str(data.get("text"), "text", MAX_REFLECTION_TEXT_LEN, required=True)
    insights, source = generate_reflection(text)
    return jsonify({"insights": insights, "generation_source": source}), 200


@reflection_bp.route("/save", methods=["POST"])
def save_reflection_route():
    """Save or update the authenticated user's daily reflection."""
    uid, err = require_user()
    if err:
        return err

    data = get_json_body(required=True)
    if data.get("user_id") is not None and clean_int(data["user_id"], "user_id", 1, 10**9) != uid:
        return json_error("Forbidden: cannot save reflection for another user", 403)

    date_str = clean_date(data.get("date"))
    key_learnings = clean_str(data.get("key_learnings"), "key_learnings", MAX_REFLECTION_TEXT_LEN, required=True)
    chakra = clean_str(data.get("chakra_category"), "chakra_category", 30, required=True).title()
    if chakra not in ALLOWED_REFLECTION_CATEGORIES:
        return json_error(f"'chakra_category' must be one of {sorted(ALLOWED_REFLECTION_CATEGORIES)}", 400)

    tasks_completed = clean_int(data.get("tasks_completed", 0), "tasks_completed", 0, 500, default=0)
    total_focus_mins = clean_int(data.get("total_focus_mins", 0), "total_focus_mins", 0, 1440, default=0)
    xp_earned = clean_int(data.get("xp_earned", 0), "xp_earned", 0, 100000, default=0)
    ai_suggestions = data.get("ai_suggestions", "[]")
    ai_json = ai_suggestions if isinstance(ai_suggestions, str) else json.dumps(ai_suggestions)

    reflection_id = save_reflection(
        user_id=uid,
        date=date_str,
        tasks_completed=tasks_completed,
        total_focus_mins=total_focus_mins,
        xp_earned=xp_earned,
        key_learnings=key_learnings,
        chakra_category=chakra,
        ai_suggestions=ai_json,
    )
    return jsonify({"message": "Reflection saved!", "reflection_id": reflection_id}), 201


@reflection_bp.route("/submit", methods=["POST"])
def submit_reflection_route():
    """Analyse and save the authenticated user's daily reflection in one step."""
    uid, err = require_user()
    if err:
        return err

    data = get_json_body(required=True)
    if data.get("user_id") is not None and clean_int(data["user_id"], "user_id", 1, 10**9) != uid:
        return json_error("Forbidden: cannot submit reflection for another user", 403)

    date_str = clean_date(data.get("date"))
    text = clean_str(data.get("text"), "text", MAX_REFLECTION_TEXT_LEN, required=True)
    tasks_completed = clean_int(data.get("tasks_completed", 0), "tasks_completed", 0, 500, default=0)
    total_focus_mins = clean_int(data.get("total_focus_mins", 0), "total_focus_mins", 0, 1440, default=0)
    xp_earned = clean_int(data.get("xp_earned", 0), "xp_earned", 0, 100000, default=0)

    insights, source = generate_reflection(text)
    chakra_category = insights[0]["category"] if insights else "Mental"

    reflection_id = save_reflection(
        user_id=uid,
        date=date_str,
        tasks_completed=tasks_completed,
        total_focus_mins=total_focus_mins,
        xp_earned=xp_earned,
        key_learnings=text,
        chakra_category=chakra_category,
        ai_suggestions=json.dumps(insights),
    )
    return (
        jsonify(
            {
                "message": "Reflection analysed and saved!",
                "reflection_id": reflection_id,
                "insights": insights,
                "chakra_category": chakra_category,
                "generation_source": source,
            }
        ),
        201,
    )


@reflection_bp.route("/<int:user_id>/<date_str>", methods=["GET"])
def get_reflection_route(user_id: int, date_str: str):
    """Fetch one day's reflection belonging to the authenticated user."""
    uid, err = require_user()
    if err:
        return err
    if user_id != uid:
        return json_error("Forbidden: cannot access another user's reflection", 403)

    validated_date = clean_date(date_str)
    reflection = get_reflection(uid, validated_date)
    if not reflection:
        return jsonify({"message": "No reflection found for this date"}), 404
    return jsonify(reflection), 200


@reflection_bp.route("/<int:user_id>/all", methods=["GET"])
def get_all_reflections_route(user_id: int):
    """Fetch journal history for the authenticated user."""
    uid, err = require_user()
    if err:
        return err
    if user_id != uid:
        return json_error("Forbidden: cannot access another user's reflections", 403)

    reflections = get_all_reflections(uid)
    return jsonify({"user_id": uid, "count": len(reflections), "reflections": reflections}), 200
