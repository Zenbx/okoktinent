"""Shared OpenAPI / drf-spectacular helpers for OkokTinent microservices."""
from __future__ import annotations

import importlib.util
from typing import Any


def has_spectacular() -> bool:
    """Return True only when drf-spectacular is installed in the runtime environment."""
    return importlib.util.find_spec("drf_spectacular") is not None


def build_installed_apps(service_app: str) -> list[str]:
    """Return minimal INSTALLED_APPS including drf_spectacular when available."""
    apps = [
        "django.contrib.contenttypes",
        "django.contrib.auth",
        "rest_framework",
    ]
    if has_spectacular():
        apps.append("drf_spectacular")
    apps.append(service_app)
    return apps


def exclude_internal_endpoints(endpoints, **_kwargs):
    """Strip internal S2S and health probe endpoints from public Swagger documentation."""
    return [
        (path, path_regex, method, callback)
        for (path, path_regex, method, callback) in endpoints
        if not path.startswith("/internal/")
        and not path.startswith("/health/")
        and path != "/openapi.json"
    ]


_APP_KEY_EXEMPT_PREFIXES = ("/api/v1/webhooks/",)


def require_app_key_everywhere(result, **_kwargs):
    """Rattache AppKeyAuth a chaque operation (sauf webhooks) pour que Swagger UI envoie X-App-Key."""
    for path, methods in result.get("paths", {}).items():
        if path.startswith(_APP_KEY_EXEMPT_PREFIXES):
            continue
        for method, op in methods.items():
            if not isinstance(op, dict) or method not in {"get", "post", "put", "patch", "delete"}:
                continue
            current = op.get("security", [])
            requirements = [{**req, "AppKeyAuth": []} for req in current if req]
            if not current or any(not req for req in current):
                requirements.append({"AppKeyAuth": []})
            op["security"] = requirements
    return result


def build_spectacular_settings(title: str, description: str) -> dict[str, Any]:
    """Return unified drf-spectacular settings with RS256 BearerAuth and X-App-Key AppKeyAuth."""
    return {
        "TITLE": title,
        "DESCRIPTION": description,
        "VERSION": "1.0.0",
        "SERVE_INCLUDE_SCHEMA": False,
        "SERVE_PERMISSIONS": ["rest_framework.permissions.AllowAny"],
        "SERVE_AUTHENTICATION": [],
        "SCHEMA_PATH_PREFIX": r"/api/v1/",
        "PREPROCESSING_HOOKS": ["okok_common.openapi.exclude_internal_endpoints"],
        "APPEND_COMPONENTS": {
            "securitySchemes": {
                "BearerAuth": {
                    "type": "http",
                    "scheme": "bearer",
                    "bearerFormat": "JWT",
                    "description": "Jeton d'accès JWT RS256 obtenu via POST /api/v1/auth/login",
                },
                "AppKeyAuth": {
                    "type": "apiKey",
                    "in": "header",
                    "name": "X-App-Key",
                    "description": "Clé d'application délivrée par l'administrateur (obligatoire sur /api/v1/*).",
                },
            }
        },
        "POSTPROCESSING_HOOKS": ["okok_common.openapi.require_app_key_everywhere"],
        "COMPONENT_SPLIT_REQUEST": True,
    }


def safe_extend_schema(*args, **kwargs):
    """Apply drf_spectacular.utils.extend_schema when installed, else no-op decorator."""
    if not has_spectacular():
        def _noop(func):
            return func

        return _noop
    from drf_spectacular.utils import extend_schema

    return extend_schema(*args, **kwargs)


def build_openapi_urlpatterns() -> list[Any]:
    """Expose /openapi.json on each service when drf-spectacular is installed."""
    if not has_spectacular():
        return []
    from django.urls import path
    from drf_spectacular.views import SpectacularJSONAPIView
    from rest_framework.permissions import AllowAny

    return [
        path(
            "openapi.json",
            SpectacularJSONAPIView.as_view(
                permission_classes=[AllowAny],
                authentication_classes=[],
            ),
            name="openapi-schema",
        )
    ]


if has_spectacular():
    try:
        from drf_spectacular.extensions import OpenApiAuthenticationExtension

        class RS256JWTAuthenticationScheme(OpenApiAuthenticationExtension):
            target_class = "okok_common.auth.RS256JWTAuthentication"
            name = "BearerAuth"

            def get_security_definition(self, auto_schema):
                return {
                    "type": "http",
                    "scheme": "bearer",
                    "bearerFormat": "JWT",
                }
    except Exception:
        pass
