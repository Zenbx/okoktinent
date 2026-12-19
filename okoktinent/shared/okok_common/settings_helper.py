"""Common Django settings helpers, PostgreSQL schema routing, logging, and health endpoints."""
from __future__ import annotations

import os
from typing import Any

from django.core.exceptions import ImproperlyConfigured
from django.db import connections
from django.http import JsonResponse


def build_base_drf_settings(extra_auth: list[str] | None = None) -> dict[str, Any]:
    auth_classes = ["okok_common.auth.RS256JWTAuthentication"]
    if extra_auth:
        auth_classes.extend(extra_auth)
    return {
        "DEFAULT_AUTHENTICATION_CLASSES": auth_classes,
        "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
        "EXCEPTION_HANDLER": "okok_common.exceptions.rfc7807_exception_handler",
        "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
        "UNAUTHENTICATED_USER": None,
    }


def resolve_secret_and_hosts(default_dev_secret: str) -> tuple[str, list[str]]:
    """Enforce explicit SECRET_KEY and ALLOWED_HOSTS in production while staying ergonomic locally."""
    env = os.environ.get("DJANGO_ENV", "development").lower()
    secret = os.environ.get("DJANGO_SECRET_KEY", "")
    hosts_raw = os.environ.get("DJANGO_ALLOWED_HOSTS", "")
    if env == "production":
        if not secret or secret.startswith("dev-insecure"):
            raise ImproperlyConfigured("DJANGO_SECRET_KEY sécurisée requise en production.")
        if not hosts_raw or "*" in hosts_raw:
            raise ImproperlyConfigured("DJANGO_ALLOWED_HOSTS explicite (sans '*') requis en production.")
    return (
        secret or default_dev_secret,
        [h.strip() for h in (hosts_raw or "localhost,127.0.0.1,*").split(",") if h.strip()],
    )


def build_logging_config() -> dict[str, Any]:
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "filters": {
            "pii_redaction": {"()": "okok_common.middleware.PIIRedactionFilter"},
        },
        "handlers": {
            "console": {
                "class": "logging.StreamHandler",
                "filters": ["pii_redaction"],
            }
        },
        "root": {"handlers": ["console"], "level": "INFO"},
    }


def build_database_config(default_schema: str, base_dir: Any) -> dict[str, Any]:
    """Use isolated PostgreSQL schema when POSTGRES_HOST is set, else isolated SQLite for unit tests."""
    pg_host = os.environ.get("POSTGRES_HOST", "")
    if pg_host and os.environ.get("USE_SQLITE_FOR_TESTS", "0") != "1":
        schema = os.environ.get("DB_SCHEMA", default_schema)
        return {
            "default": {
                "ENGINE": "django.db.backends.postgresql",
                "NAME": os.environ.get("POSTGRES_DB", "okoktinent"),
                "USER": os.environ.get("POSTGRES_USER", "postgres"),
                "PASSWORD": os.environ.get("POSTGRES_PASSWORD", ""),
                "HOST": pg_host,
                "PORT": os.environ.get("POSTGRES_PORT", "5432"),
                "OPTIONS": {
                    "options": f"-c search_path={schema},public",
                },
                "CONN_MAX_AGE": 60,
            }
        }
    return {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": base_dir / "db_test.sqlite3" if os.environ.get("DJANGO_ENV") != "test" else ":memory:",
        }
    }


def build_redis_client(env_var: str):
    url = os.environ.get(env_var, "")
    if not url:
        return None
    try:
        import redis

        return redis.Redis.from_url(url, decode_responses=True, socket_connect_timeout=1.5, socket_timeout=1.5)
    except Exception:
        return None


def health_live(_request):
    return JsonResponse({"status": "alive"})


def health_ready(_request):
    try:
        connections["default"].ensure_connection()
        return JsonResponse({"status": "ready"})
    except Exception as exc:
        return JsonResponse({"status": "not_ready", "error": str(exc)}, status=503)
