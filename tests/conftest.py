"""Pytest fixtures with isolated temporary SQLite databases."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from app import create_app


@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    setattr(item, "rep_" + rep.when, rep)


@pytest.fixture()
def app(tmp_path: Path):
    """Create an isolated Flask app backed by a temporary SQLite database."""
    db_file = tmp_path / "test_focusgrow.db"
    os.environ["DATABASE_PATH"] = str(db_file)
    os.environ["GROQ_API_KEY"] = ""
    application = create_app("testing")
    application.config.update(
        DATABASE_PATH=str(db_file),
        GROQ_API_KEY="",
        TESTING=True,
    )
    from app.database import init_db

    with application.app_context():
        init_db(str(db_file))
    yield application


@pytest.fixture()
def client(app):
    """Flask test client."""
    return app.test_client()


@pytest.fixture()
def auth_user(client):
    """Create a test user and return (user_id, auth_headers)."""
    res = client.post(
        "/api/tasks/create-user",
        json={"name": "Alice", "age": 24, "goals": "Focus daily"},
    )
    assert res.status_code == 201
    data = res.get_json()
    return data["user_id"], {"Authorization": f"Bearer {data['token']}"}


@pytest.fixture()
def other_user(client):
    """Create a second test user for ownership isolation tests."""
    res = client.post(
        "/api/tasks/create-user",
        json={"name": "Bob", "age": 26, "goals": "Exercise"},
    )
    assert res.status_code == 201
    data = res.get_json()
    return data["user_id"], {"Authorization": f"Bearer {data['token']}"}
