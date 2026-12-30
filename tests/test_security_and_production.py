"""Security, auth, IDOR, AI error-matrix, rate-limit, and production config tests."""

from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from itsdangerous import URLSafeTimedSerializer

from app import create_app
from app.auth import TOKEN_SALT
from app.services.ai_client import AIUnavailableError, call_groq_chat, get_timeout_seconds


def test_production_requires_persistent_secret_key(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "prod.db"))
    monkeypatch.delenv("SECRET_KEY", raising=False)
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        create_app("production")

    monkeypatch.setenv("SECRET_KEY", "short")
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        create_app("production")

    monkeypatch.setenv("SECRET_KEY", "change-me-please-long-secret")
    with pytest.raises(RuntimeError, match="placeholder"):
        create_app("production")


def test_production_hardened_headers_and_cors(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "prod.db"))
    monkeypatch.setenv("SECRET_KEY", "a-very-strong-persistent-secret-key-123456")
    monkeypatch.setenv("CORS_ORIGINS", "https://focusgrow.example.com")
    monkeypatch.setenv("GROQ_API_KEY", "")

    prod_app = create_app("production")
    assert prod_app.debug is False
    assert prod_app.testing is False
    assert prod_app.config["CORS_ORIGINS"] == ["https://focusgrow.example.com"]

    c = prod_app.test_client()
    r = c.get("/health", headers={"Origin": "https://evil.example.com"})
    assert r.status_code == 200
    assert "Content-Security-Policy" in r.headers
    assert "script-src 'self';" in r.headers["Content-Security-Policy"]
    assert "Strict-Transport-Security" in r.headers
    assert "X-Content-Type-Options" in r.headers
    assert r.headers["X-Frame-Options"] == "DENY"

    api_r = c.post(
        "/api/tasks/generate",
        json={"text": "study"},
        headers={"Origin": "https://evil.example.com"},
    )
    assert api_r.headers.get("Cache-Control") == "no-store"
    assert api_r.headers.get("Access-Control-Allow-Origin") != "https://evil.example.com"

    # Configured real origin IS allowed
    allowed_r = c.post(
        "/api/tasks/generate",
        json={"text": "study"},
        headers={"Origin": "https://focusgrow.example.com"},
    )
    assert allowed_r.headers.get("Access-Control-Allow-Origin") == "https://focusgrow.example.com"

    # Wildcard '*' CORS is strictly forbidden in production
    monkeypatch.setenv("CORS_ORIGINS", "*")
    with pytest.raises(RuntimeError, match="Wildcard"):
        create_app("production")


def test_staging_config_and_rate_limiter_fallback(monkeypatch, tmp_path: Path):
    from app.rate_limit import InMemoryRateLimiter, build_bucket_key, create_rate_limiter

    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "stage.db"))
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    stage_app = create_app("staging")
    assert stage_app.debug is False
    assert stage_app.testing is False
    assert stage_app.config["CORS_ORIGINS"] == []

    # Redis backend without URL or unreachable host safely falls back to in-memory
    assert isinstance(create_rate_limiter("redis", ""), InMemoryRateLimiter)
    assert isinstance(create_rate_limiter("memory", ""), InMemoryRateLimiter)

    # Bucket key hashes raw IP (does not retain raw address)
    key = build_bucket_key("203.0.113.42", "strict")
    assert "203.0.113.42" not in key
    assert key.endswith(":strict")


def test_logout_endpoint_returns_safe_message(client):
    res = client.post("/api/tasks/logout", json={})
    assert res.status_code == 200
    assert "token" in res.get_json()["message"].lower()


def test_vercel_env_uses_ephemeral_tmp_db_path(monkeypatch):
    from app.config import get_config

    monkeypatch.delenv("DATABASE_PATH", raising=False)
    monkeypatch.delenv("FLASK_ENV", raising=False)
    monkeypatch.setenv("ENV", "staging")
    monkeypatch.setenv("VERCEL", "1")
    cfg = get_config()
    assert cfg.ENV == "staging"
    assert cfg.DEBUG is False
    assert cfg.DATABASE_PATH == "/tmp/focusgrow.db"


def test_token_tampering_and_expiration(app, client, auth_user):
    uid, _ = auth_user
    # Invalid / forged signature
    bad = client.get(f"/api/tasks/user/{uid}", headers={"Authorization": "Bearer forged.token.here"})
    assert bad.status_code == 401

    # Valid signature from wrong secret
    wrong = URLSafeTimedSerializer("wrong-secret-key", salt=TOKEN_SALT).dumps({"uid": uid})
    assert client.get(f"/api/tasks/user/{uid}", headers={"Authorization": f"Bearer {wrong}"}).status_code == 401

    # Expired token
    app.config["SESSION_TOKEN_MAX_AGE"] = 1
    expired = URLSafeTimedSerializer(app.config["SECRET_KEY"], salt=TOKEN_SALT).dumps({"uid": uid})
    with patch("itsdangerous.timed.TimestampSigner.get_timestamp", return_value=9999999999):
        res = client.get(f"/api/tasks/user/{uid}", headers={"Authorization": f"Bearer {expired}"})
    assert res.status_code == 401


def test_cross_user_idor_protection(client, auth_user, other_user):
    uid_a, headers_a = auth_user
    uid_b, headers_b = other_user

    # User A creates a task and reflection
    save_a = client.post(
        "/api/tasks/save",
        headers=headers_a,
        json={"tasks": [{"task": "Secret A task", "type": "static", "quadrant": "Do First"}]},
    )
    assert save_a.status_code == 201
    task_a = save_a.get_json()["task_ids"][0]

    refl_a = client.post(
        "/api/reflection/submit",
        headers=headers_a,
        json={"date": "2026-12-30", "text": "Private reflection A"},
    )
    assert refl_a.status_code == 201

    # User B cannot read or mutate User A's profile, tasks, reflections, or save on A's behalf
    assert client.get(f"/api/tasks/get-user?user_id={uid_a}", headers=headers_b).status_code == 403
    assert client.get(f"/api/tasks/user/{uid_a}", headers=headers_b).status_code == 403
    assert client.post(f"/api/tasks/complete/{task_a}", headers=headers_b, json={}).status_code == 403
    assert client.post(f"/api/tasks/skip/{task_a}", headers=headers_b).status_code == 403
    assert client.get(f"/api/reflection/{uid_a}/all", headers=headers_b).status_code == 403
    assert client.get(f"/api/reflection/{uid_a}/2026-12-30", headers=headers_b).status_code == 403
    assert client.post(
        "/api/tasks/save",
        headers=headers_b,
        json={"user_id": uid_a, "tasks": [{"task": "Spoof"}]},
    ).status_code == 403
    assert client.post(
        "/api/reflection/submit",
        headers=headers_b,
        json={"user_id": uid_a, "date": "2026-12-30", "text": "Spoof"},
    ).status_code == 403


def test_chatbot_session_ownership_blocks_other_user_and_unauth(client, auth_user, other_user):
    _, headers_a = auth_user
    _, headers_b = other_user
    sid = "owned-sess-a"

    with patch("app.services.chatbot_service.call_groq_chat", return_value="Hello A"):
        r = client.post("/api/chatbot/", headers=headers_a, json={"session_id": sid, "message": "hi"})
        assert r.status_code == 200

    # User A can read own history
    assert client.get(f"/api/chatbot/history?session_id={sid}", headers=headers_a).status_code == 200

    # User B and unauthenticated caller CANNOT read, overwrite, or delete A's session
    assert client.get(f"/api/chatbot/history?session_id={sid}", headers=headers_b).status_code == 403
    assert client.get(f"/api/chatbot/history?session_id={sid}").status_code == 403
    assert client.post("/api/chatbot/", headers=headers_b, json={"session_id": sid, "message": "hijack"}).status_code == 403
    assert client.post("/api/chatbot/", json={"session_id": sid, "message": "hijack"}).status_code == 403
    assert client.post("/api/chatbot/reset", headers=headers_b, json={"session_id": sid}).status_code == 403
    assert client.post("/api/chatbot/reset", json={"session_id": sid}).status_code == 403

    # User A can reset own session
    assert client.post("/api/chatbot/reset", headers=headers_a, json={"session_id": sid}).status_code == 200


def test_sql_injection_and_validation_edge_cases(client, auth_user):
    uid, headers = auth_user
    sqli = "' OR 1=1; DROP TABLE tasks; --"
    res = client.post(
        "/api/tasks/save",
        headers=headers,
        json={"tasks": [{"task": sqli, "type": "static", "quadrant": "Do First"}]},
    )
    assert res.status_code == 201
    tasks = client.get(f"/api/tasks/user/{uid}", headers=headers).get_json()["tasks"]
    assert tasks[0]["title"] == sqli

    # Non-integer user_id in JSON body must return 400, not 500
    assert client.post(
        "/api/tasks/save",
        headers=headers,
        json={"user_id": "abc", "tasks": [{"task": "Test"}]},
    ).status_code == 400
    assert client.post(
        "/api/reflection/submit",
        headers=headers,
        json={"user_id": "abc", "date": "2026-12-30", "text": "Hi"},
    ).status_code == 400

    # Invalid quadrant rejected
    assert client.post(
        "/api/tasks/save",
        headers=headers,
        json={"tasks": [{"task": "Test", "quadrant": "NotAQuadrant"}]},
    ).status_code == 400

    # NaN / Infinity progress rejected
    assert client.post("/api/physical/nudge", json={"task_type": "fitness", "progress": "NaN"}).status_code == 400
    assert client.post("/api/physical/nudge", json={"task_type": "fitness", "progress": "inf"}).status_code == 400

    # XSS payload stored safely as plain text (never executed server-side)
    xss = "<script>alert(1)</script>"
    assert client.post(
        "/api/reflection/submit",
        headers=headers,
        json={"date": "2026-12-29", "text": xss},
    ).status_code == 201


def test_ai_client_error_matrix(app):
    # Timeout edge cases
    app.config["GROQ_TIMEOUT_SECONDS"] = "nan"
    with app.app_context():
        assert get_timeout_seconds() == 12.0
    app.config["GROQ_TIMEOUT_SECONDS"] = "999"
    with app.app_context():
        assert get_timeout_seconds() == 60.0

    # Missing key
    app.config["GROQ_API_KEY"] = ""
    with app.app_context(), pytest.raises(AIUnavailableError):
        call_groq_chat([{"role": "user", "content": "hi"}])

    # Configured key with various failures
    app.config["GROQ_API_KEY"] = "gsk_test_fake_key_1234567890"
    for exc in (
        TimeoutError("timed out"),
        ConnectionError("network down"),
        RuntimeError("429 rate limit exceeded"),
        RuntimeError("401 invalid api key"),
    ):
        fake_client = MagicMock()
        fake_client.chat.completions.create.side_effect = exc
        with app.app_context(), patch("app.services.ai_client.create_groq_client", return_value=fake_client):
            with pytest.raises(AIUnavailableError, match="temporarily unavailable"):
                call_groq_chat([{"role": "user", "content": "hi"}])

    # Empty response / empty choices
    empty_resp = SimpleNamespace(choices=[])
    fake_client = MagicMock()
    fake_client.chat.completions.create.return_value = empty_resp
    with app.app_context(), patch("app.services.ai_client.create_groq_client", return_value=fake_client):
        with pytest.raises(AIUnavailableError, match="empty"):
            call_groq_chat([{"role": "user", "content": "hi"}])

    blank_resp = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="   "))])
    fake_client.chat.completions.create.return_value = blank_resp
    with app.app_context(), patch("app.services.ai_client.create_groq_client", return_value=fake_client):
        with pytest.raises(AIUnavailableError, match="empty"):
            call_groq_chat([{"role": "user", "content": "hi"}])

    # Valid response
    ok_resp = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="  Focus now  "))])
    fake_client.chat.completions.create.return_value = ok_resp
    with app.app_context(), patch("app.services.ai_client.create_groq_client", return_value=fake_client):
        assert call_groq_chat([{"role": "user", "content": "hi"}]) == "Focus now"


def test_ai_malformed_json_and_unexpected_output_fallbacks(client):
    for bad_output in ("not json at all", "{}", "[]", '{"task": 123}', "[1, 2, 3]"):
        with patch("app.services.tasks_service.call_groq_chat", return_value=bad_output):
            r = client.post("/api/tasks/generate", json={"text": "walk dog and finish report"})
            assert r.status_code == 200
            assert r.get_json()["generation_source"] == "fallback"

        with patch("app.services.reflection_service.call_groq_chat", return_value=bad_output):
            r = client.post("/api/reflection/analyse", json={"text": "felt calm after meditating"})
            assert r.status_code == 200
            assert r.get_json()["generation_source"] == "fallback"

        with patch("app.services.distraction_service.call_groq_chat", return_value=bad_output):
            r = client.post("/api/distraction/break-task", json={"minutes_elapsed": 4, "task_name": "Math"})
            assert r.status_code == 200
            assert r.get_json()["generation_source"] == "fallback"

    # Numeric NaN verification rejected safely
    r = client.post(
        "/api/distraction/verify",
        json={"break_task": {"verify_type": "numeric", "answer": "42"}, "user_answer": "NaN"},
    )
    assert r.status_code == 200
    assert r.get_json()["passed"] is False


def test_rate_limiter_enforces_429(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "rl.db"))
    monkeypatch.setenv("SECRET_KEY", "a-very-strong-persistent-secret-key-123456")
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    monkeypatch.setenv("RATE_LIMIT_BACKEND", "memory")
    monkeypatch.setenv("RATE_LIMIT_STRICT", "2")
    monkeypatch.setenv("RATE_LIMIT_DEFAULT", "5")
    rl_app = create_app("development")
    c = rl_app.test_client()
    assert c.post("/api/tasks/generate", json={"text": "a"}).status_code == 200
    assert c.post("/api/tasks/generate", json={"text": "b"}).status_code == 200
    third = c.post("/api/tasks/generate", json={"text": "c"})
    assert third.status_code == 429
    assert "Retry-After" in third.headers


def test_redis_rate_limiter_policy(monkeypatch, tmp_path: Path):
    import sys
    import types

    from app.rate_limit import InMemoryRateLimiter, RedisRateLimiter, create_rate_limiter

    # 1. Not configured in development -> stays memory fallback cleanly
    assert isinstance(create_rate_limiter("redis", "", env="development"), InMemoryRateLimiter)

    # 2. Missing RATE_LIMIT_REDIS_URL in production -> fails fast (no silent downgrade)
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "prod_rl.db"))
    monkeypatch.setenv("SECRET_KEY", "a-very-strong-persistent-secret-key-123456")
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    monkeypatch.setenv("RATE_LIMIT_BACKEND", "redis")
    monkeypatch.delenv("RATE_LIMIT_REDIS_URL", raising=False)
    with pytest.raises(RuntimeError, match="RATE_LIMIT_REDIS_URL"):
        create_app("production")

    # 3. Configured but unreachable in production -> fails fast (no silent downgrade)
    fake_down = types.SimpleNamespace(
        Redis=types.SimpleNamespace(
            from_url=lambda *_a, **_kw: MagicMock(ping=MagicMock(side_effect=ConnectionError("down")))
        )
    )
    monkeypatch.setitem(sys.modules, "redis", fake_down)
    monkeypatch.setenv("RATE_LIMIT_REDIS_URL", "redis://unreachable:6379/0")
    with pytest.raises(RuntimeError, match="unreachable"):
        create_app("production")

    # 4. Configured and reachable -> enforces 429 + Retry-After and fails closed on mid-request error
    state = {"count": 0, "ttl": 45, "fail": False}

    class FakePipeline:
        def incr(self, _k):
            return self

        def ttl(self, _k):
            return self

        def execute(self):
            if state["fail"]:
                raise ConnectionError("lost connection")
            state["count"] += 1
            return state["count"], state["ttl"]

    class FakeClient:
        def ping(self):
            return True

        def pipeline(self, transaction=True):
            return FakePipeline()

        def expire(self, _k, _s):
            return True

    fake_ok = types.SimpleNamespace(Redis=types.SimpleNamespace(from_url=lambda *_a, **_kw: FakeClient()))
    monkeypatch.setitem(sys.modules, "redis", fake_ok)
    monkeypatch.setenv("RATE_LIMIT_STRICT", "1")
    prod_rl_app = create_app("production")
    assert isinstance(create_rate_limiter("redis", "redis://ok:6379/0", env="production"), RedisRateLimiter)

    c = prod_rl_app.test_client()
    assert c.post("/api/tasks/generate", json={"text": "first"}).status_code == 200
    limited = c.post("/api/tasks/generate", json={"text": "second"})
    assert limited.status_code == 429
    assert limited.headers.get("Retry-After") == "45"

    # Mid-request Redis outage fails closed (429 + Retry-After) instead of allowing unlimited traffic
    state["fail"] = True
    outage = c.post("/api/tasks/generate", json={"text": "third"})
    assert outage.status_code == 429
    assert outage.headers.get("Retry-After") == "60"
