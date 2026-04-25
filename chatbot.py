from flask import Blueprint, request, jsonify
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

from features6_chatbot import chat, sessions

chatbot_bp = Blueprint("chatbot", __name__)


# ── 1. MAIN CHAT ENDPOINT ─────────────────────────────────────────────────────
@chatbot_bp.route("/", methods=["POST"])
def chat_route():
    """
    POST /api/chatbot/
    Body: { "session_id": "abc123", "message": "I need to study math" }
    """
    body = request.get_json()

    if not body:
        return jsonify({"error": "Request body must be JSON"}), 400

    session_id = body.get("session_id")
    message    = body.get("message", "").strip()

    if not session_id:
        return jsonify({"error": "session_id is required"}), 400
    if not message:
        return jsonify({"error": "message cannot be empty"}), 400

    result = chat(session_id=session_id, user_message=message)
    return jsonify(result), 200


# ── 2. GET HISTORY ────────────────────────────────────────────────────────────
@chatbot_bp.route("/history", methods=["GET"])
def history_route():
    """
    GET /api/chatbot/history?session_id=abc123
    """
    session_id = request.args.get("session_id")
    if not session_id:
        return jsonify({"error": "session_id is required"}), 400

    if session_id not in sessions:
        return jsonify({
            "session_id": session_id,
            "history": [],
            "message": "No session found"
        }), 404

    return jsonify({
        "session_id":    session_id,
        "created_at":    sessions[session_id]["created_at"],
        "message_count": len(sessions[session_id]["history"]),
        "history":       sessions[session_id]["history"]
    }), 200


# ── 3. RESET SESSION ──────────────────────────────────────────────────────────
@chatbot_bp.route("/reset", methods=["POST"])
def reset_route():
    """
    POST /api/chatbot/reset
    Body: { "session_id": "abc123" }
    """
    body       = request.get_json()
    session_id = body.get("session_id") if body else None

    if not session_id:
        return jsonify({"error": "session_id is required"}), 400

    if session_id in sessions:
        del sessions[session_id]

    return jsonify({
        "session_id": session_id,
        "message":    "Session cleared successfully"
    }), 200