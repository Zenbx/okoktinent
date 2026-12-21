"""Tests ajoutes par la branche admin (module separe pour eviter les conflits de fusion)."""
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
from delivery.models import CreneauHoraire, IncidentLivraison, Livraison, ReservationCreneau, ZoneLivraison

from delivery.tests import _PUB, _jwt  # noqa: E402


from delivery.models import Livreur  # noqa: E402


@override_settings(JWT_PUBLIC_KEY=_PUB)
class LivreursAdminTests(APITestCase):
    def setUp(self):
        self.z1 = ZoneLivraison.objects.create(nom_zone="Centre", tarif_fcfa=1000)
        self.z2 = ZoneLivraison.objects.create(nom_zone="Périphérie", tarif_fcfa=1500)
        self.l1 = Livreur.objects.create(id_utilisateur_ref=uuid.uuid4(), zone_principale=self.z1, nom="Atangana", telephone="+237690000301")
        self.l2 = Livreur.objects.create(id_utilisateur_ref=uuid.uuid4(), zone_principale=self.z2, nom="Bella", telephone="+237690000302", disponibilite=False)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_jwt(str(uuid.uuid4()), 'ADMIN')}")

    def test_list_with_filters(self):
        self.assertEqual(len(self.client.get("/api/v1/livreurs").data["data"]), 2)
        r = self.client.get(f"/api/v1/livreurs?idZone={self.z2.id_zone}")
        self.assertEqual([x["nom"] for x in r.data["data"]], ["Bella"])
        self.assertEqual([x["nom"] for x in self.client.get("/api/v1/livreurs?disponible=true").data["data"]], ["Atangana"])

    def test_patch_zone_and_deactivate(self):
        url = f"/api/v1/livreurs/{self.l1.id_livreur}"
        r = self.client.patch(url, {"idZone": str(self.z2.id_zone), "statut": "INACTIF", "plaque": "LT-123"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual((r.data["nom_zone"], r.data["statut"], r.data["disponibilite"], r.data["plaque_immatriculation"]), ("Périphérie", "INACTIF", False, "LT-123"))
        self.assertEqual(self.client.patch(url, {"idZone": str(uuid.uuid4())}, format="json").status_code, 422)
        self.assertEqual(self.client.patch(url, {"statut": "VACANCES"}, format="json").status_code, 422)
        self.assertEqual(self.client.patch(f"/api/v1/livreurs/{uuid.uuid4()}", {"statut": "ACTIF"}, format="json").status_code, 404)

    def test_only_admin(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_jwt(str(self.l1.id_utilisateur_ref), 'LIVREUR')}")
        self.assertEqual(self.client.get("/api/v1/livreurs").status_code, 403)
        self.assertEqual(self.client.patch(f"/api/v1/livreurs/{self.l1.id_livreur}", {"statut": "ACTIF"}, format="json").status_code, 403)
        self.assertEqual(self.client.get("/api/v1/livreurs/me").status_code, 200)  # route livreur intacte
