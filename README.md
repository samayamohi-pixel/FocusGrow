# FocusGrow

FocusGrow is a Python Flask behavioral productivity application with an HTML frontend, SQLite persistence, Pomodoro focus timers, physical-task nudges, distraction-recovery micro-tasks, daily reflection analysis, and **FocusBot** (Groq-powered AI assistant with safe offline fallbacks).

## Project Structure

```
FocusGrow/
├── app/
│   ├── __init__.py          # Flask application factory (`create_app`), CORS, headers, errors
│   ├── config.py            # Dev / Testing / Production configuration
│   ├── constants.py         # Allowed enums, limits, XP/HP defaults
│   ├── database.py          # Context-managed SQLite, schema, migrations, indexes, atomic XP/HP
│   ├── auth.py              # Signed session tokens (`itsdangerous`) + ownership checks
│   ├── validation.py        # Request & AI-output schema validation
│   ├── services/            # Reusable lazy Groq client + domain services & fallbacks
│   └── routes/              # Flask blueprints (tasks, reflection, notifications, physical, distraction, chatbot, sessions)
├── prompts/
│   ├── __init__.py
│   ├── static_prompt.py
│   └── physical_prompt.py
├── frontend/
│   └── index.html           # Responsive web UI (safe DOM rendering, token auth, voice fallback)
├── tests/                   # Isolated pytest suite (mocked AI, temporary SQLite DB)
├── run.py                   # Development server entry point
├── wsgi.py                  # Production WSGI entry point (`gunicorn wsgi:app`)
├── requirements.txt         # Runtime dependencies (UTF-8)
├── requirements-dev.txt     # Runtime + pytest
├── .env.example
└── pytest.ini
```

## Requirements

- Python 3.11+ (tested on Python 3.14.2)
- Optional: a [Groq](https://console.groq.com/) API key for live AI responses (the app starts cleanly and uses deterministic fallbacks when unset)

## Setup & Local Run

```bash
# 1. Create and activate a virtual environment
python -m venv .venv
# Windows (PowerShell): .venv\Scripts\Activate.ps1
# macOS / Linux:        source .venv/bin/activate

# 2. Install dependencies
pip install -r requirements-dev.txt

# 3. Configure environment variables
cp .env.example .env
# Edit .env as needed (never commit .env)

# 4. Run the development server
python run.py
# or:
flask --app app run
```

Open `http://127.0.0.1:5000` in your browser. The SQLite database is created automatically at `DATABASE_PATH` (defaults to `<project_root>/focusgrow.db`).

## Running Tests

Tests run completely offline without a real Groq API key and use an isolated temporary SQLite database:

```bash
pytest
```

## Environment Variables

| Variable | Default | Description |
| --- | --- | --- |
| `FLASK_ENV` | `development` | `development`, `testing`, or `production` |
| `FLASK_DEBUG` | `false` | Always forced `false` in production |
| `PORT` | `5000` | Port for `python run.py` |
| `SECRET_KEY` | ephemeral random (dev only) | **Required in production** (≥16 chars, non-placeholder) for signed session tokens |
| `SESSION_TOKEN_MAX_AGE` | `2592000` (30d) | Signed token lifetime in seconds |
| `CORS_ORIGINS` | `http://127.0.0.1:5000,http://localhost:5000` | Comma-separated allowed origins (empty in production unless explicitly set) |
| `RATE_LIMIT_ENABLED` | `true` | Enable in-memory per-IP rate limiting (`false` in testing) |
| `RATE_LIMIT_DEFAULT` | `120` | Requests per minute per IP on general `/api/*` routes |
| `RATE_LIMIT_STRICT` | `30` | Requests per minute per IP on auth and AI routes |
| `DATABASE_PATH` | `<project_root>/focusgrow.db` | Absolute or relative SQLite database path |
| `GROQ_API_KEY` | *(empty)* | Optional Groq key; missing key triggers safe fallback mode |
| `GROQ_MODEL` | `llama-3.1-8b-instant` | Groq chat model name |
| `GROQ_TIMEOUT_SECONDS` | `12` | Request timeout (clamped 1–60s) for Groq API calls |

## Authentication & Security

- `POST /api/tasks/create-user` issues an `itsdangerous` signed bearer token stored in browser `localStorage` (`focusgrow_token`) and sent via `Authorization: Bearer <token>` (or `X-User-Token`).
- Protected routes enforce strict user ownership (`403 Forbidden` on cross-user access to tasks, reflections, Pomodoro sessions, and owned chatbot sessions; `401 Unauthorized` on missing, tampered, or expired tokens).
- Responses include `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy: microphone=(self)`, `Content-Security-Policy`, `Cache-Control: no-store` on `/api/*`, and `Strict-Transport-Security` in production.
- All database queries use parameterized SQLite placeholders (`?`) and atomic `BEGIN IMMEDIATE` transactions prevent duplicate XP awards or HP deductions.
- Production mode refuses to boot without a persistent `SECRET_KEY` (≥16 characters, non-placeholder) and forces `DEBUG = False`.

## Voice Input & Notifications

- Voice capture uses the browser `SpeechRecognition` / `webkitSpeechRecognition` API (supported primarily in Chromium browsers over HTTPS or `localhost`). Denied permissions, no-speech events, and unsupported browsers show clear toast messages and fall back to typing.
- Pomodoro and physical-task nudges currently use in-app toast notifications (`role="status" aria-live="polite"`) rather than OS push notifications, so no browser notification permission prompt is required.

## Key API Endpoints

- `GET /health` — Health status (`{"status": "ok", "ai_configured": bool}`)
- `POST /api/tasks/create-user` — Create user profile & return signed bearer `token`
- `GET /api/tasks/get-user` *(auth)* — Current user profile, streak challenge, reflections
- `POST /api/tasks/streak` *(auth)* — Update 21-day habit streak
- `POST /api/tasks/generate` — Convert brain-dump text into validated tasks (AI + fallback)
- `POST /api/tasks/save` *(auth)* — Persist tasks for the authenticated user
- `GET /api/tasks/user/<user_id>` *(auth + owner check)* — List tasks (`?status=pending|completed|skipped`)
- `POST /api/tasks/complete/<task_id>` *(auth + owner check)* — Atomically complete & award XP once
- `POST /api/tasks/skip/<task_id>` *(auth + owner check)* — Atomically skip & deduct HP once
- `POST /api/sessions/start`, `POST /api/sessions/<id>/end`, `GET /api/sessions/task/<task_id>` *(auth + owner check)*
- `POST /api/reflection/analyse`, `/save` *(auth)*, `/submit` *(auth)*, `GET /api/reflection/<user_id>/<date>` *(auth + owner check)*, `GET /api/reflection/<user_id>/all` *(auth + owner check)*
- `POST /api/notifications/generate`, `POST /api/notifications/start`
- `POST /api/physical/nudge`, `POST /api/physical/nudge/timed`
- `POST /api/distraction/break-task`, `POST /api/distraction/verify`, `GET /api/distraction/events` *(auth)*
- `POST /api/chatbot/`, `GET /api/chatbot/history?session_id=...`, `POST /api/chatbot/reset`

## Production Deployment

```bash
FLASK_ENV=production SECRET_KEY=<strong-random-hex> CORS_ORIGINS=https://your-domain.com gunicorn wsgi:app
```

> Note: On Windows, `gunicorn` is not natively supported; use Waitress (`pip install waitress && waitress-serve --port=5000 wsgi:app`) or deploy on Linux.

## Troubleshooting

- **Missing `GROQ_API_KEY` warning on startup**: Expected if you are running offline. All AI features gracefully use deterministic fallbacks.
- **401 Unauthorized on protected routes**: Create a user via onboarding or `POST /api/tasks/create-user` and pass `Authorization: Bearer <token>`.
- **Old SQLite database schema**: `init_db()` safely adds `users.habit_name` and `tasks.priority`, and creates indexes. If migrating from a DB that had duplicate `(user_id, date)` rows in `daily_reflections`, delete the old local DB and restart to create a fresh schema.

## Known Limitations

- **No password/OAuth authentication or server-side token revocation**: Onboarding issues signed `itsdangerous` tokens bound to `user_id`; tokens remain valid until expiry or `SECRET_KEY` rotation.
- **No CSRF cookie layer needed for header tokens**: Because auth uses explicit `Authorization: Bearer` headers (not cookies), browsers do not auto-attach credentials cross-site; switching to cookies later would require CSRF protection.
- **Single-process rate limiter & SQLite**: The built-in rate limiter is in-memory per process and SQLite is suited for single-instance hosting. For multi-worker production scaling, move rate limits to Redis and storage to PostgreSQL.
- **Client-supplied break-task payload**: `/api/distraction/verify` evaluates the `break_task` JSON sent by the client (no XP/privilege is granted directly by this endpoint).
- **Preloaded sample DOM items**: Default example tasks/learnings appear on first load before saving user items; checking unsaved sample tasks updates local UI counters only.
- **Browser compatibility for voice input**: `SpeechRecognition` requires Chromium-based browsers on HTTPS or `localhost` and falls back to typing elsewhere.
- **AI availability**: Live AI responses require a valid `GROQ_API_KEY` and available Groq API quota; otherwise deterministic fallbacks are used.
- **Inline CSP allowance**: `script-src 'unsafe-inline'` and `style-src 'unsafe-inline'` remain because the UI is delivered as a single self-contained HTML file.
