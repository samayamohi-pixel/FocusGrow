"""Environment-based configuration for FocusGrow."""

from __future__ import annotations

import logging
import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

MIN_PRODUCTION_SECRET_LEN = 16


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_origins(value: str | None, default: list[str]) -> list[str]:
    if not value or not value.strip():
        return list(default)
    return [o.strip() for o in value.split(",") if o.strip()]


def _parse_float(value: str | None, default: float) -> float:
    if value is None or not value.strip():
        return default
    try:
        return float(value)
    except ValueError:
        return default


def _parse_int(value: str | None, default: int, min_val: int = 1) -> int:
    if value is None or not value.strip():
        return default
    try:
        return max(min_val, int(value))
    except ValueError:
        return default


def _resolve_db_path() -> str:
    raw = os.getenv("DATABASE_PATH", "").strip()
    if raw:
        return str(Path(raw).expanduser().resolve())
    if os.getenv("VERCEL"):
        logger.warning(
            "Using ephemeral SQLite at /tmp/focusgrow.db on Vercel (DEMO ONLY — data is not persistent across invocations or redeploys)."
        )
        return "/tmp/focusgrow.db"
    return str((BASE_DIR / "focusgrow.db").resolve())


class BaseConfig:
    """Base configuration shared across all environments."""

    ENV = "development"
    DEBUG = False
    TESTING = False
    SECRET_KEY = ""

    GROQ_API_KEY = ""
    GROQ_MODEL = "llama-3.1-8b-instant"
    GROQ_TIMEOUT_SECONDS = 12.0

    DATABASE_PATH = str((BASE_DIR / "focusgrow.db").resolve())
    DATABASE_URL = ""  # Optional future PostgreSQL DSN; active backend is SQLite
    FRONTEND_DIR = str(BASE_DIR / "frontend")
    CORS_ORIGINS: list[str] = ["http://127.0.0.1:5000", "http://localhost:5000"]
    MAX_CONTENT_LENGTH = 1 * 1024 * 1024  # 1 MB request cap
    SESSION_TOKEN_MAX_AGE = 60 * 60 * 24 * 30  # 30 days

    RATE_LIMIT_ENABLED = True
    RATE_LIMIT_BACKEND = "memory"  # "memory" | "redis"
    RATE_LIMIT_REDIS_URL = ""
    RATE_LIMIT_WINDOW_SECONDS = 60
    RATE_LIMIT_DEFAULT = 120
    RATE_LIMIT_STRICT = 30  # auth/AI endpoints


class DevelopmentConfig(BaseConfig):
    """Local development configuration."""

    ENV = "development"


class TestingConfig(BaseConfig):
    """Isolated test configuration."""

    ENV = "testing"
    TESTING = True
    DEBUG = False
    GROQ_API_KEY = ""
    SECRET_KEY = "test-secret-key-not-for-production"
    DATABASE_PATH = str(BASE_DIR / "tests" / ".test_focusgrow.db")
    CORS_ORIGINS = ["http://localhost"]
    RATE_LIMIT_ENABLED = False


class StagingConfig(BaseConfig):
    """Staging configuration with explicit CORS and non-debug runtime."""

    ENV = "staging"
    DEBUG = False
    TESTING = False
    CORS_ORIGINS = []


class ProductionConfig(BaseConfig):
    """Hardened production configuration."""

    ENV = "production"
    DEBUG = False
    TESTING = False
    CORS_ORIGINS = []


CONFIG_MAP: dict[str, type[BaseConfig]] = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "staging": StagingConfig,
    "production": ProductionConfig,
}


def get_config(config_name: str | None = None) -> BaseConfig:
    """Build a configuration instance dynamically from current environment variables."""
    name = (
        config_name or os.getenv("FLASK_ENV") or os.getenv("ENV") or "development"
    ).strip().lower()
    cls = CONFIG_MAP.get(name, DevelopmentConfig)
    cfg = cls()

    if name == "testing":
        env_db = os.getenv("DATABASE_PATH", "").strip()
        cfg.DATABASE_PATH = (
            str(Path(env_db).expanduser().resolve())
            if env_db
            else str((BASE_DIR / "tests" / ".test_focusgrow.db").resolve())
        )
        cfg.GROQ_API_KEY = ""
        cfg.SECRET_KEY = "test-secret-key-not-for-production"
        cfg.DEBUG = False
        cfg.TESTING = True
        cfg.CORS_ORIGINS = _parse_origins(os.getenv("CORS_ORIGINS"), ["http://localhost"])
        cfg.RATE_LIMIT_ENABLED = False
        return cfg

    cfg.GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
    cfg.GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.1-8b-instant").strip() or "llama-3.1-8b-instant"
    cfg.GROQ_TIMEOUT_SECONDS = _parse_float(os.getenv("GROQ_TIMEOUT_SECONDS"), 12.0)
    cfg.DATABASE_PATH = _resolve_db_path()
    cfg.DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
    cfg.SESSION_TOKEN_MAX_AGE = _parse_int(os.getenv("SESSION_TOKEN_MAX_AGE"), 60 * 60 * 24 * 30, 60)
    cfg.RATE_LIMIT_ENABLED = _parse_bool(os.getenv("RATE_LIMIT_ENABLED"), default=True)
    cfg.RATE_LIMIT_BACKEND = os.getenv("RATE_LIMIT_BACKEND", "memory").strip().lower() or "memory"
    cfg.RATE_LIMIT_REDIS_URL = os.getenv("RATE_LIMIT_REDIS_URL", "").strip()
    cfg.RATE_LIMIT_DEFAULT = _parse_int(os.getenv("RATE_LIMIT_DEFAULT"), 120, 1)
    cfg.RATE_LIMIT_STRICT = _parse_int(os.getenv("RATE_LIMIT_STRICT"), 30, 1)

    if name == "production":
        env_secret = os.getenv("SECRET_KEY", "").strip()
        if not env_secret or len(env_secret) < MIN_PRODUCTION_SECRET_LEN:
            raise RuntimeError(
                f"SECRET_KEY must be set to a persistent value of at least {MIN_PRODUCTION_SECRET_LEN} characters in production."
            )
        if env_secret.lower().startswith("change-me") or env_secret == "test-secret-key-not-for-production":
            raise RuntimeError("SECRET_KEY must not use a placeholder or test value in production.")
        cfg.SECRET_KEY = env_secret
        cfg.DEBUG = False
        cfg.TESTING = False
        cfg.CORS_ORIGINS = _parse_origins(os.getenv("CORS_ORIGINS"), [])
        if "*" in cfg.CORS_ORIGINS:
            raise RuntimeError("Wildcard '*' in CORS_ORIGINS is not allowed in production.")
    elif name == "staging":
        cfg.SECRET_KEY = os.getenv("SECRET_KEY", "").strip() or secrets.token_hex(32)
        cfg.DEBUG = False
        cfg.TESTING = False
        cfg.CORS_ORIGINS = _parse_origins(os.getenv("CORS_ORIGINS"), [])
        if "*" in cfg.CORS_ORIGINS:
            logger.warning("Wildcard '*' in CORS_ORIGINS is insecure in staging.")
    else:
        cfg.SECRET_KEY = os.getenv("SECRET_KEY", "").strip() or secrets.token_hex(32)
        cfg.DEBUG = _parse_bool(os.getenv("FLASK_DEBUG"), default=False)
        cfg.CORS_ORIGINS = _parse_origins(
            os.getenv("CORS_ORIGINS"),
            ["http://127.0.0.1:5000", "http://localhost:5000"],
        )

    return cfg
