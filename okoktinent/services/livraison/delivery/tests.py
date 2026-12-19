import os
import uuid
from datetime import time, timedelta
from unittest.mock import patch

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from delivery.models import CreneauHoraire, Livraison, Livreur, ZoneLivraison

_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_PRIV = _KEY.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
_PUB = _KEY.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()


def _jwt(sub: str, role: str) -> str:
    now = timezone.now()
    return jwt.encode({"iss": "okoktinent-auth", "sub": sub, "role": role, "jti": str(uuid.uuid4()), "token_type": "access", "iat": int(now.timestamp()), "exp": int((now + timedelta(minutes=15)).timestamp())}, _PRIV, algorithm="RS256")


@override_settings(JWT_PUBLIC_KEY=_PUB)
class LivraisonTests(APITestCase):
    @patch.dict(os.environ, {"INTERNAL_SERVICE_TOKEN": "test-s2s-secret"})
    @patch("delivery.services.call_internal_service")
    def test_slot_overlap_reservation_enf03_and_hot_chain(self, mock_internal):
        admin_id = str(uuid.uuid4())
        livreur_user_id = str(uuid.uuid4())

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_jwt(admin_id, 'ADMIN')}")
        rz = self.client.post("/api/v1/zones", {"nomZone": "Bastos / Ngoa-Ekelle", "tarifFcfa": 1000}, format="json")
        self.assertEqual(rz.status_code, 201)
        zone = ZoneLivraison.objects.get(id_zone=rz.data["id_zone"])

        rc1 = self.client.post("/api/v1/creneaux", {"jourSemaine": 2, "heureDebut": "12:00:00", "heureFin": "14:00:00", "capaciteMax": 1}, format="json")
        self.assertEqual(rc1.status_code, 201)
        # Overlapping slot -> 409
        rc_overlap = self.client.post("/api/v1/creneaux", {"jourSemaine": 2, "heureDebut": "13:00:00", "heureFin": "15:00:00", "capaciteMax": 5}, format="json")
        self.assertEqual(rc_overlap.status_code, 409)

        # Internal reservation R-01
        cmd_id = str(uuid.uuid4())
        self.client.credentials()
        r_res = self.client.post(f"/internal/creneaux/{rc1.data['id_creneau']}/reserve", {"idCommande": cmd_id, "ttlMin": 15}, HTTP_X_INTERNAL_SERVICE_TOKEN="test-s2s-secret", format="json")
        self.assertEqual(r_res.status_code, 201)
        # Idempotent retry -> 200
        r_res_dup = self.client.post(f"/internal/creneaux/{rc1.data['id_creneau']}/reserve", {"idCommande": cmd_id, "ttlMin": 15}, HTTP_X_INTERNAL_SERVICE_TOKEN="test-s2s-secret", format="json")
        self.assertEqual(r_res_dup.status_code, 200)
        # Second order when capacity=1 -> 409
        r_res_full = self.client.post(f"/internal/creneaux/{rc1.data['id_creneau']}/reserve", {"idCommande": str(uuid.uuid4()), "ttlMin": 15}, HTTP_X_INTERNAL_SERVICE_TOKEN="test-s2s-secret", format="json")
        self.assertEqual(r_res_full.status_code, 409)

        # ENF-03 exclusive race + PIN + <60C hot chain isolation
        cr = CreneauHoraire.objects.get(id_creneau=rc1.data["id_creneau"])
        Livreur.objects.create(id_utilisateur_ref=livreur_user_id, zone_principale=zone, nom="Tchoupo", telephone="+237691111111")
        liv1 = Livraison.objects.create(id_commande_ref=uuid.uuid4(), creneau=cr, zone=zone)
        liv2 = Livraison.objects.create(id_commande_ref=uuid.uuid4(), creneau=cr, zone=zone)

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_jwt(livreur_user_id, 'LIVREUR')}")
        self.assertEqual(self.client.post(f"/api/v1/livraisons/{liv1.id_livraison}/accepter").status_code, 200)
        self.assertEqual(self.client.post(f"/api/v1/livraisons/{liv2.id_livraison}/accepter").status_code, 409)

        # Temp < 60C -> 422 incident + isolated meal
        mock_internal.return_value = (200, {"valid": True})
        r_cold = self.client.post(f"/api/v1/livraisons/{liv1.id_livraison}/terminer", {"codeRemise": "1234", "integriteScelle": True, "tempArriveeC": 55.0}, format="json")
        self.assertEqual(r_cold.status_code, 422)
