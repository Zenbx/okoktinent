"""Application Client API key (X-App-Key) management and verification service (ADR-007)."""
from __future__ import annotations

import hashlib
import hmac
import logging
import os
import secrets

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from okok_common.exceptions import ConflictProblem, NotFoundProblem, UnauthorizedProblem

from .models import ApplicationClient, CompteUtilisateur
from .services import _log_audit

logger = logging.getLogger("okok.auth")

APP_KEY_PREFIX = "ok_app_"
APP_KEY_CACHE_TTL_SEC = 60


def _get_pepper() -> str:
    return os.environ.get("APP_KEY_PEPPER", "").strip() or settings.SECRET_KEY


def hash_app_key(plaintext: str) -> str:
    """Compute HMAC-SHA256 digest of a plaintext application key using APP_KEY_PEPPER."""
    return hmac.new(
        _get_pepper().encode("utf-8"),
        plaintext.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def generate_app_key() -> tuple[str, str, str]:
    """Generate a new (plaintext, prefix, hmac_sha256_hex) application key tuple."""
    plaintext = f"{APP_KEY_PREFIX}{secrets.token_urlsafe(32)}"
    prefix = plaintext[:16]
    hashed = hash_app_key(plaintext)
    return plaintext, prefix, hashed


def _cache_key(hashed_hex: str) -> str:
    return f"appkey:verify:{hashed_hex}"


def _redis_cache():
    return getattr(settings, "OKOK_REDIS_CACHE", None)


def _set_cache(hashed_hex: str, state: str, ttl: int = APP_KEY_CACHE_TTL_SEC) -> None:
    rc = _redis_cache()
    if rc is None:
        return
    try:
        rc.setex(_cache_key(hashed_hex), max(ttl, 10), state)
    except Exception as exc:
        logger.warning("Redis cache set failed for app key: %s", exc)


def _get_cache(hashed_hex: str) -> str | None:
    rc = _redis_cache()
    if rc is None:
        return None
    try:
        return rc.get(_cache_key(hashed_hex))
    except Exception as exc:
        logger.warning("Redis cache get failed for app key: %s", exc)
        return None


def _delete_cache(hashed_hex: str) -> None:
    rc = _redis_cache()
    if rc is None:
        return
    try:
        if hasattr(rc, "delete"):
            rc.delete(_cache_key(hashed_hex))
        else:
            rc.setex(_cache_key(hashed_hex), APP_KEY_CACHE_TTL_SEC, "revoked")
    except Exception as exc:
        logger.warning("Redis cache delete failed for app key: %s", exc)


class AppKeyService:
    """Lifecycle and high-throughput verification of client application keys (X-App-Key)."""

    @staticmethod
    def create(
        *,
        nom: str,
        description: str = "",
        admin_user: CompteUtilisateur | None = None,
        ip: str = "",
    ) -> tuple[ApplicationClient, str]:
        clean_nom = nom.strip()
        plaintext, prefix, hashed = generate_app_key()
        try:
            with transaction.atomic():
                app = ApplicationClient.objects.create(
                    nom=clean_nom,
                    description=(description or "").strip(),
                    prefixe_cle=prefix,
                    cle_hachee=hashed,
                    est_active=True,
                    cree_par=admin_user,
                )
                _log_audit(
                    admin_user,
                    "CREATION_CLE_APP",
                    ip,
                    {"id_application": str(app.id_application), "nom": app.nom, "prefixe_cle": prefix},
                )
        except IntegrityError as exc:
            raise ConflictProblem("Une clé d'application avec ce nom existe déjà.") from exc
        _set_cache(hashed, "active")
        return app, plaintext

    @staticmethod
    def rotate(
        *,
        id_application: str,
        admin_user: CompteUtilisateur | None = None,
        ip: str = "",
    ) -> tuple[ApplicationClient, str]:
        app = ApplicationClient.objects.filter(id_application=id_application).first()
        if not app:
            raise NotFoundProblem("Clé d'application introuvable.")
        if not app.est_active:
            raise ConflictProblem("Impossible de régénérer une clé déjà révoquée.")
        old_hash = app.cle_hachee
        plaintext, prefix, new_hash = generate_app_key()
        with transaction.atomic():
            app.prefixe_cle = prefix
            app.cle_hachee = new_hash
            app.save(update_fields=["prefixe_cle", "cle_hachee"])
            _log_audit(
                admin_user,
                "ROTATION_CLE_APP",
                ip,
                {"id_application": str(app.id_application), "nom": app.nom, "prefixe_cle": prefix},
            )
        _delete_cache(old_hash)
        _set_cache(old_hash, "revoked")
        _set_cache(new_hash, "active")
        return app, plaintext

    @staticmethod
    def revoke(
        *,
        id_application: str,
        admin_user: CompteUtilisateur | None = None,
        ip: str = "",
    ) -> None:
        app = ApplicationClient.objects.filter(id_application=id_application).first()
        if not app:
            raise NotFoundProblem("Clé d'application introuvable.")
        if app.est_active:
            with transaction.atomic():
                app.est_active = False
                app.date_revocation = timezone.now()
                app.save(update_fields=["est_active", "date_revocation"])
                _log_audit(
                    admin_user,
                    "REVOCATION_CLE_APP",
                    ip,
                    {"id_application": str(app.id_application), "nom": app.nom},
                )
        _delete_cache(app.cle_hachee)
        _set_cache(app.cle_hachee, "revoked")

    @staticmethod
    def verify(plaintext: str) -> bool:
        clean = (plaintext or "").strip()
        if not clean or not clean.startswith(APP_KEY_PREFIX) or len(clean) <= len(APP_KEY_PREFIX) + 4:
            raise UnauthorizedProblem("Clé d'application X-App-Key manquante ou invalide.")

        hashed = hash_app_key(clean)
        cached = _get_cache(hashed)
        if cached == "active":
            return True
        if cached == "revoked":
            raise UnauthorizedProblem("Clé d'application invalide ou révoquée.")

        app = ApplicationClient.objects.filter(cle_hachee=hashed).first()
        if not app or not app.est_active:
            _set_cache(hashed, "revoked")
            raise UnauthorizedProblem("Clé d'application invalide ou révoquée.")

        app.date_derniere_utilisation = timezone.now()
        app.save(update_fields=["date_derniere_utilisation"])
        _set_cache(hashed, "active")
        return True
