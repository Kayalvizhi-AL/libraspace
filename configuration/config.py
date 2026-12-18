"""Environment-based configuration classes for LibraSpace."""

import os
from datetime import timedelta
from dotenv import load_dotenv

# Load variables from .env if present (local development)
BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
load_dotenv(os.path.join(BASE_DIR, ".env"))


def _as_bool(value: str | None, default: bool = False) -> bool:
    """Convert an environment string to boolean safely."""
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


class BaseConfig:
    """Shared defaults across all environments."""

    APP_NAME = "LibraSpace"
    APP_TAGLINE = "Every Book Opens a New World. Find Yours Here."

    # Security & Sessions
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-change-before-production-key")
    WTF_CSRF_ENABLED = _as_bool(os.environ.get("WTF_CSRF_ENABLED"), True)
    WTF_CSRF_TIME_LIMIT = 3600
    SESSION_COOKIE_NAME = "libraspace_session"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _as_bool(os.environ.get("SESSION_COOKIE_SECURE"), False)
    PERMANENT_SESSION_LIFETIME = timedelta(days=7)
    REMEMBER_COOKIE_DURATION = timedelta(days=14)

    # Rate Limiting
    RATELIMIT_STORAGE_URI = os.environ.get("RATELIMIT_STORAGE_URI", "memory://")
    RATELIMIT_HEADERS_ENABLED = True

    # MySQL Database Settings
    DB_HOST = os.environ.get("DB_HOST", "127.0.0.1")
    DB_PORT = int(os.environ.get("DB_PORT", 3306))
    DB_NAME = os.environ.get("DB_NAME", "libraspace_db")
    DB_USER = os.environ.get("DB_USER", "root")
    DB_PASSWORD = os.environ.get("DB_PASSWORD", "")
    DB_CHARSET = "utf8mb4"
    DB_SSL_ENABLED = _as_bool(os.environ.get("DB_SSL_ENABLED"), False)
    DB_SSL_CA = os.environ.get("DB_SSL_CA") or None

    # Library Operational Defaults
    DEFAULT_MAX_BORROW_LIMIT = int(os.environ.get("DEFAULT_MAX_BORROW_LIMIT", 5))
    DEFAULT_LOAN_DAYS = int(os.environ.get("DEFAULT_LOAN_DAYS", 14))
    DEFAULT_MAX_RENEWALS = int(os.environ.get("DEFAULT_MAX_RENEWALS", 2))
    DEFAULT_FINE_PER_DAY = float(os.environ.get("DEFAULT_FINE_PER_DAY", 5.0))
    DEFAULT_CURRENCY_SYMBOL = os.environ.get("DEFAULT_CURRENCY_SYMBOL", "₹")

    # Pagination & Uploads
    BOOKS_PER_PAGE = 12
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024  # 5 MB limit


class DevelopmentConfig(BaseConfig):
    """Local development settings."""

    DEBUG = True
    TESTING = False


class TestingConfig(BaseConfig):
    """Automated testing settings."""

    DEBUG = False
    TESTING = True
    WTF_CSRF_ENABLED = False
    RATELIMIT_ENABLED = False
    DB_NAME = os.environ.get("TEST_DB_NAME", "libraspace_test_db")


class ProductionConfig(BaseConfig):
    """Hardened production settings."""

    DEBUG = False
    TESTING = False
    SESSION_COOKIE_SECURE = _as_bool(os.environ.get("SESSION_COOKIE_SECURE"), True)


CONFIG_MAP = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}


def get_config(env_name: str | None = None):
    """Return the configuration class matching the active environment."""
    active = (env_name or os.environ.get("FLASK_ENV", "development")).strip().lower()
    return CONFIG_MAP.get(active, DevelopmentConfig)
