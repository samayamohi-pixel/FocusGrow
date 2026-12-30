"""Tests for AI fallbacks, schema validation, mocked Groq calls, and bounded chatbot sessions."""

from __future__ import annotations

from unittest.mock import patch

from app.constants import MAX_CHAT_HISTORY_MESSAGES
from app.services.chatbot_service import chat, get_session


def test_task_generation_fallback_without_api_key(client):
    res = client.post("/api/tasks/generate", json={"text": "Study exam today, go for a walk"})
    assert res.status_code == 200
    data = res.get_json()
    assert data["generation_source"] == "fallback"
    assert len(data["tasks"]) >= 2
    assert any(t["type"] == "physical" for t in data["tasks"])


def test_task_generation_with_mocked_groq(client):
    mocked_json = (
        '[{"task": "Finish lab report", "priority": "High", "time_est": "60 min", '
        '"quadrant": "Do First", "type": "static", "reason": "Due soon."}]'
    )
    with patch("app.services.tasks_service.call_groq_chat", return_value=mocked_json):
        res = client.post("/api/tasks/generate", json={"text": "finish lab report"})
    assert res.status_code == 200
    data = res.get_json()
    assert data["generation_source"] == "ai"
    assert data["tasks"][0]["estimated_mins"] == 60


def test_reflection_submit_and_unique_per_day(client, auth_user):
    uid, headers = auth_user
    first = client.post(
        "/api/reflection/submit",
        headers=headers,
        json={"date": "2026-12-30", "text": "I felt energized after my morning workout."},
    )
    assert first.status_code == 201
    assert first.get_json()["generation_source"] == "fallback"

    # Submitting same day updates rather than duplicating
    second = client.post(
        "/api/reflection/submit",
        headers=headers,
        json={"date": "2026-12-30", "text": "I learned calm breathing helps before study."},
    )
    assert second.status_code == 201

    all_res = client.get(f"/api/reflection/{uid}/all", headers=headers)
    assert all_res.status_code == 200
    assert all_res.get_json()["count"] == 1


def test_notification_fallback_and_validation(client):
    bad = client.post("/api/notifications/generate", json={"task_name": "Study", "event": "bad_event"})
    assert bad.status_code == 400

    res = client.post("/api/notifications/generate", json={"task_name": "Study calculus"})
    assert res.status_code == 200
    notif = res.get_json()["notification"]
    for key in ("half_time", "30_min", "10_min"):
        assert isinstance(notif[key], str) and notif[key]


def test_chatbot_session_fallback_does_not_corrupt_history(client, app):
    res = client.post("/api/chatbot/", json={"session_id": "sess-1", "message": "hello"})
    assert res.status_code == 200
    data = res.get_json()
    assert data["generation_source"] == "fallback"
    with app.app_context():
        assert get_session("sess-1") is None  # failed AI call did not save broken history


def test_chatbot_history_trim_and_reset(client):
    sid = "sess-trim"
    with patch("app.services.chatbot_service.call_groq_chat", return_value="Stay focused!"):
        for i in range(MAX_CHAT_HISTORY_MESSAGES + 5):
            r = client.post("/api/chatbot/", json={"session_id": sid, "message": f"msg {i}"})
            assert r.status_code == 200

    hist = client.get(f"/api/chatbot/history?session_id={sid}")
    assert hist.status_code == 200
    assert hist.get_json()["message_count"] == MAX_CHAT_HISTORY_MESSAGES

    reset = client.post("/api/chatbot/reset", json={"session_id": sid})
    assert reset.status_code == 200
    assert client.get(f"/api/chatbot/history?session_id={sid}").status_code == 404


def test_chatbot_direct_service_call(app):
    with app.app_context(), patch("app.services.chatbot_service.call_groq_chat", return_value="Ready!"):
        res = chat("svc-sess", "hi")
        assert res["bot_reply"] == "Ready!"
        assert res["generation_source"] == "ai"
