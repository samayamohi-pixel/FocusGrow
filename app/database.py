"""SQLite database management with context managers, indexes, and atomic XP/HP transactions."""

from __future__ import annotations

import logging
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Generator

from flask import current_app, has_app_context

from app.config import get_config

logger = logging.getLogger(__name__)


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


def resolve_db_path(explicit_path: str | None = None) -> str:
    """Resolve DATABASE_PATH consistently regardless of working directory."""
    if explicit_path:
        return str(Path(explicit_path).expanduser().resolve())
    if has_app_context():
        return str(Path(current_app.config["DATABASE_PATH"]).expanduser().resolve())
    return get_config().DATABASE_PATH


@contextmanager
def get_db(db_path: str | None = None) -> Generator[sqlite3.Connection, None, None]:
    """Yield a SQLite connection with foreign keys enabled and close it reliably."""
    path = resolve_db_path(db_path)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: str | None = None) -> str:
    """Create tables, apply safe schema migrations, and ensure indexes exist."""
    path = resolve_db_path(db_path)
    with get_db(path) as conn:
        cur = conn.cursor()

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                name          TEXT    NOT NULL,
                age           INTEGER,
                goals         TEXT    DEFAULT '',
                xp            INTEGER NOT NULL DEFAULT 0,
                hp            INTEGER NOT NULL DEFAULT 100,
                sapling_level INTEGER NOT NULL DEFAULT 1,
                habit_streak  INTEGER NOT NULL DEFAULT 0,
                habit_name    TEXT    DEFAULT '',
                created_at    TEXT    NOT NULL
            )
            """
        )

        # Safe column migration if running against an older FocusGrow DB
        user_cols = {
            row["name"] for row in cur.execute("PRAGMA table_info(users)").fetchall()
        }
        if "habit_name" not in user_cols:
            cur.execute("ALTER TABLE users ADD COLUMN habit_name TEXT DEFAULT ''")

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id        INTEGER NOT NULL,
                title          TEXT    NOT NULL,
                details        TEXT    DEFAULT '',
                due_date       TEXT,
                input_method   TEXT    NOT NULL DEFAULT 'manual',
                type           TEXT    NOT NULL DEFAULT 'static',
                quadrant       TEXT    DEFAULT 'Schedule',
                priority       TEXT    DEFAULT 'Medium',
                estimated_mins INTEGER NOT NULL DEFAULT 30,
                status         TEXT    NOT NULL DEFAULT 'pending',
                xp_reward      INTEGER NOT NULL DEFAULT 50,
                hp_penalty     INTEGER NOT NULL DEFAULT 10,
                total_time     INTEGER NOT NULL DEFAULT 0,
                created_at     TEXT    NOT NULL,
                completed_at   TEXT,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """
        )
        task_cols = {
            row["name"] for row in cur.execute("PRAGMA table_info(tasks)").fetchall()
        }
        if "priority" not in task_cols:
            cur.execute("ALTER TABLE tasks ADD COLUMN priority TEXT DEFAULT 'Medium'")

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS pomodoro_sessions (
                id                   INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id              INTEGER NOT NULL,
                task_id              INTEGER NOT NULL,
                pomodoro_number      INTEGER NOT NULL DEFAULT 1,
                duration_mins        INTEGER NOT NULL DEFAULT 25,
                completed            INTEGER NOT NULL DEFAULT 0,
                distraction_detected INTEGER NOT NULL DEFAULT 0,
                app_lock_triggered   INTEGER NOT NULL DEFAULT 0,
                app_unlocked         INTEGER NOT NULL DEFAULT 0,
                started_at           TEXT    NOT NULL,
                ended_at             TEXT,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (task_id) REFERENCES tasks(id) ON DELETE CASCADE
            )
            """
        )

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS distraction_events (
                id                  INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id             INTEGER NOT NULL,
                task_id             INTEGER NOT NULL,
                app_name            TEXT    DEFAULT 'unknown',
                challenge_completed INTEGER NOT NULL DEFAULT 0,
                timestamp           TEXT    NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (task_id) REFERENCES tasks(id) ON DELETE CASCADE
            )
            """
        )

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS daily_reflections (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id          INTEGER NOT NULL,
                date             TEXT    NOT NULL,
                tasks_completed  INTEGER NOT NULL DEFAULT 0,
                total_focus_mins INTEGER NOT NULL DEFAULT 0,
                xp_earned        INTEGER NOT NULL DEFAULT 0,
                key_learnings    TEXT    NOT NULL,
                chakra_category  TEXT    NOT NULL,
                ai_suggestions   TEXT    DEFAULT '[]',
                created_at       TEXT    NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                UNIQUE(user_id, date)
            )
            """
        )

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS chat_sessions (
                session_id   TEXT PRIMARY KEY,
                user_id      INTEGER,
                history_json TEXT NOT NULL DEFAULT '[]',
                created_at   TEXT NOT NULL,
                updated_at   TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """
        )

        # Performance indexes for frequently queried columns
        cur.execute("CREATE INDEX IF NOT EXISTS idx_tasks_user_id ON tasks(user_id)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_tasks_due_date ON tasks(due_date)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_tasks_user_status ON tasks(user_id, status)")
        cur.execute(
            "CREATE INDEX IF NOT EXISTS idx_pomodoro_user_id ON pomodoro_sessions(user_id)"
        )
        cur.execute(
            "CREATE INDEX IF NOT EXISTS idx_pomodoro_task_id ON pomodoro_sessions(task_id)"
        )
        cur.execute(
            "CREATE INDEX IF NOT EXISTS idx_distraction_user_id ON distraction_events(user_id)"
        )
        cur.execute(
            "CREATE INDEX IF NOT EXISTS idx_distraction_ts ON distraction_events(timestamp)"
        )
        cur.execute(
            "CREATE INDEX IF NOT EXISTS idx_reflections_user_id ON daily_reflections(user_id)"
        )
        cur.execute(
            "CREATE INDEX IF NOT EXISTS idx_reflections_user_date ON daily_reflections(user_id, date)"
        )
        cur.execute(
            "CREATE INDEX IF NOT EXISTS idx_chat_sessions_updated ON chat_sessions(updated_at)"
        )

    logger.info("Database initialized at %s", path)
    return path


# ── USERS ─────────────────────────────────────────────────────────────────────

def create_user(name: str, age: int | None, goals: str = "") -> int:
    """Create a new user and return its integer primary key."""
    with get_db() as db:
        cur = db.execute(
            "INSERT INTO users (name, age, goals, created_at) VALUES (?, ?, ?, ?)",
            (name, age, goals, utc_now_iso()),
        )
        return int(cur.lastrowid)


def get_user(user_id: int) -> dict[str, Any] | None:
    """Fetch a single user record by ID."""
    with get_db() as db:
        row = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return dict(row) if row else None


def update_streak(user_id: int, new_streak: int, habit_name: str | None = None) -> bool:
    """Update a user's habit streak (and optional habit name)."""
    with get_db() as db:
        if habit_name is not None:
            cur = db.execute(
                "UPDATE users SET habit_streak = ?, habit_name = ? WHERE id = ?",
                (max(0, new_streak), habit_name, user_id),
            )
        else:
            cur = db.execute(
                "UPDATE users SET habit_streak = ? WHERE id = ?",
                (max(0, new_streak), user_id),
            )
        return cur.rowcount > 0


# ── TASKS ─────────────────────────────────────────────────────────────────────

def create_task(
    user_id: int,
    title: str,
    details: str = "",
    due_date: str | None = None,
    input_method: str = "manual",
    task_type: str = "static",
    quadrant: str = "Schedule",
    estimated_mins: int = 30,
    xp_reward: int = 50,
    hp_penalty: int = 10,
    priority: str = "Medium",
) -> int:
    """Insert a pending task belonging to user_id."""
    with get_db() as db:
        cur = db.execute(
            """
            INSERT INTO tasks
                (user_id, title, details, due_date, input_method, type,
                 quadrant, priority, estimated_mins, status, xp_reward, hp_penalty, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?)
            """,
            (
                user_id,
                title,
                details,
                due_date,
                input_method,
                task_type,
                quadrant,
                priority,
                estimated_mins,
                xp_reward,
                hp_penalty,
                utc_now_iso(),
            ),
        )
        return int(cur.lastrowid)


def get_task(task_id: int) -> dict[str, Any] | None:
    """Fetch a single task by ID."""
    with get_db() as db:
        row = db.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        return dict(row) if row else None


def get_tasks_for_user(user_id: int, status: str | None = None) -> list[dict[str, Any]]:
    """List tasks for a user, optionally filtered by status."""
    with get_db() as db:
        if status:
            rows = db.execute(
                "SELECT * FROM tasks WHERE user_id = ? AND status = ? ORDER BY created_at DESC",
                (user_id, status),
            ).fetchall()
        else:
            rows = db.execute(
                "SELECT * FROM tasks WHERE user_id = ? ORDER BY created_at DESC",
                (user_id,),
            ).fetchall()
        return [dict(r) for r in rows]


def complete_task(task_id: int, user_id: int, actual_mins: int) -> tuple[str, dict[str, Any]]:
    """Atomically mark a pending task completed and award XP exactly once.

    Returns a (status_code_key, payload) tuple:
    - ('ok', {...})
    - ('not_found', {...})
    - ('forbidden', {...})
    - ('conflict', {...})
    """
    with get_db() as db:
        db.execute("BEGIN IMMEDIATE")
        task = db.execute(
            "SELECT id, user_id, status, xp_reward FROM tasks WHERE id = ?",
            (task_id,),
        ).fetchone()
        if not task:
            return "not_found", {"error": "Task not found"}
        if task["user_id"] != user_id:
            return "forbidden", {"error": "You do not have permission to modify this task"}
        if task["status"] != "pending":
            return "conflict", {
                "error": f"Task is already {task['status']} and cannot be completed again"
            }

        now = utc_now_iso()
        cur = db.execute(
            """
            UPDATE tasks
            SET status = 'completed', total_time = ?, completed_at = ?
            WHERE id = ? AND user_id = ? AND status = 'pending'
            """,
            (actual_mins, now, task_id, user_id),
        )
        if cur.rowcount == 0:
            return "conflict", {"error": "Task could not be completed due to status change"}

        db.execute(
            "UPDATE users SET xp = xp + ? WHERE id = ?",
            (task["xp_reward"], user_id),
        )
        user_row = db.execute("SELECT xp, hp FROM users WHERE id = ?", (user_id,)).fetchone()
        return "ok", {
            "message": "Task completed!",
            "task_id": task_id,
            "xp_awarded": task["xp_reward"],
            "completed_at": now,
            "total_time": actual_mins,
            "xp": user_row["xp"] if user_row else None,
            "hp": user_row["hp"] if user_row else None,
        }


def skip_task(task_id: int, user_id: int) -> tuple[str, dict[str, Any]]:
    """Atomically mark a pending task skipped and deduct HP exactly once."""
    with get_db() as db:
        db.execute("BEGIN IMMEDIATE")
        task = db.execute(
            "SELECT id, user_id, status, hp_penalty FROM tasks WHERE id = ?",
            (task_id,),
        ).fetchone()
        if not task:
            return "not_found", {"error": "Task not found"}
        if task["user_id"] != user_id:
            return "forbidden", {"error": "You do not have permission to modify this task"}
        if task["status"] != "pending":
            return "conflict", {
                "error": f"Task is already {task['status']} and cannot be skipped"
            }

        cur = db.execute(
            """
            UPDATE tasks
            SET status = 'skipped'
            WHERE id = ? AND user_id = ? AND status = 'pending'
            """,
            (task_id, user_id),
        )
        if cur.rowcount == 0:
            return "conflict", {"error": "Task could not be skipped due to status change"}

        db.execute(
            "UPDATE users SET hp = MAX(0, hp - ?) WHERE id = ?",
            (task["hp_penalty"], user_id),
        )
        user_row = db.execute("SELECT xp, hp FROM users WHERE id = ?", (user_id,)).fetchone()
        return "ok", {
            "message": "Task skipped.",
            "task_id": task_id,
            "hp_deducted": task["hp_penalty"],
            "xp": user_row["xp"] if user_row else None,
            "hp": user_row["hp"] if user_row else None,
        }


# ── POMODORO SESSIONS ─────────────────────────────────────────────────────────

def start_pomodoro(
    user_id: int, task_id: int, pomodoro_number: int = 1, duration_mins: int = 25
) -> int:
    """Create a Pomodoro session record."""
    with get_db() as db:
        cur = db.execute(
            """
            INSERT INTO pomodoro_sessions
                (user_id, task_id, pomodoro_number, duration_mins, started_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (user_id, task_id, pomodoro_number, duration_mins, utc_now_iso()),
        )
        return int(cur.lastrowid)


def get_pomodoro(session_id: int) -> dict[str, Any] | None:
    """Fetch a Pomodoro session by ID."""
    with get_db() as db:
        row = db.execute(
            "SELECT * FROM pomodoro_sessions WHERE id = ?", (session_id,)
        ).fetchone()
        return dict(row) if row else None


def end_pomodoro(
    session_id: int,
    user_id: int,
    completed: bool,
    distraction_detected: bool,
    app_lock_triggered: bool,
    app_unlocked: bool,
) -> tuple[str, dict[str, Any]]:
    """End a Pomodoro session after verifying ownership."""
    with get_db() as db:
        row = db.execute(
            "SELECT id, user_id FROM pomodoro_sessions WHERE id = ?", (session_id,)
        ).fetchone()
        if not row:
            return "not_found", {"error": "Pomodoro session not found"}
        if row["user_id"] != user_id:
            return "forbidden", {"error": "You do not have permission to modify this session"}

        ended_at = utc_now_iso()
        db.execute(
            """
            UPDATE pomodoro_sessions
            SET completed = ?, distraction_detected = ?,
                app_lock_triggered = ?, app_unlocked = ?, ended_at = ?
            WHERE id = ? AND user_id = ?
            """,
            (
                int(completed),
                int(distraction_detected),
                int(app_lock_triggered),
                int(app_unlocked),
                ended_at,
                session_id,
                user_id,
            ),
        )
        return "ok", {"message": "Session updated", "session_id": session_id, "ended_at": ended_at}


def get_pomodoros_for_task(task_id: int, user_id: int) -> list[dict[str, Any]]:
    """List Pomodoro sessions for a user's task."""
    with get_db() as db:
        rows = db.execute(
            "SELECT * FROM pomodoro_sessions WHERE task_id = ? AND user_id = ? ORDER BY started_at DESC",
            (task_id, user_id),
        ).fetchall()
        return [dict(r) for r in rows]


# ── DISTRACTION EVENTS ────────────────────────────────────────────────────────

def log_distraction(
    user_id: int, task_id: int, app_name: str, challenge_completed: bool = False
) -> int:
    """Log a distraction event for a user's task."""
    with get_db() as db:
        cur = db.execute(
            """
            INSERT INTO distraction_events
                (user_id, task_id, app_name, challenge_completed, timestamp)
            VALUES (?, ?, ?, ?, ?)
            """,
            (user_id, task_id, app_name, int(challenge_completed), utc_now_iso()),
        )
        return int(cur.lastrowid)


def mark_latest_distraction_completed(user_id: int, task_id: int) -> bool:
    """Mark the most recent distraction event for (user_id, task_id) as unlocked.

    Uses a subquery compatible with all SQLite builds (avoids UPDATE ... ORDER BY LIMIT).
    """
    with get_db() as db:
        row = db.execute(
            """
            SELECT id FROM distraction_events
            WHERE user_id = ? AND task_id = ?
            ORDER BY id DESC LIMIT 1
            """,
            (user_id, task_id),
        ).fetchone()
        if not row:
            return False
        db.execute(
            "UPDATE distraction_events SET challenge_completed = 1 WHERE id = ?",
            (row["id"],),
        )
        return True


def get_distractions_for_user(user_id: int) -> list[dict[str, Any]]:
    """List distraction events for a user."""
    with get_db() as db:
        rows = db.execute(
            "SELECT * FROM distraction_events WHERE user_id = ? ORDER BY timestamp DESC",
            (user_id,),
        ).fetchall()
        return [dict(r) for r in rows]


# ── DAILY REFLECTIONS ─────────────────────────────────────────────────────────

def save_reflection(
    user_id: int,
    date: str,
    tasks_completed: int,
    total_focus_mins: int,
    xp_earned: int,
    key_learnings: str,
    chakra_category: str,
    ai_suggestions: str,
) -> int:
    """Insert or update the single daily reflection for (user_id, date)."""
    with get_db() as db:
        existing = db.execute(
            "SELECT id FROM daily_reflections WHERE user_id = ? AND date = ?",
            (user_id, date),
        ).fetchone()
        if existing:
            db.execute(
                """
                UPDATE daily_reflections
                SET tasks_completed = ?, total_focus_mins = ?, xp_earned = ?,
                    key_learnings = ?, chakra_category = ?, ai_suggestions = ?
                WHERE id = ? AND user_id = ?
                """,
                (
                    tasks_completed,
                    total_focus_mins,
                    xp_earned,
                    key_learnings,
                    chakra_category,
                    ai_suggestions,
                    existing["id"],
                    user_id,
                ),
            )
            return int(existing["id"])

        cur = db.execute(
            """
            INSERT INTO daily_reflections
                (user_id, date, tasks_completed, total_focus_mins,
                 xp_earned, key_learnings, chakra_category, ai_suggestions, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                date,
                tasks_completed,
                total_focus_mins,
                xp_earned,
                key_learnings,
                chakra_category,
                ai_suggestions,
                utc_now_iso(),
            ),
        )
        return int(cur.lastrowid)


def get_reflection(user_id: int, date: str) -> dict[str, Any] | None:
    """Fetch one day's reflection for a user."""
    with get_db() as db:
        row = db.execute(
            "SELECT * FROM daily_reflections WHERE user_id = ? AND date = ?",
            (user_id, date),
        ).fetchone()
        return dict(row) if row else None


def get_all_reflections(user_id: int) -> list[dict[str, Any]]:
    """Fetch all reflections for a user sorted newest first."""
    with get_db() as db:
        rows = db.execute(
            "SELECT * FROM daily_reflections WHERE user_id = ? ORDER BY date DESC",
            (user_id,),
        ).fetchall()
        return [dict(r) for r in rows]
