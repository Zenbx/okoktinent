"""Celery async tasks for domain event consumption and SMS retries."""
from __future__ import annotations

from datetime import timedelta
from typing import Any

from celery import shared_task
from django.db import transaction
from django.utils import timezone

from .models import Notification, TentativeEnvoi
from .services import consume_events_stream, process_domain_event, send_on_channel


@shared_task(
    bind=True,
    name="notifications.handle_domain_event",
    max_retries=5,
    retry_backoff=True,
    retry_backoff_max=900,
)
def handle_domain_event_task(self, event: dict[str, Any]) -> str:
    notif = process_domain_event(event)
    if notif is None:
        return "duplicate_or_disabled"
    if notif.statut_envoi == Notification.StatutEnvoi.ECHEC_REPRISE:
        retry_failed_notification_task.apply_async(args=[str(notif.id_notification)], countdown=60)
    return str(notif.id_notification)


@shared_task(bind=True, name="notifications.retry_failed_sms", max_retries=5)
def retry_failed_notification_task(self, id_notification: str) -> str:
    with transaction.atomic():
        notif = (
            Notification.objects.select_for_update()
            .filter(id_notification=id_notification)
            .first()
        )
        if not notif or notif.statut_envoi != Notification.StatutEnvoi.ECHEC_REPRISE:
            return "noop"
        prev_count = notif.tentatives.count()
        attempt_num = prev_count + 1
        sujet = notif.modele.sujet if notif.modele_id else "OkokTinent"
        ok, code_resp, err = send_on_channel(notif.canal, notif.contact_destinataire, sujet, notif.contenu_rendu)
        if ok:
            notif.statut_envoi = Notification.StatutEnvoi.ENVOYEE
            notif.save(update_fields=["statut_envoi"])
            TentativeEnvoi.objects.create(
                notification=notif, numero_tentative=attempt_num, code_reponse_passerelle=code_resp
            )
            return "sent"

        if attempt_num >= 5:
            notif.statut_envoi = Notification.StatutEnvoi.ECHEC_DEFINITIF
            notif.save(update_fields=["statut_envoi"])
            TentativeEnvoi.objects.create(
                notification=notif,
                numero_tentative=attempt_num,
                code_reponse_passerelle=code_resp,
                message_erreur=err,
            )
            return "dead_letter"

        delay = 60 * (2 ** (attempt_num - 1))
        TentativeEnvoi.objects.create(
            notification=notif,
            numero_tentative=attempt_num,
            code_reponse_passerelle=code_resp,
            message_erreur=err,
            prochaine_tentative=timezone.now() + timedelta(seconds=delay),
        )
    retry_failed_notification_task.apply_async(args=[id_notification], countdown=delay)
    return "requeued"


@shared_task(name="notifications.poll_domain_events")
def poll_domain_events_task() -> int:
    return consume_events_stream(dispatch_celery=True)
