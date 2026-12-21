"""Mot de passe saisi faux avec une session valide : 400, comme le Swagger (module separe)."""
from unittest.mock import patch

from django.test import override_settings
from rest_framework.test import APITestCase

from accounts import tests as base_tests


@override_settings(JWT_PRIVATE_KEY=base_tests._PRIV_PEM, JWT_PUBLIC_KEY=base_tests._PUB_PEM, OKOK_REDIS_CACHE=None)
class MauvaisMotDePasseTests(APITestCase):
    def _connecter(self, tel):
        base_tests.AuthEndpointsTests._register_and_activate(self, tel)
        r = self.client.post("/api/v1/auth/login", {"telephone": tel, "motDePasse": "SecretOkok123!"}, format="json")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['accessToken']}")

    def test_changement_avec_ancien_mot_de_passe_faux(self):
        self._connecter("+237690000611")
        r = self.client.post("/api/v1/auth/change-password", {
            "ancienMotDePasse": "Faux123!", "nouveauMotDePasse": "Nouveau123!", "confirmationMotDePasse": "Nouveau123!",
        }, format="json")
        self.assertEqual(r.status_code, 400)
        # La session reste valide : pas de 401 qui ferait rafraichir le jeton.
        self.assertEqual(self.client.get("/api/v1/users/me").status_code, 200)

    @patch("accounts.services.call_internal_service", return_value=(200, {"hasActiveOrders": False}))
    def test_suppression_avec_mot_de_passe_faux_puis_correct(self, _mock):
        self._connecter("+237690000612")
        self.assertEqual(self.client.delete("/api/v1/users/me", {"motDePasse": "Faux123!"}, format="json").status_code, 400)
        self.assertEqual(self.client.delete("/api/v1/users/me", {}, format="json").status_code, 422)
        self.assertEqual(self.client.delete("/api/v1/users/me", {"motDePasse": "SecretOkok123!"}, format="json").status_code, 200)
