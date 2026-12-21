"""Paiement en especes : la valeur publiee dans le Swagger doit etre acceptee par l'API."""
import os
import uuid
from datetime import timedelta
from unittest.mock import patch

from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from payments import tests as base_tests


@override_settings(JWT_PUBLIC_KEY=base_tests._PUB, PAYMENT_MODE="SANDBOX")
@patch.dict(os.environ, {"INTERNAL_SERVICE_TOKEN": "s2s-test"})
class OperateurEspecesTests(APITestCase):
    def _payer(self, mock_internal, operateur):
        client_id = str(uuid.uuid4())
        cmd_id = str(uuid.uuid4())
        mock_internal.return_value = (200, {
            "idCommande": cmd_id,
            "idClientRef": client_id,
            "montantTotal": "5000",
            "statutCommande": "EN_ATTENTE_PAIEMENT",
            "expireReservationA": (timezone.now() + timedelta(minutes=10)).isoformat(),
        })
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {base_tests._jwt(client_id, 'CLIENT')}")
        return self.client.post(
            "/api/v1/paiements",
            {"idCommande": cmd_id, "montantFcfa": 5000, "operateur": operateur},
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
            format="json",
        )

    @patch("payments.services.call_internal_service")
    def test_especes_est_un_paiement_a_la_livraison(self, mock_internal):
        r = self._payer(mock_internal, "ESPECES")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.data["operateur"], "ESPECES")
        self.assertEqual(r.data["mode_paiement"], "ESPECES_LIVRAISON")

    @patch("payments.services.call_internal_service")
    def test_cash_ancienne_valeur_du_swagger_reste_acceptee(self, mock_internal):
        r = self._payer(mock_internal, "CASH")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.data["operateur"], "ESPECES")

    def test_swagger_propose_especes(self):
        from drf_spectacular.generators import SchemaGenerator

        schema = SchemaGenerator().get_schema(request=None, public=True)
        choix = schema["components"]["schemas"]["PaiementInitierRequest"]["properties"]["operateur"]["enum"]
        self.assertIn("ESPECES", choix)
        self.assertNotIn("CASH", choix)
