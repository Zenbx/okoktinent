"""Middleware for Correlation ID propagation and security log hygiene."""
from __future__ import annotations

import logging
import re
import uuid


class CorrelationIdMiddleware:
    """Propagate or generate X-Correlation-ID across requests and responses."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        cid = request.headers.get("X-Correlation-ID") or str(uuid.uuid4())
        request.correlation_id = cid
        response = self.get_response(request)
        response["X-Correlation-ID"] = cid
        return response


class PIIRedactionFilter(logging.Filter):
    """Mask sensitive tokens, API keys, OTPs, PINs, and passwords in log messages (M-03)."""

    _SENSITIVE_PATTERN = re.compile(
        r"(?i)(password|mot_de_passe|motDePasse|otp|codeOtp|pin|codePin|code_remise|token|authorization|secret|x-app-key|x_app_key|cle_application|app_key)['\"]?\s*[:=]\s*['\"]?([^\s,;'\"}]+)",
    )

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            rendered = record.getMessage()
            redacted = self._SENSITIVE_PATTERN.sub(r"\1=[REDACTED]", rendered)
            if redacted != rendered:
                record.msg = redacted
                record.args = ()
        except Exception:
            if isinstance(record.msg, str):
                record.msg = self._SENSITIVE_PATTERN.sub(r"\1=[REDACTED]", record.msg)
        return True
