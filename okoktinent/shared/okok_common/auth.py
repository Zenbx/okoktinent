"""Stateless JWT RS256 authentication with Redis blacklist and ADR-003 degradation policy."""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import Any

import jwt
from django.conf import settings
from rest_framework.authentication import BaseAuthentication

from .exceptions import ServiceUnavailableProblem, UnauthorizedProblem

logger = logging.getLogger("okok.auth")

_CACHED_PUBLIC_KEY: str | None = None


def load_jwt_public_key() -> str:
    global _CACHED_PUBLIC_KEY
    setting_val = getattr(settings, "JWT_PUBLIC_KEY", "")
    if setting_val:
        return setting_val
    if _CACHED_PUBLIC_KEY:
        return _CACHED_PUBLIC_KEY
    env_pem = os.environ.get("JWT_PUBLIC_KEY_PEM", "").strip()
    if env_pem:
        _CACHED_PUBLIC_KEY = env_pem.replace("\\n", "\n")
        return _CACHED_PUBLIC_KEY
    key_file = os.environ.get("JWT_PUBLIC_KEY_FILE", "")
    if key_file and os.path.exists(key_file):
        with open(key_file, "r", encoding="utf-8") as fh:
            _CACHED_PUBLIC_KEY = fh.read()
            return _CACHED_PUBLIC_KEY
    raise UnauthorizedProblem("Clé publique JWT non configurée.")


def _redis_unavailable_allowed() -> bool:
    return (
        os.environ.get("USE_SQLITE_FOR_TESTS", "0") == "1"
        or os.environ.get("DJANGO_ENV", "") == "test"
    )


def is_jti_revoked(
    jti: str,
    *,
    fail_closed: bool,
    user_id: str = "",
    iat: int | float | None = None,
) -> bool:
    """Check Redis revocation list and user-level cutoff applying ADR-003."""
    if not jti:
        return False
    redis_client = getattr(settings, "OKOK_REDIS_CACHE", None)
    if redis_client is None:
        if fail_closed and not _redis_unavailable_allowed():
            raise ServiceUnavailableProblem(
                "Service d'autorisation temporairement indisponible (Redis non initialisé)."
            )
        return False
    try:
        if redis_client.exists(f"jwt:revoked:{jti}"):
            return True
        if user_id:
            revoked_after = redis_client.get(f"jwt:user_revoked_after:{user_id}")
            if revoked_after is not None:
                if iat is None or float(iat) <= float(revoked_after):
                    return True
        return False
    except Exception as exc:
        logger.warning("Redis blacklist unavailable fail_closed=%s err=%s", fail_closed, exc)
        if fail_closed:
            raise ServiceUnavailableProblem(
                "Service d'autorisation temporairement indisponible (politique fail-closed)."
            ) from exc
        return False


@dataclass(frozen=True)
class AuthenticatedPrincipal:
    """Stateless user identity decoded from RS256 JWT."""

    id: str
    role: str
    jti: str
    lang: str = "fr"

    @property
    def is_authenticated(self) -> bool:
        return True

    @property
    def pk(self) -> str:
        return self.id


class RS256JWTAuthentication(BaseAuthentication):
    """Authenticate Bearer RS256 access tokens against public key + Redis revocation."""

    SENSITIVE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}

    def authenticate(self, request) -> tuple[AuthenticatedPrincipal, dict[str, Any]] | None:
        header = request.headers.get("Authorization", "")
        if not header:
            return None
        parts = header.split()
        if len(parts) != 2 or parts[0].lower() != "bearer":
            raise UnauthorizedProblem("En-tête Authorization Bearer invalide.")
        token = parts[1]
        try:
            pub_key = load_jwt_public_key()
            claims = jwt.decode(
                token,
                pub_key,
                algorithms=["RS256"],
                issuer=getattr(settings, "JWT_ISSUER", "okoktinent-auth"),
                options={"require": ["exp", "sub", "role", "jti", "token_type"]},
            )
        except jwt.ExpiredSignatureError as exc:
            raise UnauthorizedProblem("Jeton d'accès expiré.") from exc
        except jwt.InvalidTokenError as exc:
            raise UnauthorizedProblem("Jeton d'accès invalide.") from exc

        if claims.get("token_type") != "access":
            raise UnauthorizedProblem("Type de jeton incorrect.")

        fail_closed = request.method.upper() in self.SENSITIVE_METHODS or "/paiements" in request.path
        if is_jti_revoked(
            str(claims["jti"]),
            fail_closed=fail_closed,
            user_id=str(claims["sub"]),
            iat=claims.get("iat"),
        ):
            raise UnauthorizedProblem("Session révoquée.")

        principal = AuthenticatedPrincipal(
            id=str(claims["sub"]),
            role=str(claims["role"]),
            jti=str(claims["jti"]),
            lang=str(claims.get("lang", "fr")),
        )
        return (principal, claims)
