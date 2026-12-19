import uuid
from datetime import timedelta

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from notifications.services import process_domain_event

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


@override_settings(JWT_PUBLIC_KEY=_PUB)
class NotificationTests(APITestCase):
    def test_composite_dedup_c03_and_rest_endpoints(self):
        uid = str(uuid.uuid4())
        evt = {
            "id_evenement_source": "cmd-123",
            "code_evenement": "COMMANDE_CONFIRMEE",
            "id_utilisateur_ref": uid,
            "canal": "IN_APP",
            "contact_destinataire": "+237690000111",
            "langue": "fr",
            "variables": {"reference": "OKK-001", "pin": "4321"},
        }
        # First event created
        n1 = process_domain_event(evt)
        self.assertIsNotNone(n1)
        # Same contact/canal/event -> ignored
        self.assertIsNone(process_domain_event(evt))
        # Different contact (driver) for SAME event -> allowed (C-03)!
        n2 = process_domain_event({**evt, "contact_destinataire": "+237690000222", "id_utilisateur_ref": str(uuid.uuid4())})
        self.assertIsNotNone(n2)

        # User reads own notifications
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_make_jwt(uid, 'CLIENT')}")
        r_list = self.client.get("/api/v1/notifications?nonLues=true")
        self.assertEqual(r_list.status_code, 200)
        self.assertEqual(len(r_list.data["data"]), 1)

        # Mark as read
        r_read = self.client.patch(f"/api/v1/notifications/{n1.id_notification}/lire")
        self.assertEqual(r_read.status_code, 200)
        self.assertTrue(r_read.data["est_lue"])

        # Other user cannot mark n1 -> 403
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_make_jwt(str(uuid.uuid4()), 'CLIENT')}")
        self.assertEqual(self.client.patch(f"/api/v1/notifications/{n1.id_notification}/lire").status_code, 403)

        # Admin template update -> 200
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_make_jwt(str(uuid.uuid4()), 'ADMIN')}")
        r_tpl = self.client.put("/api/v1/notifications/templates/OTP_INSCRIPTION", {
            "langue": "fr",
            "canal": "SMS",
            "sujet": "OTP",
            "corpsTemplate": "Votre code est {code}",
            "actif": True,
        }, format="json")
        self.assertEqual(r_tpl.status_code, 200)
