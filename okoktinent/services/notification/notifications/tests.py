import json
import uuid
from datetime import timedelta
from unittest.mock import patch

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
import os

from django.core import mail
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from notifications.models import ModeleNotification, Notification, TentativeEnvoi
from notifications.services import consume_events_stream, process_domain_event
from notifications.tasks import retry_failed_notification_task

_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_PRIV = _KEY.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
_PUB = _KEY.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()


def _make_jwt(sub: str, role: str) -> str:
    now = timezone.now()
    return jwt.encode(
        {
            "iss": "okoktinent-auth",
            "sub": sub,
            "role": role,
            "jti": str(uuid.uuid4()),
            "token_type": "access",
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=15)).timestamp()),
        },
        _PRIV,
        algorithm="RS256",
    )


class _FakeBrokerStream:
    def __init__(self, entries):
        self.entries = entries
        self.acked = []

    def xgroup_create(self, *_args, **_kwargs):
        return True

    def xreadgroup(self, _grp, _consumer, _streams, count=50, block=None):
        return [("events:notification", self.entries)] if self.entries else []

    def xack(self, _stream, _grp, msg_id):
        self.acked.append(msg_id)


@override_settings(JWT_PUBLIC_KEY=_PUB)
class NotificationTests(APITestCase):
    def test_composite_dedup_stream_json_vars_inapp_filter_and_retry_dlq(self):
        uid = str(uuid.uuid4())
        # 1. Process IN_APP + SMS events including JSON-stringified variables (from Redis XADD)
        n_inapp = process_domain_event({
            "id_evenement_source": "pay-1",
            "code_evenement": "PAIEMENT_RECU",
            "id_utilisateur_ref": uid,
            "canal": "IN_APP",
            "contact_destinataire": "client",
            "langue": "fr",
            "variables": json.dumps({"ref_tx": "TX-99", "montant": "3200"}),
        })
        self.assertIsNotNone(n_inapp)
        self.assertIn("TX-99", n_inapp.contenu_rendu)
        self.assertIn("3200", n_inapp.contenu_rendu)

        # SMS event for same user must NOT appear in GET /notifications (IN_APP only!)
        n_sms = process_domain_event({
            "id_evenement_source": "cmd-123",
            "code_evenement": "COMMANDE_CONFIRMEE",
            "id_utilisateur_ref": uid,
            "canal": "SMS",
            "contact_destinataire": "+237690000111",
            "langue": "fr",
            "variables": {"reference": "OKK-001", "pin": "4321"},
        })
        self.assertIsNotNone(n_sms)
        # Composite dedup C-03 ignores duplicate, allows different contact
        self.assertIsNone(process_domain_event({
            "id_evenement_source": "cmd-123",
            "code_evenement": "COMMANDE_CONFIRMEE",
            "id_utilisateur_ref": uid,
            "canal": "SMS",
            "contact_destinataire": "+237690000111",
            "langue": "fr",
            "variables": {"reference": "OKK-001", "pin": "4321"},
        }))

        # GET /notifications returns only IN_APP (1 item, never OTP/PIN SMS)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_make_jwt(uid, 'CLIENT')}")
        r_list = self.client.get("/api/v1/notifications?nonLues=true")
        self.assertEqual(r_list.status_code, 200)
        self.assertEqual(len(r_list.data["data"]), 1)
        self.assertEqual(r_list.data["data"][0]["canal"], "IN_APP")

        # PATCH /lire + forbidden check
        self.assertEqual(self.client.patch(f"/api/v1/notifications/{n_inapp.id_notification}/lire").status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_make_jwt(str(uuid.uuid4()), 'CLIENT')}")
        self.assertEqual(self.client.patch(f"/api/v1/notifications/{n_inapp.id_notification}/lire").status_code, 403)

        # 2. Admin templates GET/PUT + bad placeholder validation + disabled template respected
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_make_jwt(str(uuid.uuid4()), 'ADMIN')}")
        self.assertEqual(
            self.client.put("/api/v1/notifications/templates/OTP_INSCRIPTION", {"langue": "fr", "canal": "SMS", "corpsTemplate": "Bad {unclosed"}, format="json").status_code,
            422,
        )
        self.assertEqual(
            self.client.put("/api/v1/notifications/templates/IDENTIFIANTS_STAFF", {"langue": "fr", "canal": "SMS", "corpsTemplate": "Disabled", "actif": False}, format="json").status_code,
            200,
        )
        self.assertIsNone(process_domain_event({
            "id_evenement_source": "staff-disabled",
            "code_evenement": "IDENTIFIANTS_STAFF",
            "canal": "SMS",
            "contact_destinataire": "+237690000888",
            "langue": "fr",
            "variables": {"nom": "X", "role": "LIVREUR", "password": "abc"},
        }))
        self.assertEqual(len(self.client.get("/api/v1/notifications/templates/IDENTIFIANTS_STAFF").data), 1)

        # 3. Redis Stream consumer bridge works end-to-end
        broker = _FakeBrokerStream([
            ("1-0", {
                "id_evenement_source": "stream-evt-1",
                "code_evenement": "COURSE_ASSIGNEE",
                "id_utilisateur_ref": uid,
                "canal": "SMS",
                "contact_destinataire": "+237690000777",
                "langue": "fr",
                "variables": json.dumps({"reference": "OKK-55", "livreur": "Paul"}),
            })
        ])
        with override_settings(OKOK_REDIS_BROKER=broker):
            self.assertEqual(consume_events_stream(dispatch_celery=False), 1)
            self.assertEqual(broker.acked, ["1-0"])

        # 4. SMS retry task -> dead-letter ECHEC_DEFINITIF at 5 attempts
        with patch("notifications.services.SmsGatewayAdapter.send", return_value=(False, "503", "Down")), \
             patch("notifications.tasks.retry_failed_notification_task.apply_async"):
            n_fail = process_domain_event({
                "id_evenement_source": "sms-fail-1",
                "code_evenement": "OTP_INSCRIPTION",
                "canal": "SMS",
                "contact_destinataire": "+237690000555",
                "langue": "fr",
                "variables": {"code": "111222"},
            })
            self.assertEqual(n_fail.statut_envoi, Notification.StatutEnvoi.ECHEC_REPRISE)
            for _ in range(4):
                retry_failed_notification_task.run(str(n_fail.id_notification))
            n_fail.refresh_from_db()
            self.assertEqual(n_fail.statut_envoi, Notification.StatutEnvoi.ECHEC_DEFINITIF)
            self.assertEqual(TentativeEnvoi.objects.filter(notification=n_fail).count(), 5)


class OpenApiContractTests(APITestCase):
    """Garde-fou : le contrat Swagger doit rester exploitable par un développeur sans cahier d'analyse."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        from drf_spectacular.generators import SchemaGenerator

        cls.schema = SchemaGenerator().get_schema(request=None, public=True)

    def _operations(self):
        for path, methods in self.schema["paths"].items():
            for method, op in methods.items():
                if method in {"get", "post", "put", "patch", "delete"}:
                    yield path, method, op

    def test_every_operation_has_a_french_summary_without_internal_codes(self):
        import re

        for path, method, op in self._operations():
            text = f"{op.get('summary', '')} {op.get('description', '')}"
            self.assertTrue(op.get("summary"), f"{method.upper()} {path} sans summary")
            self.assertIsNone(re.search(r"\b(UC-\d|B-\d)", text), f"{method.upper()} {path} contient un code interne")

    def test_every_write_operation_declares_a_request_body_unless_bodyless(self):
        bodyless = {
            "/api/v1/paiements/{id_paiement}/encaisser-especes",
            "/api/v1/notifications/{id_notification}/lire",
        }
        for path, method, op in self._operations():
            if method in {"post", "put", "patch"} and not any(path.rstrip("/").endswith(b.split("/")[-1]) for b in bodyless):
                self.assertIn("requestBody", op, f"{method.upper()} {path} sans corps de requête documenté")


SMTP_ENV = {"EMAIL_PROVIDER": "SMTP"}
SMTP_SETTINGS = {"EMAIL_HOST_USER": "okok.test@example.com", "EMAIL_HOST_PASSWORD": "factice", "DEFAULT_FROM_EMAIL": "OkokTinent <okok.test@example.com>"}


@override_settings(**SMTP_SETTINGS)
class EmailChannelTests(APITestCase):
    """Canal EMAIL : envoi SMTP (boite locmem en test), modele de repli, erreurs et relance."""

    def _otp_event(self, source="otp-mail-1", contact="client@example.com"):
        return {
            "id_evenement_source": source,
            "code_evenement": "OTP_INSCRIPTION",
            "canal": "EMAIL",
            "contact_destinataire": contact,
            "langue": "fr",
            "variables": json.dumps({"code": "123456"}),
        }

    @patch.dict(os.environ, SMTP_ENV)
    def test_otp_sent_by_email_with_sms_text_as_fallback_template(self):
        notif = process_domain_event(self._otp_event())
        self.assertEqual(notif.statut_envoi, Notification.StatutEnvoi.ENVOYEE)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["client@example.com"])
        self.assertEqual(mail.outbox[0].subject, "Code OTP")
        self.assertIn("123456", mail.outbox[0].body)
        self.assertEqual(ModeleNotification.objects.get(code_evenement="OTP_INSCRIPTION", canal="EMAIL").langue, "fr")
        # Doublon (meme evenement, meme canal, meme adresse) : aucun second e-mail.
        self.assertIsNone(process_domain_event(self._otp_event()))
        self.assertEqual(len(mail.outbox), 1)

    @patch.dict(os.environ, SMTP_ENV)
    def test_invalid_address_fails_for_good_without_sending(self):
        notif = process_domain_event(self._otp_event(source="otp-mail-2", contact="client"))
        self.assertEqual(notif.statut_envoi, Notification.StatutEnvoi.ECHEC_DEFINITIF)
        self.assertEqual(len(mail.outbox), 0)

    @patch.dict(os.environ, SMTP_ENV)
    @override_settings(EMAIL_HOST_PASSWORD="")
    def test_missing_smtp_credentials_schedules_a_retry(self):
        notif = process_domain_event(self._otp_event(source="otp-mail-3"))
        self.assertEqual(notif.statut_envoi, Notification.StatutEnvoi.ECHEC_REPRISE)
        self.assertEqual(len(mail.outbox), 0)
        self.assertIn("SMTP non configure", notif.tentatives.get().message_erreur)

    @patch.dict(os.environ, SMTP_ENV)
    def test_smtp_error_then_retry_task_sends_the_email(self):
        with patch("notifications.services.send_mail", side_effect=OSError("connexion refusee")):
            notif = process_domain_event(self._otp_event(source="otp-mail-4"))
        self.assertEqual(notif.statut_envoi, Notification.StatutEnvoi.ECHEC_REPRISE)
        self.assertEqual(retry_failed_notification_task.apply(args=[str(notif.id_notification)]).get(), "sent")
        notif.refresh_from_db()
        self.assertEqual(notif.statut_envoi, Notification.StatutEnvoi.ENVOYEE)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].subject, "Code OTP")

    def test_console_mode_sends_nothing(self):
        notif = process_domain_event(self._otp_event(source="otp-mail-5"))
        self.assertEqual(notif.statut_envoi, Notification.StatutEnvoi.ENVOYEE)
        self.assertEqual(len(mail.outbox), 0)
