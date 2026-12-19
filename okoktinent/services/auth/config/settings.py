"""Settings for Microservice Auth (schema_auth)."""
from __future__ import annotations

import os
from pathlib import Path

from okok_common.settings_helper import (
    build_base_drf_settings,
    build_database_config,
    build_logging_config,
    build_redis_client,
    resolve_secret_and_hosts,
)

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY, ALLOWED_HOSTS = resolve_secret_and_hosts("dev-insecure-auth-secret-change-in-prod-please-001")
DEBUG = os.environ.get("DJANGO_DEBUG", "False").lower() == "true"

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "rest_framework",
    "accounts",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "okok_common.middleware.CorrelationIdMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

DATABASES = build_database_config("schema_auth", BASE_DIR)
REST_FRAMEWORK = build_base_drf_settings()

LANGUAGE_CODE = "fr-fr"
TIME_ZONE = "Africa/Douala"
USE_I18N = True
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]

JWT_ISSUER = "okoktinent-auth"
JWT_ACCESS_TTL_MIN = 15
JWT_REFRESH_TTL_DAYS = 7
INACTIVITY_TIMEOUT_MIN = 30

BOUTIQUE_INTERNAL_URL = os.environ.get("BOUTIQUE_INTERNAL_URL", "http://boutique:8000/internal")
LIVRAISON_INTERNAL_URL = os.environ.get("LIVRAISON_INTERNAL_URL", "http://livraison:8000/internal")

OKOK_REDIS_BROKER = build_redis_client("REDIS_BROKER_URL")
OKOK_REDIS_CACHE = build_redis_client("REDIS_CACHE_URL")

LOGGING = build_logging_config()
