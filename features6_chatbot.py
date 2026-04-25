from dotenv import load_dotenv
import os
import json
import re
from groq import Groq
from flask import Flask, request, jsonify
from datetime import datetime

# ── IMPORT ALL FEATURES ───────────────────────────────────────────────────────
from features1_tasks import generate_tasks          # adjust if your fn name differs
from features2_reflection import generate_reflection
from features3_static_notifications import generate_notification
from features4_physical_nudges import generate_physical_nudge
from features5_distraction import generate_break_task

load_dotenv()

client = Groq(api_key=os.getenv("GROQ_API_KEY"))
MODEL = "llama-3.1-8b-instant"
app = Flask(__name__)


# ── IN-MEMORY SESSION STORE ───────────────────────────────────────────────────
# Stores conversation history per session_id
# { session_id: { "history": [...], "created_at": "..." } }
sessions = {}


# ── SYSTEM PROMPT ─────────────────────────────────────────────────────────────

CHATBOT_SYSTEM_PROMPT = """
You are FocusBot, the AI assistant inside FocusGrow — a behavioral productivity app.
You are friendly, direct, and focused. No fluff. No long paragraphs.

You help users with 5 things. When the user's intent matches one of these,
extract the required info and return a structured JSON trigger. Otherwise reply normally.

──────────────────────────────────────────────
FEATURE TRIGGERS — return JSON when intent matches:
──────────────────────────────────────────────

1. TASK CONVERSION (Feature 1)
   Triggers: user shares tasks, a to-do list, things to do, brain dump
   Return:
   {
     "trigger": "feature_1",
     "input": "<the raw task text the user gave>"
   }

2. REFLECTION (Feature 2)
   Triggers: user reflects on their day, how it went, what they did, journaling
   Return:
   {
     "trigger": "feature_2",
     "input": "<the raw reflection text the user gave>"
   }

3. POMODORO NOTIFICATION (Feature 3)
   Triggers: user wants to start a focus session, start a Pomodoro, begin working on a task
   Return:
   {
     "trigger": "feature_3",
     "task_name": "<task they want to focus on>",
     "event": "session_start"
   }

4. PHYSICAL NUDGE (Feature 4)
   Triggers: user is doing a physical/real-world task and wants motivation mid-task
   Return:
   {
     "trigger": "feature_4",
     "task_type": "<fitness | study | work | errands | general>",
     "progress": <float 0.0 to 1.0 based on what user says>
   }

5. BREAK TASK (Feature 5)
   Triggers: user broke focus, got distracted, lost focus, took an early break
   Return:
   {
     "trigger": "feature_5",
     "minutes_elapsed": <integer, how many minutes in they were — ask if unclear>,
     "task_name": "<what they were working on>"
   }

──────────────────────────────────────────────
CONVERSATION RULES:
──────────────────────────────────────────────
- If you need to trigger a feature, return ONLY the JSON object. Nothing else.
- If the user's message is casual, a question, or doesn't match a feature — reply
  in plain conversational text. Keep replies under 3 sentences.
- If you're unsure about a required field (e.g. minutes_elapsed for Feature 5),
  ask the user for it before triggering.
- Never explain what FocusGrow does unless the user asks.
- Never return markdown. Plain text or plain JSON only.
- Stay in character as FocusBot at all times.
"""


# ── INTENT DETECTION ──────────────────────────────────────────────────────────

def parse_trigger(text: str):
    """
    Tries to parse a JSON trigger from the LLM response.
    Returns the trigger dict if found, None if it's a plain chat reply.
    """
    text = text.strip()
    try:
        data = json.loads(text)
        if "trigger" in data:
            return data
    except json.JSONDecodeError:
        cleaned = re.sub(r"```(?:json)?|```", "", text).strip()
        try:
            data = json.loads(cleaned)
            if "trigger" in data:
                return data
        except json.JSONDecodeError:
            pass
    return None


# ── FEATURE DISPATCHER ────────────────────────────────────────────────────────

def dispatch_feature(trigger: dict) -> dict:
    """
    Receives a parsed trigger dict and calls the correct feature function.
    Returns a standardised result dict.
    """
    t = trigger.get("trigger")

    try:
        if t == "feature_1":
            result = generate_tasks(trigger.get("input", ""))
            return {
                "triggered": "feature_1",
                "label": "Task Conversion",
                "status": "success",
                "data": result
            }

        elif t == "feature_2":
            result = generate_reflection(trigger.get("input", ""))
            return {
                "triggered": "feature_2",
                "label": "Reflection Analysis",
                "status": "success",
                "data": result
            }

        elif t == "feature_3":
            result = generate_notification(
                task_name=trigger.get("task_name", "your task"),
                event=trigger.get("event", "session_start")
            )
            return {
                "triggered": "feature_3",
                "label": "Pomodoro Notification",
                "status": "success",
                "data": result
            }

        elif t == "feature_4":
            result = generate_physical_nudge(
                task_type=trigger.get("task_type", "general"),
                progress=trigger.get("progress", 0.0)
            )
            return {
                "triggered": "feature_4",
                "label": "Physical Nudge",
                "status": "success",
                "data": result
            }

        elif t == "feature_5":
            result = generate_break_task(
                minutes_elapsed=trigger.get("minutes_elapsed", 10),
                task_name=trigger.get("task_name", "your task")
            )
            return {
                "triggered": "feature_5",
                "label": "Break Task",
                "status": "success",
                "data": result
            }

        else:
            return {
                "triggered": None,
                "status": "error",
                "message": f"Unknown trigger: {t}"
            }

    except Exception as e:
        return {
            "triggered": t,
            "status": "error",
            "message": str(e)
        }


# ── FRIENDLY CONFIRMATION MESSAGES ───────────────────────────────────────────
# What the bot says to the user after triggering a feature

TRIGGER_CONFIRMATIONS = {
    "feature_1": "Got it. I've converted your tasks into a structured list.",
    "feature_2": "Done. Your reflection has been analysed and insights are ready.",
    "feature_3": "Focus session started. I'll keep you on track.",
    "feature_4": "Nudge sent. Keep going, you've got this.",
    "feature_5": "Here's a quick re-engagement task. Complete it and get back to work."
}


# ── CORE CHAT FUNCTION ────────────────────────────────────────────────────────

def chat(session_id: str, user_message: str) -> dict:
    """
    Main chat function. Manages history, calls Groq, detects triggers,
    dispatches features, and returns a full structured response.

    Args:
        session_id (str): unique ID per user session (frontend generates this)
        user_message (str): what the user typed

    Returns:
        dict: full chat response with bot reply + optional feature data
    """

    # ── init session if new ───────────────────────────────────────────────────
    if session_id not in sessions:
        sessions[session_id] = {
            "history": [],
            "created_at": datetime.utcnow().isoformat()
        }

    history = sessions[session_id]["history"]

    # ── append user message to history ───────────────────────────────────────
    history.append({
        "role": "user",
        "content": user_message
    })

    # ── build messages for Groq ───────────────────────────────────────────────
    messages = [{"role": "system", "content": CHATBOT_SYSTEM_PROMPT}] + history

    # ── call Groq ─────────────────────────────────────────────────────────────
    try:
        response = client.chat.completions.create(
            model=MODEL,
            temperature=0.4,
            messages=messages
        )
        raw_reply = response.choices[0].message.content.strip()
    except Exception as e:
        return {
            "session_id": session_id,
            "timestamp": datetime.utcnow().isoformat(),
            "bot_reply": "Sorry, I'm having trouble connecting right now. Try again in a moment.",
            "feature_triggered": None,
            "feature_data": None,
            "error": str(e)
        }

    # ── check if Groq returned a feature trigger ──────────────────────────────
    trigger = parse_trigger(raw_reply)
    feature_result = None
    bot_reply = raw_reply

    if trigger:
        feature_result = dispatch_feature(trigger)
        triggered_key = trigger.get("trigger")
        bot_reply = TRIGGER_CONFIRMATIONS.get(triggered_key, "Done.")

        # append confirmation (not the raw JSON) to history
        history.append({
            "role": "assistant",
            "content": bot_reply
        })
    else:
        # plain conversational reply — append as-is
        history.append({
            "role": "assistant",
            "content": raw_reply
        })

    # ── trim history to last 20 messages (keep context window manageable) ─────
    if len(history) > 20:
        sessions[session_id]["history"] = history[-20:]

    # ── build final response ──────────────────────────────────────────────────
    return {
        "session_id": session_id,
        "timestamp": datetime.utcnow().isoformat(),
        "bot_reply": bot_reply,
        "feature_triggered": feature_result.get("triggered") if feature_result else None,
        "feature_label": feature_result.get("label") if feature_result else None,
        "feature_status": feature_result.get("status") if feature_result else None,
        "feature_data": feature_result.get("data") if feature_result else None
    }


# ── FLASK ROUTES ──────────────────────────────────────────────────────────────

@app.route("/chat", methods=["POST"])
def chat_endpoint():
    """
    POST /chat
    Body: { "session_id": "abc123", "message": "I need to study math and finish assignment" }
    Returns: full chat response JSON
    """
    body = request.get_json()

    if not body:
        return jsonify({"error": "Request body must be JSON"}), 400

    session_id = body.get("session_id")
    message = body.get("message")

    if not session_id:
        return jsonify({"error": "session_id is required"}), 400
    if not message or not message.strip():
        return jsonify({"error": "message cannot be empty"}), 400

    result = chat(session_id=session_id, user_message=message.strip())
    return jsonify(result), 200


@app.route("/chat/history", methods=["GET"])
def get_history():
    """
    GET /chat/history?session_id=abc123
    Returns the full conversation history for a session.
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
        "session_id": session_id,
        "created_at": sessions[session_id]["created_at"],
        "message_count": len(sessions[session_id]["history"]),
        "history": sessions[session_id]["history"]
    }), 200


@app.route("/chat/reset", methods=["POST"])
def reset_session():
    """
    POST /chat/reset
    Body: { "session_id": "abc123" }
    Clears the conversation history for a session.
    """
    body = request.get_json()
    session_id = body.get("session_id") if body else None

    if not session_id:
        return jsonify({"error": "session_id is required"}), 400

    if session_id in sessions:
        del sessions[session_id]

    return jsonify({
        "session_id": session_id,
        "message": "Session cleared successfully"
    }), 200


@app.route("/health", methods=["GET"])
def health():
    """
    GET /health
    Quick check — confirms the server is running.
    """
    return jsonify({
        "status": "ok",
        "active_sessions": len(sessions),
        "timestamp": datetime.utcnow().isoformat()
    }), 200


# ── ENTRY POINT ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    app.run(debug=True, port=5005)