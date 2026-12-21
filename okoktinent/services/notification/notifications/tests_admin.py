"""Tests ajoutes par la branche admin (module separe pour eviter les conflits de fusion)."""
import json
import uuid
from datetime import timedelta
from unittest.mock import patch
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase
from notifications.models import ModeleNotification, Notification, TentativeEnvoi
from notifications.services import consume_events_stream, process_domain_event
from notifications.tasks import retry_failed_notification_task

from notifications.tests import _PUB, _make_jwt  # noqa: E402


@override_settings(JWT_PUBLIC_KEY=_PUB)
class NotificationAdminTests(APITestCase):
    def setUp(self):
        m_sms = ModeleNotification.objects.create(code_evenement="OTP_INSCRIPTION", canal="SMS", corps_template="Code {{otp}}")
        ModeleNotification.objects.create(code_evenement="COMMANDE_PAYEE", canal="IN_APP", corps_template="Payee")
        Notification.objects.create(modele=m_sms, id_evenement_source="e1", canal="SMS", contact_destinataire="+237699001234", contenu_rendu="Code 123456", statut_envoi="ECHEC_DEFINITIF")
        Notification.objects.create(modele=m_sms, id_evenement_source="e2", canal="EMAIL", contact_destinataire="a.b@gmail.com", contenu_rendu="Code 654321", statut_envoi="ENVOYEE")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_make_jwt(str(uuid.uuid4()), 'ADMIN')}")

    def test_templates_list(self):
        r = self.client.get("/api/v1/notifications/templates")
        self.assertEqual((r.status_code, len(r.data)), (200, 2))
        self.assertEqual(len(self.client.get("/api/v1/notifications/templates?canal=in_app").data), 1)

    def test_send_log_hides_content_and_masks_contact(self):
        r = self.client.get("/api/v1/notifications/envois?statut=echec_definitif")
        self.assertEqual(r.status_code, 200)
        self.assertEqual([x["destinataire"] for x in r.data["data"]], ["***1234"])
        body = json.dumps(self.client.get("/api/v1/notifications/envois").data, default=str)
        for secret in ("123456", "654321", "+237699001234", "a.b@"):
            self.assertNotIn(secret, body)
        self.assertIn("***@gmail.com", body)

    def test_only_admin(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_make_jwt(str(uuid.uuid4()), 'CLIENT')}")
        self.assertEqual(self.client.get("/api/v1/notifications/envois").status_code, 403)
        self.assertEqual(self.client.get("/api/v1/notifications/templates").status_code, 403)
