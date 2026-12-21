"""Tests ajoutes par la branche admin (module separe pour eviter les conflits de fusion)."""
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
from payments.models import EcritureComptable, EvenementOutbox, Paiement

from payments.tests import _PUB, _jwt  # noqa: E402


from payments.models import Remboursement  # noqa: E402


@override_settings(JWT_PUBLIC_KEY=_PUB)
class RemboursementAdminTests(APITestCase):
    def setUp(self):
        self.p = Paiement.objects.create(
            id_commande_ref=uuid.uuid4(), id_client_ref=uuid.uuid4(), reference_transaction="TX-ADM1", cle_idempotence=uuid.uuid4(),
            montant_fcfa=3000, mode_paiement="MOBILE_MONEY", operateur="MTN_MOMO", statut_paiement="PAYE",
        )
        self.manuel = Remboursement.objects.create(paiement=self.p, motif="Annulation", montant_rembourse_fcfa=3000, statut_remboursement="A_TRAITER_MANUELLEMENT")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_jwt(str(uuid.uuid4()), 'ADMIN')}")

    def test_admin_lists_refunds_to_handle(self):
        Remboursement.objects.create(paiement=self.p, motif="x", montant_rembourse_fcfa=1, statut_remboursement="EFFECTUE")
        r = self.client.get("/api/v1/paiements/remboursements?statut=a_traiter_manuellement")
        self.assertEqual(r.status_code, 200)
        self.assertEqual([x["id_remboursement"] for x in r.data["data"]], [str(self.manuel.id_remboursement)])
        self.assertEqual(len(self.client.get("/api/v1/paiements/remboursements").data["data"]), 2)

    @patch("payments.services.publish_domain_event")
    def test_close_as_done_marks_payment_refunded_and_writes_ledger(self, mock_pub):
        url = f"/api/v1/paiements/remboursements/{self.manuel.id_remboursement}/traiter"
        r = self.client.post(url, {"decision": "EFFECTUE", "commentaire": "Depot MoMo manuel 12/21"}, format="json")
        self.assertEqual((r.status_code, r.data["statut_remboursement"]), (200, "EFFECTUE"))
        self.p.refresh_from_db()
        self.assertEqual(self.p.statut_paiement, "REMBOURSE")
        self.assertTrue(EcritureComptable.objects.filter(paiement=self.p, type_ecriture="REMBOURSEMENT").exists())
        self.assertEqual(mock_pub.call_args.args[1]["code_evenement"], "REMBOURSEMENT_EFFECTUE")
        self.assertEqual(self.client.post(url, {"decision": "REFUSE"}, format="json").status_code, 409)

    def test_refuse_keeps_payment_paid_and_bad_input_is_rejected(self):
        url = f"/api/v1/paiements/remboursements/{self.manuel.id_remboursement}/traiter"
        self.assertEqual(self.client.post(url, {"decision": "PEUT-ETRE"}, format="json").status_code, 422)
        self.assertEqual(self.client.post(url, {"decision": "REFUSE"}, format="json").status_code, 200)
        self.p.refresh_from_db()
        self.assertEqual(self.p.statut_paiement, "PAYE")
        self.assertEqual(self.client.post(f"/api/v1/paiements/remboursements/{uuid.uuid4()}/traiter", {"decision": "REFUSE"}, format="json").status_code, 404)

    def test_client_cannot_see_or_close_refunds(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_jwt(str(uuid.uuid4()), 'CLIENT')}")
        self.assertEqual(self.client.get("/api/v1/paiements/remboursements").status_code, 403)
        self.assertEqual(self.client.post(f"/api/v1/paiements/remboursements/{self.manuel.id_remboursement}/traiter", {"decision": "EFFECTUE"}, format="json").status_code, 403)
