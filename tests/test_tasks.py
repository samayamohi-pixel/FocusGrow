"""Tests for task lifecycle, atomic XP/HP updates, ownership isolation, and validation."""

from __future__ import annotations


def test_create_and_list_tasks(client, auth_user):
    uid, headers = auth_user
    save_res = client.post(
        "/api/tasks/save",
        headers=headers,
        json={
            "tasks": [
                {
                    "task": "Study linear algebra",
                    "reason": "Exam tomorrow",
                    "type": "static",
                    "quadrant": "Do First",
                    "priority": "High",
                    "time_est": "1 hr",
                    "due_date": "2026-12-31",
                }
            ]
        },
    )
    assert save_res.status_code == 201
    assert len(save_res.get_json()["task_ids"]) == 1

    list_res = client.get(f"/api/tasks/user/{uid}?status=pending", headers=headers)
    assert list_res.status_code == 200
    tasks = list_res.get_json()["tasks"]
    assert len(tasks) == 1
    assert tasks[0]["estimated_mins"] == 60
    assert tasks[0]["status"] == "pending"


def test_complete_task_awards_xp_once(client, auth_user):
    uid, headers = auth_user
    tid = client.post(
        "/api/tasks/save",
        headers=headers,
        json={"tasks": [{"task": "Read chapter 3", "type": "static"}]},
    ).get_json()["task_ids"][0]

    first = client.post(f"/api/tasks/complete/{tid}", headers=headers, json={"actual_mins": 25})
    assert first.status_code == 200
    assert first.get_json()["xp_awarded"] == 50
    assert first.get_json()["xp"] == 50

    # Duplicate completion blocked (409) and XP unchanged
    second = client.post(f"/api/tasks/complete/{tid}", headers=headers, json={"actual_mins": 25})
    assert second.status_code == 409

    profile = client.get("/api/tasks/get-user", headers=headers).get_json()["user"]
    assert profile["xp"] == 50


def test_skip_task_deducts_hp_once_and_blocks_completing_skipped(client, auth_user):
    _uid, headers = auth_user
    tid = client.post(
        "/api/tasks/save",
        headers=headers,
        json={"tasks": [{"task": "Morning jog", "type": "physical"}]},
    ).get_json()["task_ids"][0]

    first = client.post(f"/api/tasks/skip/{tid}", headers=headers)
    assert first.status_code == 200
    assert first.get_json()["hp"] == 90

    second = client.post(f"/api/tasks/skip/{tid}", headers=headers)
    assert second.status_code == 409

    complete_after_skip = client.post(f"/api/tasks/complete/{tid}", headers=headers, json={"actual_mins": 10})
    assert complete_after_skip.status_code == 409

    profile = client.get("/api/tasks/get-user", headers=headers).get_json()["user"]
    assert profile["hp"] == 90


def test_completed_tasks_count_persists_accurately(client, auth_user):
    _uid, headers = auth_user
    ids = client.post(
        "/api/tasks/save",
        headers=headers,
        json={
            "tasks": [
                {"task": "Done task", "type": "static", "quadrant": "Do First"},
                {"task": "Skipped task", "type": "physical", "quadrant": "Schedule"},
                {"task": "Pending task", "type": "static", "quadrant": "Schedule"},
            ]
        },
    ).get_json()["task_ids"]

    assert client.post(f"/api/tasks/complete/{ids[0]}", headers=headers, json={"actual_mins": 20}).status_code == 200
    assert client.post(f"/api/tasks/complete/{ids[0]}", headers=headers, json={"actual_mins": 20}).status_code == 409
    assert client.post(f"/api/tasks/skip/{ids[1]}", headers=headers).status_code == 200

    data = client.get("/api/tasks/get-user", headers=headers).get_json()
    assert data["completed_tasks_count"] == 1
    assert len(data["tasks"]) == 3
    assert data["user"]["xp"] == 50
    assert data["user"]["hp"] == 90


def test_user_ownership_enforced(client, auth_user, other_user):
    alice_id, alice_headers = auth_user
    bob_id, bob_headers = other_user

    alice_task_id = client.post(
        "/api/tasks/save",
        headers=alice_headers,
        json={"tasks": [{"task": "Alice private task"}]},
    ).get_json()["task_ids"][0]

    # Bob cannot read Alice's tasks, complete them, or skip them
    assert client.get(f"/api/tasks/user/{alice_id}", headers=bob_headers).status_code == 403
    assert client.post(f"/api/tasks/complete/{alice_task_id}", headers=bob_headers, json={}).status_code == 403
    assert client.post(f"/api/tasks/skip/{alice_task_id}", headers=bob_headers).status_code == 403
    assert client.get(f"/api/tasks/get-user?user_id={alice_id}", headers=bob_headers).status_code == 403
    assert client.get(f"/api/tasks/user/{bob_id}", headers=bob_headers).status_code == 200


def test_invalid_task_id_and_missing_fields(client, auth_user):
    uid, headers = auth_user
    assert client.post("/api/tasks/complete/99999", headers=headers, json={}).status_code == 404
    assert client.post("/api/tasks/skip/99999", headers=headers).status_code == 404
    assert client.post("/api/tasks/save", headers=headers, json={}).status_code == 400
    assert client.post("/api/tasks/save", headers=headers, json={"tasks": []}).status_code == 400
    assert client.get(f"/api/tasks/user/{uid}?status=invalid", headers=headers).status_code == 400
    assert client.post("/api/tasks/create-user", json={"name": ""}).status_code == 400
    assert client.post("/api/tasks/save", headers=headers, json="not-an-object").status_code == 400


def test_pomodoro_session_lifecycle_and_ownership(client, auth_user, other_user):
    _uid, alice_headers = auth_user
    _bob_id, bob_headers = other_user
    tid = client.post(
        "/api/tasks/save",
        headers=alice_headers,
        json={"tasks": [{"task": "Deep work"}]},
    ).get_json()["task_ids"][0]

    # Bob cannot start session on Alice's task
    assert client.post("/api/sessions/start", headers=bob_headers, json={"task_id": tid}).status_code == 403

    start = client.post(
        "/api/sessions/start",
        headers=alice_headers,
        json={"task_id": tid, "duration_mins": 25},
    )
    assert start.status_code == 201
    sid = start.get_json()["session_id"]

    assert client.post(f"/api/sessions/{sid}/end", headers=bob_headers, json={"completed": True}).status_code == 403
    end = client.post(f"/api/sessions/{sid}/end", headers=alice_headers, json={"completed": True})
    assert end.status_code == 200
    assert len(client.get(f"/api/sessions/task/{tid}", headers=alice_headers).get_json()["sessions"]) == 1


def test_unauthenticated_requests_rejected(client):
    assert client.get("/api/tasks/get-user").status_code == 401
    assert client.post("/api/tasks/save", json={"tasks": [{"task": "x"}]}).status_code == 401
    assert client.get("/api/tasks/user/1").status_code == 401
    assert client.get("/api/reflection/1/all").status_code == 401
