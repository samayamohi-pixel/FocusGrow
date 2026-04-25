import sqlite3
from datetime import datetime

# ─────────────────────────────────────────────
#  CONNECTION
# ─────────────────────────────────────────────

def get_db():
    """Call this in every Flask route to get a DB connection."""
    conn = sqlite3.connect("focusgrow.db")
    conn.row_factory = sqlite3.Row   # rows behave like dicts
    conn.execute("PRAGMA foreign_keys = ON")  # enforce FK constraints
    return conn


# ─────────────────────────────────────────────
#  TABLE DEFINITIONS
# ─────────────────────────────────────────────

def create_users_table(cursor):
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            name          TEXT    NOT NULL,
            age           INTEGER,
            goals         TEXT,
            xp            INTEGER   DEFAULT 0,
            hp            INTEGER   DEFAULT 100,
            sapling_level INTEGER   DEFAULT 1,
            habit_streak  INTEGER   DEFAULT 0,
            created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)


def create_tasks_table(cursor):
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id        INTEGER NOT NULL,
            title          TEXT    NOT NULL,
            details        TEXT,
            due_date       TIMESTAMP,
            input_method   TEXT    DEFAULT 'manual',  -- 'manual' | 'ramble'
            type           TEXT    DEFAULT 'static',  -- 'static' | 'physical'
            quadrant       TEXT,                      -- 'do_first' | 'schedule' | 'delegate' | 'eliminate'
            estimated_mins INTEGER,
            status         TEXT    DEFAULT 'pending', -- 'pending' | 'completed' | 'skipped'
            xp_reward      INTEGER DEFAULT 50,
            hp_penalty     INTEGER DEFAULT 10,
            total_time     INTEGER DEFAULT 0,         -- actual minutes spent (updated on completion)
            created_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            completed_at   TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)


def create_pomodoro_sessions_table(cursor):
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS pomodoro_sessions (
            id                   INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id              INTEGER NOT NULL,
            task_id              INTEGER NOT NULL,
            pomodoro_number      INTEGER DEFAULT 1,   -- e.g. 1 of 3
            duration_mins        INTEGER DEFAULT 25,
            completed            INTEGER DEFAULT 0,   -- 0 = false, 1 = true
            distraction_detected INTEGER DEFAULT 0,
            app_lock_triggered   INTEGER DEFAULT 0,
            app_unlocked         INTEGER DEFAULT 0,   -- completed challenge to unlock?
            started_at           TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            ended_at             TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id),
            FOREIGN KEY (task_id) REFERENCES tasks(id)
        )
    """)


def create_distraction_events_table(cursor):
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS distraction_events (
            id                   INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id              INTEGER NOT NULL,
            task_id              INTEGER NOT NULL,
            app_name             TEXT,               -- e.g. 'Instagram', 'YouTube'
            challenge_completed  INTEGER DEFAULT 0,  -- 0 = false, 1 = true
            timestamp            TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id),
            FOREIGN KEY (task_id) REFERENCES tasks(id)
        )
    """)


def create_daily_reflections_table(cursor):
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS daily_reflections (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id          INTEGER NOT NULL,
            date             TEXT    NOT NULL,        -- 'YYYY-MM-DD'
            tasks_completed  INTEGER DEFAULT 0,
            total_focus_mins INTEGER DEFAULT 0,
            xp_earned        INTEGER DEFAULT 0,
            key_learnings    TEXT,                    -- voice/text input
            chakra_category  TEXT,                   -- 'social'|'mental'|'emotional'|'spiritual'|'physical'
            ai_suggestions   TEXT,                   -- Gemini API output
            created_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)


# ─────────────────────────────────────────────
#  INIT — run once to create all tables
# ─────────────────────────────────────────────

def init_db():
    conn = get_db()
    cur  = conn.cursor()

    create_users_table(cur)
    create_tasks_table(cur)
    create_pomodoro_sessions_table(cur)
    create_distraction_events_table(cur)
    create_daily_reflections_table(cur)

    conn.commit()
    conn.close()
    print("focusgrow.db is ready — all 5 tables created!")


# ─────────────────────────────────────────────
#  USERS — helper functions
# ─────────────────────────────────────────────

def create_user(name, age, goals):
    """Called during onboarding."""
    db = get_db()
    cursor = db.execute(
        "INSERT INTO users (name, age, goals) VALUES (?, ?, ?)",
        (name, age, goals)
    )
    db.commit()
    return cursor.lastrowid   # returns the new user's id


def get_user(user_id):
    db   = get_db()
    user = db.execute(
        "SELECT * FROM users WHERE id = ?", (user_id,)
    ).fetchone()
    return dict(user) if user else None


def add_xp(user_id, amount):
    """Add XP after a task is completed."""
    db = get_db()
    db.execute(
        "UPDATE users SET xp = xp + ? WHERE id = ?",
        (amount, user_id)
    )
    db.commit()


def deduct_hp(user_id, penalty):
    """Deduct HP when a task is skipped. Never goes below 0."""
    db = get_db()
    db.execute(
        "UPDATE users SET hp = MAX(0, hp - ?) WHERE id = ?",
        (penalty, user_id)
    )
    db.commit()


def update_streak(user_id, new_streak):
    """Update the 21-day habit streak."""
    db = get_db()
    db.execute(
        "UPDATE users SET habit_streak = ? WHERE id = ?",
        (new_streak, user_id)
    )
    db.commit()


def update_sapling(user_id, new_level):
    """Increment sapling/plant growth level."""
    db = get_db()
    db.execute(
        "UPDATE users SET sapling_level = ? WHERE id = ?",
        (new_level, user_id)
    )
    db.commit()


# ─────────────────────────────────────────────
#  TASKS — helper functions
# ─────────────────────────────────────────────

def create_task(user_id, title, details, due_date,
                input_method, task_type, quadrant, estimated_mins,
                xp_reward=50, hp_penalty=10):
    db = get_db()
    cursor = db.execute(
        """INSERT INTO tasks
           (user_id, title, details, due_date, input_method, type,
            quadrant, estimated_mins, xp_reward, hp_penalty)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (user_id, title, details, due_date, input_method, task_type,
         quadrant, estimated_mins, xp_reward, hp_penalty)
    )
    db.commit()
    return cursor.lastrowid


def get_tasks_for_user(user_id, status=None):
    """Get all tasks for a user. Optionally filter by status."""
    db = get_db()
    if status:
        tasks = db.execute(
            "SELECT * FROM tasks WHERE user_id = ? AND status = ?",
            (user_id, status)
        ).fetchall()
    else:
        tasks = db.execute(
            "SELECT * FROM tasks WHERE user_id = ?", (user_id,)
        ).fetchall()
    return [dict(t) for t in tasks]


def complete_task(task_id, actual_mins):
    """Mark task done, record time, then award XP via add_xp()."""
    db   = get_db()
    task = db.execute(
        "SELECT user_id, xp_reward FROM tasks WHERE id = ?", (task_id,)
    ).fetchone()

    db.execute(
        """UPDATE tasks
           SET status = 'completed', total_time = ?, completed_at = ?
           WHERE id = ?""",
        (actual_mins, datetime.now(), task_id)
    )
    db.commit()
    add_xp(task["user_id"], task["xp_reward"])
    return {"message": "Task completed!", "xp_awarded": task["xp_reward"]}


def skip_task(task_id):
    """Mark task skipped, then deduct HP via deduct_hp()."""
    db   = get_db()
    task = db.execute(
        "SELECT user_id, hp_penalty FROM tasks WHERE id = ?", (task_id,)
    ).fetchone()

    db.execute(
        "UPDATE tasks SET status = 'skipped' WHERE id = ?", (task_id,)
    )
    db.commit()
    deduct_hp(task["user_id"], task["hp_penalty"])
    return {"message": "Task skipped.", "hp_deducted": task["hp_penalty"]}


# ─────────────────────────────────────────────
#  POMODORO SESSIONS — helper functions
# ─────────────────────────────────────────────

def start_pomodoro(user_id, task_id, pomodoro_number, duration_mins=25):
    db = get_db()
    cursor = db.execute(
        """INSERT INTO pomodoro_sessions
           (user_id, task_id, pomodoro_number, duration_mins)
           VALUES (?, ?, ?, ?)""",
        (user_id, task_id, pomodoro_number, duration_mins)
    )
    db.commit()
    return cursor.lastrowid


def end_pomodoro(session_id, completed, distraction_detected,
                 app_lock_triggered, app_unlocked):
    db = get_db()
    db.execute(
        """UPDATE pomodoro_sessions
           SET completed = ?, distraction_detected = ?,
               app_lock_triggered = ?, app_unlocked = ?, ended_at = ?
           WHERE id = ?""",
        (int(completed), int(distraction_detected),
         int(app_lock_triggered), int(app_unlocked),
         datetime.now(), session_id)
    )
    db.commit()


def get_pomodoros_for_task(task_id):
    db       = get_db()
    sessions = db.execute(
        "SELECT * FROM pomodoro_sessions WHERE task_id = ?", (task_id,)
    ).fetchall()
    return [dict(s) for s in sessions]


# ─────────────────────────────────────────────
#  DISTRACTION EVENTS — helper functions
# ─────────────────────────────────────────────

def log_distraction(user_id, task_id, app_name, challenge_completed=False):
    db = get_db()
    cursor = db.execute(
        """INSERT INTO distraction_events
           (user_id, task_id, app_name, challenge_completed)
           VALUES (?, ?, ?, ?)""",
        (user_id, task_id, app_name, int(challenge_completed))
    )
    db.commit()
    return cursor.lastrowid


def get_distractions_for_user(user_id):
    db     = get_db()
    events = db.execute(
        "SELECT * FROM distraction_events WHERE user_id = ?", (user_id,)
    ).fetchall()
    return [dict(e) for e in events]


# ─────────────────────────────────────────────
#  DAILY REFLECTIONS — helper functions
# ─────────────────────────────────────────────

def save_reflection(user_id, date, tasks_completed, total_focus_mins,
                    xp_earned, key_learnings, chakra_category, ai_suggestions):
    db = get_db()
    cursor = db.execute(
        """INSERT INTO daily_reflections
           (user_id, date, tasks_completed, total_focus_mins,
            xp_earned, key_learnings, chakra_category, ai_suggestions)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (user_id, date, tasks_completed, total_focus_mins,
         xp_earned, key_learnings, chakra_category, ai_suggestions)
    )
    db.commit()
    return cursor.lastrowid


def get_reflection(user_id, date):
    db         = get_db()
    reflection = db.execute(
        "SELECT * FROM daily_reflections WHERE user_id = ? AND date = ?",
        (user_id, date)
    ).fetchone()
    return dict(reflection) if reflection else None


def get_all_reflections(user_id):
    db          = get_db()
    reflections = db.execute(
        "SELECT * FROM daily_reflections WHERE user_id = ? ORDER BY date DESC",
        (user_id,)
    ).fetchall()
    return [dict(r) for r in reflections]


# ─────────────────────────────────────────────
#  ENTRY POINT
# ─────────────────────────────────────────────

if __name__ == "__main__":
    init_db()