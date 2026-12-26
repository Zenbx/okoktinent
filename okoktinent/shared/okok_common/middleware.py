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
    """Mask sensitive tokens, API keys, OTPs, PINs, passwords and phone numbers in log messages (M-03, R22)."""

    _SENSITIVE_PATTERN = re.compile(
        r"(?i)(password|mot_de_passe|motDePasse|otp|codeOtp|pin|codePin|code_remise|token|authorization|secret|x-app-key|x_app_key|cle_application|app_key)['\"]?\s*[:=]\s*['\"]?([^\s,;'\"}]+)",
    )

    # Numeros camerounais : avec indicatif (+237, 00237, 237, %2B237) ou nationaux a 9 chiffres
    # (mobiles 62 et 65 a 69, fixes 222/233/242/243), colles ou groupes. Les bornes excluent les
    # nombres plus longs, les decimales et les fragments d'UUID.
    _PHONE_PATTERN = re.compile(
        r"(?<![\w+-])(?<!\d[.,])"
        r"(?:(?:(?:\+|00|%2[Bb])?237[ .-]?)(?=[26])|(?=6[ .-]?[25-9]|2[ .-]?(?:22|33|42|43)))"
        r"[26](?:\d{8}|(?:[ .-]?\d{2}){4}|\d{2}(?:[ .-]?\d{3}){2})"
        r"(?![\w-])(?![.,]\d)"
    )

    def _redact(self, text: str) -> str:
        text = self._SENSITIVE_PATTERN.sub(r"\1=[REDACTED]", text)
        return self._PHONE_PATTERN.sub("[REDACTED]", text)

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            rendered = record.getMessage()
            redacted = self._redact(rendered)
            if redacted != rendered:
                record.msg = redacted
                record.args = ()
        except Exception:
            if isinstance(record.msg, str):
                record.msg = self._redact(record.msg)
        return True
