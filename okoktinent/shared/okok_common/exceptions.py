"""RFC 7807 Problem Details exceptions, global DRF handler, and safe input parsers."""
from __future__ import annotations

import logging
import uuid
from decimal import Decimal, InvalidOperation
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import status
from rest_framework.exceptions import (
    AuthenticationFailed,
    NotAuthenticated,
    NotFound,
    PermissionDenied,
    Throttled,
    ValidationError,
)
from rest_framework.response import Response

logger = logging.getLogger("okok.errors")


class AppProblemError(Exception):
    """Base domain error mapped directly to RFC 7807 application/problem+json."""

    status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR
    error_type: str = "https://okoktinent.cm/errors/internal-error"
    title: str = "Internal Server Error"

    def __init__(
        self,
        detail: str,
        *,
        status_code: int | None = None,
        error_type: str | None = None,
        title: str | None = None,
        errors: list[dict[str, Any]] | None = None,
        retry_after: int | None = None,
    ) -> None:
        super().__init__(detail)
        self.detail = detail
        if status_code is not None:
            self.status_code = status_code
        if error_type is not None:
            self.error_type = error_type
        if title is not None:
            self.title = title
        self.errors = errors
        self.retry_after = retry_after


class BadRequestProblem(AppProblemError):
    status_code = status.HTTP_400_BAD_REQUEST
    error_type = "https://okoktinent.cm/errors/bad-request"
    title = "Bad Request"


class UnauthorizedProblem(AppProblemError):
    status_code = status.HTTP_401_UNAUTHORIZED
    error_type = "https://okoktinent.cm/errors/unauthorized"
    title = "Unauthorized"


class ForbiddenProblem(AppProblemError):
    status_code = status.HTTP_403_FORBIDDEN
    error_type = "https://okoktinent.cm/errors/forbidden"
    title = "Forbidden"


class NotFoundProblem(AppProblemError):
    status_code = status.HTTP_404_NOT_FOUND
    error_type = "https://okoktinent.cm/errors/not-found"
    title = "Not Found"


class ConflictProblem(AppProblemError):
    status_code = status.HTTP_409_CONFLICT
    error_type = "https://okoktinent.cm/errors/conflict"
    title = "Conflict"


class UnprocessableProblem(AppProblemError):
    status_code = status.HTTP_422_UNPROCESSABLE_ENTITY
    error_type = "https://okoktinent.cm/errors/validation-error"
    title = "Unprocessable Entity"


class TooManyRequestsProblem(AppProblemError):
    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    error_type = "https://okoktinent.cm/errors/rate-limited"
    title = "Too Many Requests"


class ServiceUnavailableProblem(AppProblemError):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    error_type = "https://okoktinent.cm/errors/service-unavailable"
    title = "Service Unavailable"


def require_uuid(value: Any, field: str = "id") -> str:
    """Validate UUID input and raise 422 Problem Details on malformed value."""
    if value is None or str(value).strip() == "":
        raise UnprocessableProblem(f"Le champ '{field}' est requis (UUID attendu).")
    try:
        return str(uuid.UUID(str(value).strip()))
    except (ValueError, TypeError, AttributeError) as exc:
        raise UnprocessableProblem(f"Le champ '{field}' doit être un UUID valide.") from exc


def require_decimal(value: Any, field: str, *, allow_zero: bool = True) -> Decimal:
    """Parse finite Decimal safely, raising 422 Problem Details on NaN/invalid input."""
    if value is None or isinstance(value, bool) or str(value).strip() == "":
        raise UnprocessableProblem(f"Le champ '{field}' est requis (nombre attendu).")
    try:
        dec = Decimal(str(value).strip())
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise UnprocessableProblem(f"Le champ '{field}' doit être un nombre valide.") from exc
    if not dec.is_finite():
        raise UnprocessableProblem(f"Le champ '{field}' doit être un nombre fini.")
    if dec < 0 or (not allow_zero and dec <= 0):
        msg = "strictement positif" if not allow_zero else "positif ou nul"
        raise UnprocessableProblem(f"Le champ '{field}' doit être {msg}.")
    return dec


def require_int(value: Any, field: str, *, min_val: int | None = None, max_val: int | None = None) -> int:
    """Parse integer safely with optional bounds."""
    if value is None or isinstance(value, bool):
        raise UnprocessableProblem(f"Le champ '{field}' doit être un entier.")
    try:
        parsed = int(value)
    except (ValueError, TypeError) as exc:
        raise UnprocessableProblem(f"Le champ '{field}' doit être un entier valide.") from exc
    if min_val is not None and parsed < min_val:
        raise UnprocessableProblem(f"Le champ '{field}' doit être >= {min_val}.")
    if max_val is not None and parsed > max_val:
        raise UnprocessableProblem(f"Le champ '{field}' doit être <= {max_val}.")
    return parsed


def parse_bool_strict(value: Any, field: str) -> bool:
    """Parse boolean strictly without treating non-empty strings like 'false' as True."""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        norm = value.strip().lower()
        if norm in ("true", "1", "yes", "oui"):
            return True
        if norm in ("false", "0", "no", "non"):
            return False
    raise UnprocessableProblem(f"Le champ '{field}' doit être un booléen valide.")


def _flatten_drf_errors(detail: Any, prefix: str = "") -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    if isinstance(detail, dict):
        for key, val in detail.items():
            field_name = f"{prefix}.{key}" if prefix else str(key)
            items.extend(_flatten_drf_errors(val, field_name))
    elif isinstance(detail, list):
        for val in detail:
            if isinstance(val, (dict, list)):
                items.extend(_flatten_drf_errors(val, prefix))
            else:
                items.append(
                    {
                        "field": prefix or "non_field",
                        "code": getattr(val, "code", "invalid"),
                        "message": str(val),
                    }
                )
    else:
        items.append(
            {
                "field": prefix or "non_field",
                "code": getattr(detail, "code", "invalid"),
                "message": str(detail),
            }
        )
    return items


def rfc7807_exception_handler(exc: Exception, context: dict[str, Any]) -> Response:
    """Format domain, Django validation, and DRF exceptions into RFC 7807 application/problem+json."""
    request = context.get("request")
    instance = getattr(request, "path", "/")
    correlation_id = getattr(request, "correlation_id", "")

    if isinstance(exc, AppProblemError):
        payload: dict[str, Any] = {
            "type": exc.error_type,
            "title": exc.title,
            "status": exc.status_code,
            "detail": exc.detail,
            "instance": instance,
            "correlation_id": correlation_id,
        }
        if exc.errors:
            payload["errors"] = exc.errors
        headers = {}
        if exc.retry_after is not None:
            headers["Retry-After"] = str(exc.retry_after)
        return Response(
            payload,
            status=exc.status_code,
            content_type="application/problem+json",
            headers=headers,
        )

    if isinstance(exc, DjangoValidationError):
        return Response(
            {
                "type": "https://okoktinent.cm/errors/validation-error",
                "title": "Unprocessable Entity",
                "status": status.HTTP_422_UNPROCESSABLE_ENTITY,
                "detail": "Paramètre ou format invalide.",
                "errors": _flatten_drf_errors(getattr(exc, "message_dict", exc.messages)),
                "instance": instance,
                "correlation_id": correlation_id,
            },
            status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content_type="application/problem+json",
        )

    from rest_framework.views import exception_handler
    response = exception_handler(exc, context)
    if response is not None:
        code = response.status_code
        headers: dict[str, str] = {}
        if isinstance(exc, ValidationError):
            code = status.HTTP_422_UNPROCESSABLE_ENTITY
            err_type = "https://okoktinent.cm/errors/validation-error"
            title = "Validation Error"
            detail = "Validation métier ou format invalide."
            errors = _flatten_drf_errors(exc.detail)
        elif isinstance(exc, (NotAuthenticated, AuthenticationFailed)):
            code = status.HTTP_401_UNAUTHORIZED
            err_type = "https://okoktinent.cm/errors/unauthorized"
            title = "Unauthorized"
            detail = str(getattr(exc, "detail", "Authentification requise."))
            errors = None
        elif isinstance(exc, PermissionDenied):
            err_type = "https://okoktinent.cm/errors/forbidden"
            title = "Forbidden"
            detail = str(getattr(exc, "detail", "Accès refusé."))
            errors = None
        elif isinstance(exc, NotFound):
            err_type = "https://okoktinent.cm/errors/not-found"
            title = "Not Found"
            detail = str(getattr(exc, "detail", "Ressource introuvable."))
            errors = None
        elif isinstance(exc, Throttled):
            err_type = "https://okoktinent.cm/errors/rate-limited"
            title = "Too Many Requests"
            detail = "Limite de débit atteinte."
            errors = None
            if getattr(exc, "wait", None) is not None:
                headers["Retry-After"] = str(int(exc.wait))
        else:
            err_type = f"https://okoktinent.cm/errors/http-{code}"
            title = response.status_text or "HTTP Error"
            detail = str(response.data.get("detail", title)) if isinstance(response.data, dict) else title
            errors = None

        payload = {
            "type": err_type,
            "title": title,
            "status": code,
            "detail": detail,
            "instance": instance,
            "correlation_id": correlation_id,
        }
        if errors:
            payload["errors"] = errors
        return Response(
            payload,
            status=code,
            content_type="application/problem+json",
            headers=headers,
        )

    logger.exception("Unhandled exception cid=%s", correlation_id, exc_info=exc)
    return Response(
        {
            "type": "https://okoktinent.cm/errors/internal-error",
            "title": "Internal Server Error",
            "status": status.HTTP_500_INTERNAL_SERVER_ERROR,
            "detail": "Erreur interne inattendue.",
            "instance": instance,
            "correlation_id": correlation_id,
        },
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content_type="application/problem+json",
    )
