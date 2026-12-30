"""FocusGrow Flask application factory."""

from __future__ import annotations

import logging
import time
from collections import defaultdict, deque
from pathlib import Path
from threading import Lock

from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
from werkzeug.exceptions import HTTPException

from app.config import get_config
from app.database import init_db
from app.services.ai_client import is_groq_configured
from app.validation import ValidationError

logger = logging.getLogger(__name__)

_STRICT_RATE_PREFIXES = (
    "/api/tasks/create-user",
    "/api/tasks/generate",
    "/api/reflection/analyse",
    "/api/reflection/submit",
    "/api/notifications/",
    "/api/distraction/break-task",
    "/api/chatbot/",
)

_CSP_POLICY = (
    "default-src 'self'; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "font-src 'self' https://fonts.gstatic.com; "
    "script-src 'self'; "
    "img-src 'self' data:; "
    "connect-src 'self'; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "frame-ancestors 'none'"
)


def _configure_logging(debug: bool) -> None:
    level = logging.DEBUG if debug else logging.INFO
    if not logging.getLogger().handlers:
        logging.basicConfig(
            level=level,
            format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        )


def _create_rate_limiter():
    """Lightweight per-IP sliding-window rate limiter (single-process)."""
    buckets: dict[str, deque[float]] = defaultdict(deque)
    lock = Lock()

    def check(key: str, limit: int, window_secs: int) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - window_secs
        with lock:
            dq = buckets[key]
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= limit:
                retry_after = max(1, int(window_secs - (now - dq[0])) + 1)
                return False, retry_after
            dq.append(now)
            # Opportunistic cleanup when dict grows large
            if len(buckets) > 5000:
                stale = [k for k, v in buckets.items() if not v or v[-1] <= cutoff]
                for k in stale:
                    del buckets[k]
        return True, 0

    return check


def create_app(config_name: str | None = None) -> Flask:
    """Create and configure the FocusGrow Flask application."""
    cfg = get_config(config_name)
    static_dir = Path(cfg.FRONTEND_DIR) / "static"
    app = Flask(__name__, static_folder=str(static_dir), static_url_path="/static")
    app.config.from_object(cfg)

    _configure_logging(bool(app.config.get("DEBUG")))

    # Restrict CORS to configured origins only
    cors_origins = app.config.get("CORS_ORIGINS") or []
    CORS(
        app,
        resources={r"/api/*": {"origins": cors_origins}},
        supports_credentials=False,
        allow_headers=["Content-Type", "Authorization", "X-User-Token"],
        methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    )

    with app.app_context():
        if not is_groq_configured():
            logger.warning(
                "GROQ_API_KEY is not configured — AI features will use safe local fallbacks."
            )

    rate_check = _create_rate_limiter()

    @app.before_request
    def enforce_rate_limit():
        if not app.config.get("RATE_LIMIT_ENABLED", True):
            return None
        if request.method == "OPTIONS" or not request.path.startswith("/api/"):
            return None
        client_ip = request.headers.get("X-Forwarded-For", request.remote_addr or "unknown")
        client_ip = client_ip.split(",")[0].strip() or "unknown"
        is_strict = request.path.startswith(_STRICT_RATE_PREFIXES)
        limit = int(
            app.config.get("RATE_LIMIT_STRICT", 30)
            if is_strict
            else app.config.get("RATE_LIMIT_DEFAULT", 120)
        )
        window = int(app.config.get("RATE_LIMIT_WINDOW_SECONDS", 60))
        bucket_key = f"{client_ip}:{'strict' if is_strict else 'default'}"
        allowed, retry_after = rate_check(bucket_key, limit, window)
        if not allowed:
            resp = jsonify({"error": "Too many requests. Please slow down."})
            resp.status_code = 429
            resp.headers["Retry-After"] = str(retry_after)
            return resp
        return None

    # Register blueprints
    from app.routes.chatbot import chatbot_bp
    from app.routes.distraction import distraction_bp
    from app.routes.notification import notifications_bp
    from app.routes.physical import physical_bp
    from app.routes.reflection import reflection_bp
    from app.routes.sessions import sessions_bp
    from app.routes.tasks import tasks_bp

    app.register_blueprint(tasks_bp, url_prefix="/api/tasks")
    app.register_blueprint(reflection_bp, url_prefix="/api/reflection")
    app.register_blueprint(notifications_bp, url_prefix="/api/notifications")
    app.register_blueprint(physical_bp, url_prefix="/api/physical")
    app.register_blueprint(distraction_bp, url_prefix="/api/distraction")
    app.register_blueprint(chatbot_bp, url_prefix="/api/chatbot")
    app.register_blueprint(sessions_bp, url_prefix="/api/sessions")

    @app.after_request
    def add_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "microphone=(self)")
        response.headers.setdefault("Content-Security-Policy", _CSP_POLICY)
        if request.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        if app.config.get("ENV") == "production":
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return response

    @app.errorhandler(ValidationError)
    def handle_validation_error(err: ValidationError):
        return jsonify({"error": str(err)}), 400

    @app.errorhandler(400)
    def handle_400(_err):
        return jsonify({"error": "Bad request"}), 400

    @app.errorhandler(401)
    def handle_401(_err):
        return jsonify({"error": "Unauthorized"}), 401

    @app.errorhandler(403)
    def handle_403(_err):
        return jsonify({"error": "Forbidden"}), 403

    @app.errorhandler(404)
    def handle_404(_err):
        return jsonify({"error": "Resource not found"}), 404

    @app.errorhandler(413)
    def handle_413(_err):
        return jsonify({"error": "Request payload too large"}), 413

    @app.errorhandler(422)
    def handle_422(_err):
        return jsonify({"error": "Unprocessable entity"}), 422

    @app.errorhandler(429)
    def handle_429(_err):
        return jsonify({"error": "Too many requests"}), 429

    @app.errorhandler(Exception)
    def handle_unexpected_error(err: Exception):
        if isinstance(err, HTTPException):
            return jsonify({"error": err.description or "HTTP error"}), err.code or 500
        logger.exception("Unhandled server error: %s", type(err).__name__)
        return jsonify({"error": "An internal server error occurred"}), 500

    @app.route("/health", methods=["GET"])
    def health():
        """Health check endpoint."""
        with app.app_context():
            ai_ready = is_groq_configured()
        return jsonify({"status": "ok", "ai_configured": ai_ready}), 200

    @app.route("/", methods=["GET"])
    def index():
        """Serve the FocusGrow frontend."""
        frontend_dir = Path(app.config["FRONTEND_DIR"])
        return send_from_directory(str(frontend_dir), "index.html")

    with app.app_context():
        init_db(app.config["DATABASE_PATH"])

    return app
