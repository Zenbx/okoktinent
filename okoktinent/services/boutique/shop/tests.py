import uuid
from datetime import timedelta
from unittest.mock import patch

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from shop.models import Produit

_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_PRIV = _KEY.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
_PUB = _KEY.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()


def _jwt(sub: str, role: str) -> str:
    now = timezone.now()
    return jwt.encode({"iss": "okoktinent-auth", "sub": sub, "role": role, "jti": str(uuid.uuid4()), "token_type": "access", "iat": int(now.timestamp()), "exp": int((now + timedelta(minutes=15)).timestamp())}, _PRIV, algorithm="RS256")


@override_settings(JWT_PUBLIC_KEY=_PUB)
class BoutiqueOrderCompensationTests(APITestCase):
    @patch("shop.services.call_internal_service")
    def test_order_compensation_when_slot_full_and_success_flow(self, mock_internal):
        admin_id = str(uuid.uuid4())
        fourn_id = str(uuid.uuid4())
        client_id = str(uuid.uuid4())

        # Admin creates menu
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_jwt(admin_id, 'ADMIN')}")
        rm = self.client.post("/api/v1/menus", {"nom": "Okok Sucré", "categorie": "OKOK"}, format="json")
        self.assertEqual(rm.status_code, 201)
        menu_id = rm.data["id_menu"]

        # Fournisseur creates product
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_jwt(fourn_id, 'FOURNISSEUR')}")
        rp = self.client.post("/api/v1/produits", {"idMenu": menu_id, "nom": "Okok Manioc", "prixFcfa": 2500, "poidsNetG": 450, "stockDisponible": 10}, format="json")
        self.assertEqual(rp.status_code, 201)
        prod_id = rp.data["id_produit"]

        # Client adds to cart
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_jwt(client_id, 'CLIENT')}")
        rc = self.client.post("/api/v1/panier/lignes", {"idProduit": prod_id, "quantite": 2}, format="json")
        self.assertEqual(rc.status_code, 200)

        # C-01 : Livraison returns 409 slot full -> local stock must roll back to 10!
        mock_internal.return_value = (409, {"detail": "Créneau complet."})
        ro_fail = self.client.post(
            "/api/v1/commandes",
            {"modeRemise": "LIVRAISON", "idCreneau": str(uuid.uuid4()), "idZone": str(uuid.uuid4()), "telVisiteur": "+237690000111", "fraisLivraisonFcfa": 1000},
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
            format="json",
        )
        self.assertEqual(ro_fail.status_code, 409)
        prod = Produit.objects.get(id_produit=prod_id)
        self.assertEqual(prod.stock_disponible, 10)
        self.assertEqual(prod.stock_reserve, 0)

        # Now Livraison returns 201 -> order created, stock reserved
        mock_internal.return_value = (201, {"ok": True})
        ro_ok = self.client.post(
            "/api/v1/commandes",
            {"modeRemise": "LIVRAISON", "idCreneau": str(uuid.uuid4()), "idZone": str(uuid.uuid4()), "telVisiteur": "+237690000111", "fraisLivraisonFcfa": 1000},
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
            format="json",
        )
        self.assertEqual(ro_ok.status_code, 201)
        prod.refresh_from_db()
        self.assertEqual(prod.stock_disponible, 8)
        self.assertEqual(prod.stock_reserve, 2)
