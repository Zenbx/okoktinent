"""Settings for Microservice Notification (schema_notification)."""
from __future__ import annotations

import os
from pathlib import Path

from okok_common.openapi import build_installed_apps, build_spectacular_settings
from okok_common.settings_helper import (
    reload_drf_settings,
    build_base_drf_settings,
    build_database_config,
    build_https_security_settings,
    build_logging_config,
    build_redis_client,
    resolve_secret_and_hosts,
)

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY, ALLOWED_HOSTS = resolve_secret_and_hosts("dev-insecure-notif-secret-change-in-prod-please-005")
DEBUG = os.environ.get("DJANGO_DEBUG", "False").lower() == "true"

INSTALLED_APPS = build_installed_apps("notifications")
SPECTACULAR_SETTINGS = build_spectacular_settings(
    "OkokTinent — Notification API",
    "Boîte IN_APP temps réel et gestion des modèles multilingues FR/EN.",
)

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "okok_common.middleware.CorrelationIdMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

DATABASES = build_database_config("schema_notification", BASE_DIR)
REST_FRAMEWORK = build_base_drf_settings()

LANGUAGE_CODE = "fr-fr"
TIME_ZONE = "Africa/Douala"
USE_I18N = True
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
JWT_ISSUER = "okoktinent-auth"

CELERY_BROKER_URL = os.environ.get("REDIS_BROKER_URL", "redis://localhost:6379/0")
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_TASK_ACKS_LATE = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1

OKOK_REDIS_BROKER = build_redis_client("REDIS_BROKER_URL")
OKOK_REDIS_CACHE = build_redis_client("REDIS_CACHE_URL")
LOGGING = build_logging_config()
globals().update(build_https_security_settings())
reload_drf_settings(SPECTACULAR_SETTINGS)
