"""Tests for physical nudge progress bounds and distraction-recovery verification."""

from __future__ import annotations

from app.services.distraction_service import FALLBACK_TASKS, verify_answer


def test_physical_nudge_progress_validation(client):
    assert client.post("/api/physical/nudge", json={"progress": 0.5, "task_type": "fitness"}).status_code == 200
    assert client.post("/api/physical/nudge", json={"progress": -0.1}).status_code == 400
    assert client.post("/api/physical/nudge", json={"progress": 1.5}).status_code == 400
    assert client.post("/api/physical/nudge", json={"progress": "bad"}).status_code == 400
    assert client.post("/api/physical/nudge", json={"progress": True}).status_code == 400


def test_physical_timed_nudge_prevents_zero_division(client):
    assert client.post("/api/physical/nudge/timed", json={"minutes_elapsed": 10, "total_minutes": 0}).status_code == 400
    res = client.post(
        "/api/physical/nudge/timed",
        json={"task_type": "study", "minutes_elapsed": 20, "total_minutes": 40},
    )
    assert res.status_code == 200
    assert res.get_json()["progress"] == 0.5
    assert res.get_json()["stage"] == "mid"


def test_distraction_fallback_and_hard_memory_bug_fixed(client):
    res = client.post("/api/distraction/break-task", json={"minutes_elapsed": 3, "task_name": "Study"})
    assert res.status_code == 200
    data = res.get_json()
    assert data["generation_source"] == "fallback"
    assert data["difficulty"]["tier"] == "hard"
    # Verify sequence "8, 3, 7, 1, 5, 9, 2" matches answer "8371592"
    assert FALLBACK_TASKS["hard"]["answer"] == "8371592"

    ok = client.post("/api/distraction/verify", json={"break_task": data, "user_answer": "8371592"})
    assert ok.status_code == 200
    assert ok.get_json()["passed"] is True

    # Case-insensitive & whitespace-tolerant check
    ok_spaced = client.post("/api/distraction/verify", json={"break_task": data, "user_answer": "8 3 7 1 5 9 2"})
    assert ok_spaced.get_json()["passed"] is True

    # Empty answer cannot bypass verification
    empty = client.post("/api/distraction/verify", json={"break_task": data, "user_answer": "   "})
    assert empty.status_code == 400


def test_verify_answer_numeric_and_contains():
    num_task = {"break_task": {"verify_type": "numeric", "answer": "42"}}
    assert verify_answer(num_task, "42.0")["passed"] is True
    assert verify_answer(num_task, "abc")["passed"] is False

    riddle = {"break_task": {"verify_type": "contains", "answer": "clock"}}
    assert verify_answer(riddle, "It is a CLOCK")["passed"] is True
    assert verify_answer(riddle, "chair")["passed"] is False
