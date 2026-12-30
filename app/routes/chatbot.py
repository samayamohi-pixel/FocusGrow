"""FocusBot chatbot endpoints backed by bounded SQLite sessions."""

from __future__ import annotations

from flask import Blueprint, jsonify, request

from app.auth import get_authenticated_user_id
from app.constants import MAX_CHAT_MESSAGE_LEN, MAX_SESSION_ID_LEN
from app.services.chatbot_service import chat, delete_session, get_session
from app.validation import clean_str, get_json_body

chatbot_bp = Blueprint("chatbot", __name__)


@chatbot_bp.route("/", methods=["POST"])
def chat_route():
    """Process one chat message for a bounded, expiring session."""
    body = get_json_body(required=True)
    session_id = clean_str(body.get("session_id"), "session_id", MAX_SESSION_ID_LEN, required=True)
    message = clean_str(body.get("message"), "message", MAX_CHAT_MESSAGE_LEN, required=True)
    uid = get_authenticated_user_id()
    result = chat(session_id=session_id, user_message=message, user_id=uid)
    return jsonify(result), 200


@chatbot_bp.route("/history", methods=["GET"])
def history_route():
    """Fetch conversation history for an active session."""
    session_id = clean_str(request.args.get("session_id"), "session_id", MAX_SESSION_ID_LEN, required=True)
    uid = get_authenticated_user_id()
    session = get_session(session_id, user_id=uid)
    if not session:
        return jsonify({"session_id": session_id, "history": [], "message": "No session found"}), 404
    return (
        jsonify(
            {
                "session_id": session_id,
                "created_at": session["created_at"],
                "message_count": len(session["history"]),
                "history": session["history"],
            }
        ),
        200,
    )


@chatbot_bp.route("/reset", methods=["POST"])
def reset_route():
    """Clear conversation history for a session."""
    body = get_json_body(required=True)
    session_id = clean_str(body.get("session_id"), "session_id", MAX_SESSION_ID_LEN, required=True)
    uid = get_authenticated_user_id()
    delete_session(session_id, user_id=uid)
    return jsonify({"session_id": session_id, "message": "Session cleared successfully"}), 200
