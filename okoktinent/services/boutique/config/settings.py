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
SECRET_KEY, ALLOWED_HOSTS = resolve_secret_and_hosts("dev-insecure-boutique-secret-change-in-prod-002")
DEBUG = os.environ.get("DJANGO_DEBUG", "False").lower() == "true"

INSTALLED_APPS = build_installed_apps("shop")
SPECTACULAR_SETTINGS = build_spectacular_settings(
    "OkokTinent — Boutique API",
    "Menus, produits, promotions, panier hybride, commandes, avis et tableaux de bord.",
)

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "okok_common.middleware.CorrelationIdMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
DATABASES = build_database_config("schema_boutique", BASE_DIR)
REST_FRAMEWORK = build_base_drf_settings()

LANGUAGE_CODE = "fr-fr"
TIME_ZONE = "Africa/Douala"
USE_I18N = True
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
JWT_ISSUER = "okoktinent-auth"

AUTH_INTERNAL_URL = os.environ.get("AUTH_INTERNAL_URL", "http://auth:8000/internal")
LIVRAISON_INTERNAL_URL = os.environ.get("LIVRAISON_INTERNAL_URL", "http://livraison:8000/internal")
PAIEMENT_INTERNAL_URL = os.environ.get("PAIEMENT_INTERNAL_URL", "http://paiement:8000/internal")
ORDER_WINDOW_ENABLED = os.environ.get("ORDER_WINDOW_ENABLED", "false").lower() == "true"
OKOK_REDIS_BROKER = build_redis_client("REDIS_BROKER_URL")
OKOK_REDIS_CACHE = build_redis_client("REDIS_CACHE_URL")
LOGGING = build_logging_config()

# Images (voir okok_common/media.py) : volume Docker dedie, servi directement par Nginx sous /media/produits.
MEDIA_ROOT = os.environ.get("MEDIA_ROOT") or str(BASE_DIR / "media")
MEDIA_URL_PREFIX = "/media/produits"
globals().update(build_https_security_settings())
reload_drf_settings(SPECTACULAR_SETTINGS)
