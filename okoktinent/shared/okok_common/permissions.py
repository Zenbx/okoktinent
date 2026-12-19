"""RBAC and internal service-to-service permission classes."""
from __future__ import annotations

import hmac
import os
from rest_framework.permissions import BasePermission


class HasRole(BasePermission):
    """Require authenticated user whose JWT role matches one of allowed_roles."""

    def __init__(self, *allowed_roles: str) -> None:
        self.allowed_roles = {r.upper() for r in allowed_roles}

    def has_permission(self, request, view) -> bool:
        user = getattr(request, "user", None)
        if not user or not getattr(user, "is_authenticated", False):
            return False
        role = getattr(user, "role", "").upper()
        return role in self.allowed_roles


def require_roles(*roles: str) -> type[BasePermission]:
    """Build a DRF permission class enforcing allowed RBAC roles."""
    allowed = {r.upper() for r in roles}

    class _RolePerm(BasePermission):
        def has_permission(self, request, view) -> bool:
            user = getattr(request, "user", None)
            if not user or not getattr(user, "is_authenticated", False):
                return False
            return getattr(user, "role", "").upper() in allowed

    return _RolePerm


class IsInternalService(BasePermission):
    """Authenticate /internal/* requests via signed X-Internal-Service-Token."""

    def has_permission(self, request, view) -> bool:
        expected = os.environ.get("INTERNAL_SERVICE_TOKEN", "")
        provided = request.headers.get("X-Internal-Service-Token", "")
        if not expected or not provided:
            return False
        return hmac.compare_digest(expected.encode("utf-8"), provided.encode("utf-8"))
