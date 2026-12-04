"""
Settings for the Reign of Fortune prototype.

Database configuration is environment driven so the same code runs on
SQLite for local tests and Supabase Postgres for the hosted client review.
Copy ``.env.example`` to ``.env`` and fill in the pooler password.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from urllib.parse import unquote, urlparse

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_env(path: Path) -> None:
    """Minimal .env reader: KEY=VALUE lines, # comments, quoted values."""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, value)


_load_env(BASE_DIR / ".env")

# Prototype only - override with DJANGO_SECRET_KEY before a public deployment.
SECRET_KEY = os.environ.get(
    "DJANGO_SECRET_KEY",
    "django-insecure-reign-of-fortune-prototype-do-not-ship",
)

DEBUG = os.environ.get("DJANGO_DEBUG", "1") not in ("0", "false", "False")

ALLOWED_HOSTS = [host for host in os.environ.get("DJANGO_ALLOWED_HOSTS", "*").split(",") if host]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "game",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "reign.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "django.template.context_processors.csrf",
                "game.context_processors.realm",
            ],
        },
    },
]

WSGI_APPLICATION = "reign.wsgi.application"


# --------------------------------------------------------------------------- #
# Database: Supabase Postgres when configured, SQLite otherwise.
# --------------------------------------------------------------------------- #

def _postgres_from_url(url: str) -> dict:
    parsed = urlparse(url)
    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": (parsed.path or "/postgres").lstrip("/") or "postgres",
        "USER": unquote(parsed.username or ""),
        "PASSWORD": unquote(parsed.password or ""),
        "HOST": parsed.hostname or "",
        "PORT": parsed.port or 5432,
        "CONN_MAX_AGE": 0,  # the connection pool owns warm connections
        "CONN_HEALTH_CHECKS": False,
        "OPTIONS": {
            "sslmode": os.environ.get("DB_SSLMODE", "require"),
            # Keep a handful of warm pooler connections. The dev server (and
            # any threaded worker) otherwise pays a fresh TCP + TLS handshake
            # in every new thread, which dwarfs the query itself.
            "pool": {
                "min_size": int(os.environ.get("DB_POOL_MIN", "1")),
                "max_size": int(os.environ.get("DB_POOL_MAX", "4")),
                "timeout": 10,
            },
        },
        # Safe with PgBouncer / the Supabase pooler.
        "DISABLE_SERVER_SIDE_CURSORS": True,
    }


def _postgres_from_parts() -> dict:
    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("DB_NAME", "postgres"),
        "USER": os.environ.get("DB_USER", ""),
        "PASSWORD": os.environ.get("DB_PASSWORD", ""),
        "HOST": os.environ.get("DB_HOST", ""),
        "PORT": os.environ.get("DB_PORT", "5432"),
        "CONN_MAX_AGE": 0,  # the connection pool owns warm connections
        "CONN_HEALTH_CHECKS": False,
        "OPTIONS": {
            "sslmode": os.environ.get("DB_SSLMODE", "require"),
            "pool": {
                "min_size": int(os.environ.get("DB_POOL_MIN", "1")),
                "max_size": int(os.environ.get("DB_POOL_MAX", "4")),
                "timeout": 10,
            },
        },
        "DISABLE_SERVER_SIDE_CURSORS": True,
    }


def _flag(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in {"1", "true", "yes", "on"}


def _database_config() -> tuple[dict, bool]:
    """Return (DATABASES["default"], whether Supabase/Postgres is active)."""
    placeholder = "[YOUR-DATABASE-PASSWORD]"
    sqlite = {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }

    # Never create a test database on the hosted Postgres by accident: it would
    # hit the real pooler. Opt in with DJANGO_TEST_POSTGRES=1.
    if _flag("DJANGO_FORCE_SQLITE") or (
        "test" in sys.argv and not _flag("DJANGO_TEST_POSTGRES")
    ):
        return sqlite, False

    # Prefer the split values: passwords may contain URL-reserved characters
    # such as "#", which would otherwise truncate a DATABASE_URL as a fragment.
    password = os.environ.get("DB_PASSWORD", "").strip()
    host = os.environ.get("DB_HOST", "").strip()
    user = os.environ.get("DB_USER", "").strip()
    if host and user and password and placeholder not in password:
        return _postgres_from_parts(), True

    url = os.environ.get("DATABASE_URL", "").strip()
    if url and placeholder not in url:
        return _postgres_from_url(url), True

    return sqlite, False


DATABASES = {"default": _database_config()[0]}
USING_SUPABASE = _database_config()[1]

AUTHENTICATION_BACKENDS = ["game.auth_backend.RealmModelBackend"]

# The demo runs on the Supabase pooler from outside its region, so every extra
# database round trip is felt. Signed-cookie sessions remove one query per
# request; password hashing is tuned down from Django's default 1.5M PBKDF2
# rounds to keep registration responsive. Raise both before taking real money.
SESSION_ENGINE = "django.contrib.sessions.backends.signed_cookies"

PASSWORD_HASHERS = ["game.hashers.TunedPBKDF2PasswordHasher"]

AUTH_PASSWORD_VALIDATORS = []

LANGUAGE_CODE = "en-ph"
TIME_ZONE = "Asia/Manila"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "game" / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "game:sign_in"
LOGIN_REDIRECT_URL = "game:menu"
LOGOUT_REDIRECT_URL = "game:splash"

# Auth is handled on the landing page. Keep the session across refreshes so a
# signed-in cultivator is not bounced back to the auth modal.
SESSION_EXPIRE_AT_BROWSER_CLOSE = False

SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = False  # the slot page reads the token from a meta tag
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"

# Beta-only affordances: the forced-outcome tester on the play screen.
# Off whenever DEBUG is off, so it can never reach a real deployment.
BETA_TOOLS = DEBUG
