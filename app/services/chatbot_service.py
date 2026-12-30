"""SQLite-backed bounded chatbot session store with TTL expiration and safe triggers."""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any

from app.constants import CHAT_SESSION_TTL_SECONDS, MAX_CHAT_HISTORY_MESSAGES
from app.database import get_db, utc_now_iso
from app.services.ai_client import AIUnavailableError, call_groq_chat
from app.services.distraction_service import generate_break_task
from app.services.notification_service import generate_notification
from app.services.physical_service import generate_physical_nudge
from app.services.reflection_service import generate_reflection
from app.services.tasks_service import generate_tasks

logger = logging.getLogger(__name__)

CHATBOT_SYSTEM_PROMPT = """
You are FocusBot, the AI assistant inside FocusGrow — a behavioral productivity app.
You are friendly, direct, and focused. No fluff. No long paragraphs.

When user intent matches one of these 5 features, return ONLY the JSON trigger object:
1. Task conversion: {"trigger": "feature_1", "input": "<raw task text>"}
2. Reflection:      {"trigger": "feature_2", "input": "<raw reflection text>"}
3. Pomodoro start:  {"trigger": "feature_3", "task_name": "<task>", "event": "session_start"}
4. Physical nudge:  {"trigger": "feature_4", "task_type": "<fitness|study|work|errands|general>", "progress": <0.0-1.0>}
5. Break task:      {"trigger": "feature_5", "minutes_elapsed": <int>, "task_name": "<task>"}

Otherwise reply in plain conversational text (under 3 sentences, no markdown).
"""

TRIGGER_CONFIRMATIONS = {
    "feature_1": "Got it. I've converted your tasks into a structured list.",
    "feature_2": "Done. Your reflection has been analysed and insights are ready.",
    "feature_3": "Focus session started. I'll keep you on track.",
    "feature_4": "Nudge sent. Keep going, you've got this.",
    "feature_5": "Here's a quick re-engagement task. Complete it and get back to work.",
}


def _prune_expired_sessions(conn) -> None:
    cutoff = (datetime.now(timezone.utc) - timedelta(seconds=CHAT_SESSION_TTL_SECONDS)).isoformat()
    conn.execute("DELETE FROM chat_sessions WHERE updated_at < ?", (cutoff,))


def _can_access_session(row_user_id: int | None, caller_user_id: int | None) -> bool:
    """Strict ownership rule: owned sessions require matching authenticated user_id."""
    if row_user_id is None:
        return True
    return caller_user_id is not None and int(row_user_id) == int(caller_user_id)


def get_session_access(
    session_id: str, user_id: int | None = None
) -> tuple[str, dict[str, Any] | None]:
    """Fetch an active (non-expired) chat session with explicit ownership status.

    Returns ('ok', session), ('not_found', None), or ('forbidden', None).
    """
    with get_db() as conn:
        _prune_expired_sessions(conn)
        row = conn.execute(
            "SELECT session_id, user_id, history_json, created_at, updated_at FROM chat_sessions WHERE session_id = ?",
            (session_id,),
        ).fetchone()
        if not row:
            return "not_found", None
        if not _can_access_session(row["user_id"], user_id):
            return "forbidden", None
        try:
            history = json.loads(row["history_json"])
            if not isinstance(history, list):
                history = []
        except json.JSONDecodeError:
            history = []
        return "ok", {
            "session_id": row["session_id"],
            "user_id": row["user_id"],
            "history": history,
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }


def get_session(session_id: str, user_id: int | None = None) -> dict[str, Any] | None:
    """Fetch an active (non-expired) chat session if accessible to user_id."""
    outcome, session = get_session_access(session_id, user_id=user_id)
    return session if outcome == "ok" else None


def save_session(session_id: str, history: list[dict[str, str]], user_id: int | None = None) -> bool:
    """Persist bounded conversation history (last MAX_CHAT_HISTORY_MESSAGES entries).

    Returns False without modifying storage if session belongs to another user.
    """
    trimmed = history[-MAX_CHAT_HISTORY_MESSAGES:]
    now = utc_now_iso()
    with get_db() as conn:
        _prune_expired_sessions(conn)
        existing = conn.execute(
            "SELECT created_at, user_id FROM chat_sessions WHERE session_id = ?",
            (session_id,),
        ).fetchone()
        if existing:
            if not _can_access_session(existing["user_id"], user_id):
                return False
            new_owner = existing["user_id"] if existing["user_id"] is not None else user_id
            conn.execute(
                "UPDATE chat_sessions SET history_json = ?, user_id = ?, updated_at = ? WHERE session_id = ?",
                (json.dumps(trimmed), new_owner, now, session_id),
            )
        else:
            conn.execute(
                """
                INSERT INTO chat_sessions (session_id, user_id, history_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (session_id, user_id, json.dumps(trimmed), now, now),
            )
    return True


def delete_session(session_id: str, user_id: int | None = None) -> str:
    """Clear a chat session with strict ownership check.

    Returns 'ok', 'not_found', or 'forbidden'.
    """
    with get_db() as conn:
        row = conn.execute(
            "SELECT user_id FROM chat_sessions WHERE session_id = ?",
            (session_id,),
        ).fetchone()
        if not row:
            return "not_found"
        if not _can_access_session(row["user_id"], user_id):
            return "forbidden"
        conn.execute("DELETE FROM chat_sessions WHERE session_id = ?", (session_id,))
        return "ok"


def parse_trigger(text: str) -> dict[str, Any] | None:
    """Parse a structured feature trigger JSON object if present."""
    raw = (text or "").strip()
    for candidate in (raw, re.sub(r"```(?:json)?|```", "", raw).strip()):
        try:
            data = json.loads(candidate)
            if isinstance(data, dict) and "trigger" in data:
                return data
        except json.JSONDecodeError:
            continue
    return None


def dispatch_feature(trigger: dict[str, Any]) -> dict[str, Any]:
    """Dispatch a validated AI trigger to the corresponding service."""
    name = trigger.get("trigger")
    try:
        if name == "feature_1":
            tasks, _ = generate_tasks(str(trigger.get("input", "")).strip() or "Plan my next task")
            return {"triggered": "feature_1", "label": "Task Conversion", "status": "success", "data": tasks}
        if name == "feature_2":
            insights, _ = generate_reflection(str(trigger.get("input", "")).strip() or "Today I stayed focused.")
            return {"triggered": "feature_2", "label": "Reflection Analysis", "status": "success", "data": insights}
        if name == "feature_3":
            notif, _ = generate_notification(
                task_name=str(trigger.get("task_name", "your task"))[:120],
                event=str(trigger.get("event", "session_start")),
            )
            return {"triggered": "feature_3", "label": "Pomodoro Notification", "status": "success", "data": notif}
        if name == "feature_4":
            try:
                progress = float(trigger.get("progress", 0.0))
            except (TypeError, ValueError):
                progress = 0.0
            nudge = generate_physical_nudge(str(trigger.get("task_type", "general")), progress)
            return {"triggered": "feature_4", "label": "Physical Nudge", "status": "success", "data": nudge}
        if name == "feature_5":
            try:
                mins = int(trigger.get("minutes_elapsed", 10))
            except (TypeError, ValueError):
                mins = 10
            bt = generate_break_task(mins, str(trigger.get("task_name", "your task"))[:120])
            return {"triggered": "feature_5", "label": "Break Task", "status": "success", "data": bt}
        return {"triggered": None, "status": "error", "message": "Unsupported feature trigger"}
    except Exception as exc:
        logger.warning("Feature dispatch failed (%s): %s", name, exc)
        return {"triggered": name, "status": "error", "message": "Could not run requested action"}


def chat(session_id: str, user_message: str, user_id: int | None = None) -> dict[str, Any]:
    """Process a chat turn without corrupting history if the AI call fails."""
    outcome, existing = get_session_access(session_id, user_id=user_id)
    if outcome == "forbidden":
        raise PermissionError("You do not have permission to access this chat session")
    history: list[dict[str, str]] = list(existing["history"]) if existing else []

    candidate_history = history + [{"role": "user", "content": user_message}]
    messages = [{"role": "system", "content": CHATBOT_SYSTEM_PROMPT}] + candidate_history[
        -MAX_CHAT_HISTORY_MESSAGES:
    ]

    try:
        raw_reply = call_groq_chat(messages, temperature=0.4)
    except AIUnavailableError:
        # Do NOT append failed user turn to stored session history
        return {
            "session_id": session_id,
            "timestamp": utc_now_iso(),
            "bot_reply": (
                "FocusBot's live AI is currently unavailable, so I can't process free-form chat "
                "right now. You can still add tasks, log reflections, use Pomodoro nudges, and "
                "run focus-recovery challenges directly from the tabs."
            ),
            "feature_triggered": None,
            "feature_label": None,
            "feature_status": "fallback",
            "feature_data": None,
            "generation_source": "fallback",
        }

    trigger = parse_trigger(raw_reply)
    feature_result = None
    bot_reply = raw_reply

    if trigger:
        feature_result = dispatch_feature(trigger)
        bot_reply = TRIGGER_CONFIRMATIONS.get(str(trigger.get("trigger")), "Done.")

    updated_history = candidate_history + [{"role": "assistant", "content": bot_reply}]
    save_session(session_id, updated_history, user_id=user_id)

    return {
        "session_id": session_id,
        "timestamp": utc_now_iso(),
        "bot_reply": bot_reply,
        "feature_triggered": feature_result.get("triggered") if feature_result else None,
        "feature_label": feature_result.get("label") if feature_result else None,
        "feature_status": feature_result.get("status") if feature_result else None,
        "feature_data": feature_result.get("data") if feature_result else None,
        "generation_source": "ai",
    }
