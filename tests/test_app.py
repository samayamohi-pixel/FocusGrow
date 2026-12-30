"""Tests for application startup, health, homepage, CORS, production config, and DB schema."""

from __future__ import annotations

from app import create_app
from app.database import get_db


def test_health_endpoint(client):
    res = client.get("/health")
    assert res.status_code == 200
    data = res.get_json()
    assert data["status"] == "ok"
    assert data["ai_configured"] is False


def test_homepage_loads(client):
    res = client.get("/")
    assert res.status_code == 200
    assert b"FocusGrow" in res.data


def test_security_headers_present(client):
    res = client.get("/health")
    assert res.headers.get("X-Content-Type-Options") == "nosniff"
    assert res.headers.get("X-Frame-Options") == "DENY"


def test_database_tables_and_indexes_initialized(app):
    with app.app_context(), get_db() as db:
        tables = {
            r["name"]
            for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        for expected in (
            "users",
            "tasks",
            "pomodoro_sessions",
            "distraction_events",
            "daily_reflections",
            "chat_sessions",
        ):
            assert expected in tables

        indexes = {
            r["name"]
            for r in db.execute("SELECT name FROM sqlite_master WHERE type='index'").fetchall()
        }
        assert "idx_tasks_user_id" in indexes
        assert "idx_tasks_status" in indexes
        assert "idx_tasks_due_date" in indexes
        assert "idx_reflections_user_date" in indexes


def test_production_config_disables_debug(tmp_path, monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "prod-test-persistent-secret-key-12345")
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "prod_cfg.db"))
    prod = create_app("production")
    assert prod.config["DEBUG"] is False
    assert prod.config["TESTING"] is False


def test_cors_respects_configured_origins(tmp_path, monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "prod-test-persistent-secret-key-12345")
    monkeypatch.setenv("CORS_ORIGINS", "https://allowed.example.com")
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "cors.db"))
    app = create_app("production")
    client = app.test_client()

    allowed = client.get("/api/tasks/get-user", headers={"Origin": "https://allowed.example.com"})
    # Unauthenticated returns 401, NOT 500
    assert allowed.status_code == 401

    blocked = client.get("/health", headers={"Origin": "https://evil.example.com"})
    assert blocked.headers.get("Access-Control-Allow-Origin") != "https://evil.example.com"


def test_unknown_route_returns_json_404(client):
    res = client.get("/api/does-not-exist")
    assert res.status_code == 404
    assert res.get_json()["error"] == "Resource not found"
