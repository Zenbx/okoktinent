import hashlib
import hmac
import json
import os
import uuid
from datetime import timedelta
from unittest.mock import patch

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from payments.models import EcritureComptable, EvenementOutbox

_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_PRIV = _KEY.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
_PUB = _KEY.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()


@override_settings(JWT_PUBLIC_KEY=_PUB, PAYMENT_MODE="SANDBOX")
class PaiementTests(APITestCase):
    @patch.dict(os.environ, {"MOMO_WEBHOOK_SECRET": "momo-secret-test", "INTERNAL_SERVICE_TOKEN": "s2s-test"})
    @patch("payments.services.call_internal_service")
    def test_payment_webhook_antireplay_outbox_and_refund(self, mock_internal):
        cmd_id = str(uuid.uuid4())
        r_init = self.client.post(
            "/api/v1/paiements",
            {"idCommande": cmd_id, "montantFcfa": 5000, "operateur": "MTN_MOMO", "telPayeur": "+237690000111"},
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
            format="json",
        )
        self.assertEqual(r_init.status_code, 202)
        ref_tx = r_init.data["reference_transaction"]

        # Invalid HMAC -> 401
        now_ts = str(int(timezone.now().timestamp()))
        payload = {"idEvenementOperateur": "evt-momo-1", "referenceTransaction": ref_tx, "statut": "SUCCES"}
        raw = json.dumps(payload).encode("utf-8")
        r_bad_sig = self.client.post("/api/v1/webhooks/momo", data=raw, content_type="application/json", HTTP_X_SIGNATURE_HMAC="bad", HTTP_X_WEBHOOK_TIMESTAMP=now_ts)
        self.assertEqual(r_bad_sig.status_code, 401)

        # Valid HMAC -> 200 & Outbox retry scheduled when Boutique returns 503 (C-02)
        mock_internal.return_value = (503, {"detail": "down"})
        sig = hmac.new(b"momo-secret-test", raw, hashlib.sha256).hexdigest()
        r_ok = self.client.post("/api/v1/webhooks/momo", data=raw, content_type="application/json", HTTP_X_SIGNATURE_HMAC=sig, HTTP_X_WEBHOOK_TIMESTAMP=now_ts)
        self.assertEqual(r_ok.status_code, 200)
        self.assertEqual(r_ok.data["statut_paiement"], "PAYE")
        self.assertEqual(EvenementOutbox.objects.first().statut_publication, "EN_ATTENTE")
        self.assertEqual(EcritureComptable.objects.count(), 2)

        # Replay same event -> 409
        r_rep = self.client.post("/api/v1/webhooks/momo", data=raw, content_type="application/json", HTTP_X_SIGNATURE_HMAC=sig, HTTP_X_WEBHOOK_TIMESTAMP=now_ts)
        self.assertEqual(r_rep.status_code, 409)

        # Internal refund -> 200 in SANDBOX
        r_ref = self.client.post("/internal/paiements/refund", {"idCommande": cmd_id, "motif": "Annulation"}, HTTP_X_INTERNAL_SERVICE_TOKEN="s2s-test", format="json")
        self.assertEqual(r_ref.status_code, 200)
        self.assertEqual(r_ref.data["statut_remboursement"], "EFFECTUE")
