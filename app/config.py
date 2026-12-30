"""Environment-based configuration for FocusGrow."""

from __future__ import annotations

import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_origins(value: str | None, default: list[str]) -> list[str]:
    if not value or not value.strip():
        return default
    return [o.strip() for o in value.split(",") if o.strip()]


class BaseConfig:
    """Base configuration shared across all environments."""

    ENV = os.getenv("FLASK_ENV", "development").strip().lower()
    DEBUG = False
    TESTING = False
    SECRET_KEY = os.getenv("SECRET_KEY") or secrets.token_hex(32)

    GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
    GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.1-8b-instant").strip()
    GROQ_TIMEOUT_SECONDS = float(os.getenv("GROQ_TIMEOUT_SECONDS", "12"))

    DATABASE_PATH = str(
        Path(os.getenv("DATABASE_PATH") or (BASE_DIR / "focusgrow.db")).expanduser().resolve()
    )
    FRONTEND_DIR = str(BASE_DIR / "frontend")
    CORS_ORIGINS = _parse_origins(
        os.getenv("CORS_ORIGINS"),
        ["http://127.0.0.1:5000", "http://localhost:5000"],
    )
    MAX_CONTENT_LENGTH = 1 * 1024 * 1024  # 1 MB request cap
    SESSION_TOKEN_MAX_AGE = 60 * 60 * 24 * 30  # 30 days


class DevelopmentConfig(BaseConfig):
    """Local development configuration."""

    ENV = "development"
    DEBUG = _parse_bool(os.getenv("FLASK_DEBUG"), default=False)
    CORS_ORIGINS = _parse_origins(
        os.getenv("CORS_ORIGINS"),
        ["http://127.0.0.1:5000", "http://localhost:5000"],
    )


class TestingConfig(BaseConfig):
    """Isolated test configuration."""

    ENV = "testing"
    TESTING = True
    DEBUG = False
    GROQ_API_KEY = ""
    SECRET_KEY = "test-secret-key-not-for-production"
    DATABASE_PATH = str(BASE_DIR / "tests" / ".test_focusgrow.db")
    CORS_ORIGINS = ["http://localhost"]


class ProductionConfig(BaseConfig):
    """Hardened production configuration."""

    ENV = "production"
    DEBUG = False
    TESTING = False
    CORS_ORIGINS = _parse_origins(os.getenv("CORS_ORIGINS"), [])


CONFIG_MAP = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}


def get_config(config_name: str | None = None) -> type[BaseConfig]:
    """Resolve configuration class by explicit name or FLASK_ENV."""
    name = (config_name or os.getenv("FLASK_ENV") or "development").strip().lower()
    return CONFIG_MAP.get(name, DevelopmentConfig)
