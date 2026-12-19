"""Notification delivery, bilingual rendering, deduplication (C-03), and SMS retry."""
from __future__ import annotations

import logging
import os
from datetime import timedelta
from typing import Any

from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import ModeleNotification, Notification, TentativeEnvoi

logger = logging.getLogger("okok.notification")

DEFAULT_TEMPLATES = {
    ("OTP_INSCRIPTION", "fr", "SMS"): ("Code OTP", "OkokTinent : votre code OTP est {code}. Valable 10 min."),
    ("OTP_INSCRIPTION", "en", "SMS"): ("OTP Code", "OkokTinent: your OTP code is {code}. Valid 10 min."),
    ("COMMANDE_CONFIRMEE", "fr", "SMS"): ("Commande confirmée", "OkokTinent : commande {reference} confirmée. PIN remise : {pin}."),
    ("COMMANDE_CONFIRMEE", "en", "SMS"): ("Order confirmed", "OkokTinent: order {reference} confirmed. Handoff PIN: {pin}."),
    ("ALERTE_STOCK_BAS", "fr", "IN_APP"): ("Stock bas", "Stock critique pour le produit {produit} ({stock} restants)."),
}


class SmsGatewayAdapter:
    """Adapter pattern for SMS provider (CONSOLE dev or HTTP provider)."""

    @staticmethod
    def send(contact: str, body: str) -> tuple[bool, str, str]:
        provider = os.environ.get("SMS_PROVIDER", "CONSOLE").upper()
        if provider == "CONSOLE":
            logger.info("SMS_CONSOLE to=%s len=%d", contact[-4:], len(body))
            return True, "200", ""
        return False, "503", f"Provider {provider} non configuré hors sandbox."


def get_or_seed_template(code_evenement: str, langue: str, canal: str) -> ModeleNotification:
    tpl = ModeleNotification.objects.filter(code_evenement=code_evenement, langue=langue, canal=canal, actif=True).first()
    if tpl:
        return tpl
    sujet, corps = DEFAULT_TEMPLATES.get(
        (code_evenement, langue, canal),
        ("OkokTinent", "Notification OkokTinent : {code_evenement}"),
    )
    tpl, _ = ModeleNotification.objects.get_or_create(
        code_evenement=code_evenement,
        langue=langue,
        canal=canal,
        defaults={"sujet": sujet, "corps_template": corps, "actif": True},
    )
    return tpl


def _render_safe(template_body: str, variables: dict[str, Any], code_evenement: str) -> str:
    ctx = {"code_evenement": code_evenement, **variables}
    try:
        return template_body.format_map({k: str(v) for k, v in ctx.items()})
    except Exception:
        return template_body


def process_domain_event(event: dict[str, Any]) -> Notification | None:
    """Consume a business event idempotently using C-03 composite deduplication."""
    id_evt = str(event["id_evenement_source"])
    code_evt = str(event["code_evenement"])
    canal = str(event.get("canal", "SMS")).upper()
    contact = str(event["contact_destinataire"])
    langue = str(event.get("langue", "fr")).lower()[:2]
    id_user = event.get("id_utilisateur_ref") or None
    variables = event.get("variables") or {}

    tpl = get_or_seed_template(code_evt, langue, canal)
    rendered = _render_safe(tpl.corps_template, variables, code_evt)

    try:
        with transaction.atomic():
            notif = Notification.objects.create(
                modele=tpl,
                id_utilisateur_ref=id_user,
                id_evenement_source=id_evt,
                canal=canal,
                contact_destinataire=contact,
                langue_utilisee=langue,
                contenu_rendu=rendered,
                statut_envoi=Notification.StatutEnvoi.EN_ATTENTE,
            )
    except IntegrityError:
        # C-03 : déjà traitée pour (id_evenement_source, canal, contact_destinataire)
        return None

    if canal == "IN_APP":
        notif.statut_envoi = Notification.StatutEnvoi.ENVOYEE
        notif.save(update_fields=["statut_envoi"])
        return notif

    attempt_num = 1
    ok, code_resp, err = SmsGatewayAdapter.send(contact, rendered)
    if ok:
        notif.statut_envoi = Notification.StatutEnvoi.ENVOYEE
        notif.save(update_fields=["statut_envoi"])
        TentativeEnvoi.objects.create(notification=notif, numero_tentative=attempt_num, code_reponse_passerelle=code_resp)
    else:
        backoff_sec = 60 * (2 ** (attempt_num - 1))
        notif.statut_envoi = Notification.StatutEnvoi.ECHEC_REPRISE
        notif.save(update_fields=["statut_envoi"])
        TentativeEnvoi.objects.create(
            notification=notif,
            numero_tentative=attempt_num,
            code_reponse_passerelle=code_resp,
            message_erreur=err,
            prochaine_tentative=timezone.now() + timedelta(seconds=backoff_sec),
        )
    return notif
