# backend/routes/reflection.py

from flask import Blueprint, request, jsonify


from features2_reflection import generate_reflection
from database import save_reflection, get_reflection, get_all_reflections

reflection_bp = Blueprint("reflection", __name__)


# ── 1. GENERATE AI INSIGHTS (no DB save yet) ──────────────────────────────────
@reflection_bp.route("/analyse", methods=["POST"])
def analyse_reflection():
    """
    Frontend sends raw reflection text → AI returns structured insights.
    Use this to show the user their insights BEFORE saving.

    Body: { "text": "I noticed I get tired after meetings..." }
    Returns: { "insights": [ { insight, category, intensity, nudge }, ... ] }
    """
    data = request.get_json()
    text = data.get("text", "").strip()

    if not text:
        return jsonify({"error": "Reflection text is required"}), 400

    try:
        insights = generate_reflection(text)
        return jsonify({"insights": insights}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── 2. SAVE REFLECTION TO DB ──────────────────────────────────────────────────
@reflection_bp.route("/save", methods=["POST"])
def save_reflection_route():
    """
    After user reviews AI insights, frontend saves the full reflection.

    Body: {
        "user_id": 1,
        "date": "2025-07-15",
        "tasks_completed": 3,
        "total_focus_mins": 75,
        "xp_earned": 150,
        "key_learnings": "I noticed I get tired after meetings...",
        "chakra_category": "Mental",
        "ai_suggestions": "[{...insights JSON stringified...}]"
    }
    """
    data = request.get_json()

    required = ["user_id", "date", "key_learnings", "chakra_category"]
    for field in required:
        if not data.get(field):
            return jsonify({"error": f"'{field}' is required"}), 400

    try:
        reflection_id = save_reflection(
            user_id          = data["user_id"],
            date             = data["date"],
            tasks_completed  = data.get("tasks_completed", 0),
            total_focus_mins = data.get("total_focus_mins", 0),
            xp_earned        = data.get("xp_earned", 0),
            key_learnings    = data["key_learnings"],
            chakra_category  = data["chakra_category"],
            ai_suggestions   = data.get("ai_suggestions", "")
        )
        return jsonify({
            "message": "Reflection saved!",
            "reflection_id": reflection_id
        }), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── 3. ANALYSE + SAVE IN ONE SHOT ─────────────────────────────────────────────
@reflection_bp.route("/submit", methods=["POST"])
def submit_reflection():
    """
    Convenience endpoint: runs AI analysis AND saves to DB in one call.
    Best for simpler frontend flows.

    Body: {
        "user_id": 1,
        "date": "2025-07-15",
        "text": "I noticed I get tired after meetings...",
        "tasks_completed": 3,
        "total_focus_mins": 75,
        "xp_earned": 150
    }
    """
    data = request.get_json()

    required = ["user_id", "date", "text"]
    for field in required:
        if not data.get(field):
            return jsonify({"error": f"'{field}' is required"}), 400

    try:
        # Step 1 — AI analysis
        insights = generate_reflection(data["text"])

        # Step 2 — pick dominant chakra category from first insight
        chakra_category = insights[0]["category"] if insights else "Mental"

        # Step 3 — save to DB
        reflection_id = save_reflection(
            user_id          = data["user_id"],
            date             = data["date"],
            tasks_completed  = data.get("tasks_completed", 0),
            total_focus_mins = data.get("total_focus_mins", 0),
            xp_earned        = data.get("xp_earned", 0),
            key_learnings    = data["text"],
            chakra_category  = chakra_category,
            ai_suggestions   = str(insights)
        )

        return jsonify({
            "message"       : "Reflection analysed and saved!",
            "reflection_id" : reflection_id,
            "insights"      : insights,
            "chakra_category": chakra_category
        }), 201

    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── 4. GET TODAY'S REFLECTION ─────────────────────────────────────────────────
@reflection_bp.route("/<int:user_id>/<date>", methods=["GET"])
def get_reflection_route(user_id, date):
    """
    Fetch one day's reflection.
    URL: GET /api/reflection/1/2025-07-15
    """
    try:
        reflection = get_reflection(user_id, date)
        if not reflection:
            return jsonify({"message": "No reflection found for this date"}), 404
        return jsonify(reflection), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── 5. GET ALL REFLECTIONS (journal history) ───────────────────────────────────
@reflection_bp.route("/<int:user_id>/all", methods=["GET"])
def get_all_reflections_route(user_id):
    """
    Fetch the full journal history for the chakra learning journal UI.
    URL: GET /api/reflection/1/all
    """
    try:
        reflections = get_all_reflections(user_id)
        return jsonify({
            "user_id"    : user_id,
            "count"      : len(reflections),
            "reflections": reflections
        }), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500