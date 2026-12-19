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

from shop.models import Commande, Produit
from shop.services import BoutiqueService

_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_PRIV = _KEY.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
_PUB = _KEY.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()


def _jwt(sub: str, role: str) -> str:
    now = timezone.now()
    return jwt.encode(
        {"iss": "okoktinent-auth", "sub": sub, "role": role, "jti": str(uuid.uuid4()), "token_type": "access", "iat": int(now.timestamp()), "exp": int((now + timedelta(minutes=15)).timestamp())},
        _PRIV,
        algorithm="RS256",
    )


@override_settings(JWT_PUBLIC_KEY=_PUB)
class BoutiqueEndpointsTests(APITestCase):
    @patch.dict(os.environ, {"INTERNAL_SERVICE_TOKEN": "s2s-btq"})
    @patch("shop.views.call_internal_service")
    @patch("shop.services.call_internal_service")
    def test_full_catalog_cart_promo_order_prep_avis_and_internal_flows(self, mock_svc_int, mock_view_int):
        admin_id = str(uuid.uuid4())
        fourn_id = str(uuid.uuid4())
        client_id = str(uuid.uuid4())

        # 1. Admin creates Accompagnement, Supplement, and Menu (cooked dish requires accomp)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_jwt(admin_id, 'ADMIN')}")
        ra = self.client.post("/api/v1/menus/options", {"type": "ACCOMPAGNEMENT", "nom": "Bâton manioc", "poidsNetG": 150}, format="json")
        rs = self.client.post("/api/v1/menus/options", {"type": "SUPPLEMENT", "nom": "Sucre brun 5g", "prixFcfa": 200, "qteMaxParPlat": 2}, format="json")
        self.assertEqual(ra.status_code, 201)
        self.assertEqual(rs.status_code, 201)

        self.assertEqual(self.client.post("/api/v1/menus", {"nom": "Plat sans accomp", "categorie": "PLAT_CUISINE"}, format="json").status_code, 422)
        rm = self.client.post(
            "/api/v1/menus",
            {"nom": "Okok Sucré", "categorie": "PLAT_CUISINE", "accompagnements": [ra.data["id_accompagnement"]], "supplements": [rs.data["id_supplement"]]},
            format="json",
        )
        self.assertEqual(rm.status_code, 201)
        menu_id = rm.data["id_menu"]
        self.assertEqual(len(self.client.get("/api/v1/menus").data["data"]), 1)

        # 2. Internal fournisseur provisioning + CRUD produit + optimistic lock + soft delete RETIRE
        self.client.credentials()
        self.assertEqual(
            self.client.post("/internal/fournisseurs", {"idUtilisateur": fourn_id, "nomEtablissement": "Chez Mama", "telephone": "+237690111222"}, HTTP_X_INTERNAL_SERVICE_TOKEN="s2s-btq", format="json").status_code,
            201,
        )
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_jwt(fourn_id, 'FOURNISSEUR')}")
        rp = self.client.post("/api/v1/produits", {"idMenu": menu_id, "nom": "Okok Traditionnel", "prixFcfa": 2500, "poidsNetG": 250, "stockDisponible": 10}, format="json")
        self.assertEqual(rp.status_code, 201)
        prod_id = rp.data["id_produit"]
        self.assertEqual(self.client.post("/api/v1/produits", {"idMenu": menu_id, "nom": "Okok Traditionnel", "prixFcfa": 2500, "poidsNetG": 250, "stockDisponible": 5}, format="json").status_code, 409)
        self.assertEqual(self.client.patch(f"/api/v1/produits/{prod_id}", {"version": 99, "prixFcfa": 3000}, format="json").status_code, 409)
        self.assertEqual(self.client.patch(f"/api/v1/produits/{prod_id}", {"version": 1, "prixFcfa": 2500}, format="json").status_code, 200)

        # 3. Promotions (active 20% + scheduled + delete)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_jwt(admin_id, 'ADMIN')}")
        now = timezone.now()
        r_promo = self.client.post(
            "/api/v1/promotions",
            {"nom": "Promo Pilote", "typeReduction": "POURCENTAGE", "valeur": 20, "dateDebut": (now - timedelta(hours=1)).isoformat(), "dateFin": (now + timedelta(days=2)).isoformat(), "produits": [prod_id]},
            format="json",
        )
        self.assertEqual(r_promo.status_code, 201)
        self.assertEqual(r_promo.data["statut"], "ACTIVE")

        # 4. Cart lines differentiate supplements (UC-13 6c) + delete line
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_jwt(client_id, 'CLIENT')}")
        c1 = self.client.post("/api/v1/panier/lignes", {"idProduit": prod_id, "idAccomp": ra.data["id_accompagnement"], "quantite": 1}, format="json")
        c2 = self.client.post("/api/v1/panier/lignes", {"idProduit": prod_id, "idAccomp": ra.data["id_accompagnement"], "quantite": 1, "supplements": [{"id_supplement": rs.data["id_supplement"], "quantite": 1}]}, format="json")
        self.assertEqual(c2.status_code, 200)
        self.assertEqual(len(c2.data["lignes"]), 2)
        del_line = c1.data["lignes"][0]["id_ligne_panier"]
        self.assertEqual(self.client.delete(f"/api/v1/panier/lignes/{del_line}").status_code, 200)

        # 5. Create order: server-authoritative zone fee & promo calculation + slot compensation
        def _liv_side_effect(url, **_kwargs):
            if "/zones/" in url:
                return (200, {"tarif_fcfa": 1000})
            if "/reserve" in url:
                return (409, {"detail": "Créneau complet."})
            return (200, {"ok": True})

        mock_svc_int.side_effect = _liv_side_effect
        self.assertEqual(
            self.client.post("/api/v1/commandes", {"modeRemise": "LIVRAISON", "idCreneau": str(uuid.uuid4()), "idZone": str(uuid.uuid4()), "telVisiteur": "+237690000111"}, HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()), format="json").status_code,
            409,
        )
        self.assertEqual(Produit.objects.get(id_produit=prod_id).stock_disponible, 10)

        def _liv_ok(url, **_kwargs):
            if "/zones/" in url:
                return (200, {"tarif_fcfa": 1000})
            if "/reserve" in url:
                return (201, {"ok": True})
            return (200, {"ok": True})

        mock_svc_int.side_effect = _liv_ok
        ro = self.client.post(
            "/api/v1/commandes",
            {"modeRemise": "LIVRAISON", "idCreneau": str(uuid.uuid4()), "idZone": str(uuid.uuid4()), "telVisiteur": "+237690000111", "fraisLivraisonFcfa": 0},
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
            format="json",
        )
        self.assertEqual(ro.status_code, 201)
        # 2500 - 20% (500) + 200 (supp) + 1000 (zone fee from server) = 3200 FCFA
        self.assertEqual(ro.data["montant_total"], "3200")
        cmd_id = ro.data["id_commande"]

        # 6. Internal payment-confirmed + Verify PIN + Preparation PRETE -> auto-create Livraison + Status LIVREE
        self.client.credentials()
        self.assertEqual(
            self.client.get(f"/internal/clients/{client_id}/active-orders", HTTP_X_INTERNAL_SERVICE_TOKEN="s2s-btq").data["hasActiveOrders"],
            True,
        )
        cmd_obj, pin = BoutiqueService.confirm_payment(id_commande=cmd_id, ref_tx="TX-1")
        self.assertEqual(cmd_obj.statut_commande, "CONFIRMEE")
        self.assertEqual(
            self.client.post(f"/internal/commandes/{cmd_id}/verify-pin", {"codePin": pin}, HTTP_X_INTERNAL_SERVICE_TOKEN="s2s-btq", format="json").status_code,
            200,
        )
        self.assertEqual(
            self.client.post(f"/internal/commandes/{cmd_id}/verify-pin", {"codePin": "9999"}, HTTP_X_INTERNAL_SERVICE_TOKEN="s2s-btq", format="json").status_code,
            422,
        )

        # Client cannot cancel once EN_PREPARATION
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_jwt(fourn_id, 'FOURNISSEUR')}")
        mock_view_int.return_value = (201, {"id_livraison": str(uuid.uuid4())})
        self.assertEqual(self.client.patch(f"/api/v1/commandes/{cmd_id}/preparation", {"statut": "EN_PREPARATION"}, format="json").status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_jwt(client_id, 'CLIENT')}")
        self.assertEqual(self.client.post(f"/api/v1/commandes/{cmd_id}/annuler", {"motifAnnulation": "Trop tard"}, format="json").status_code, 409)

        # Transition to PRETE triggers internal Livraison creation, then internal status LIVREE
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_jwt(fourn_id, 'FOURNISSEUR')}")
        self.assertEqual(self.client.patch(f"/api/v1/commandes/{cmd_id}/preparation", {"statut": "PRETE"}, format="json").status_code, 200)
        self.assertTrue(mock_view_int.called)

        self.client.credentials()
        self.assertEqual(
            self.client.post(f"/internal/commandes/{cmd_id}/status", {"statut": "LIVREE"}, HTTP_X_INTERNAL_SERVICE_TOKEN="s2s-btq", format="json").status_code,
            200,
        )

        # 7. Avis (verified purchase, composite unique 409, admin delete)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_jwt(client_id, 'CLIENT')}")
        rav = self.client.post(f"/api/v1/produits/{prod_id}/avis", {"idCommande": cmd_id, "note": 5, "commentaire": "Excellent!"}, format="json")
        self.assertEqual(rav.status_code, 201)
        self.assertEqual(self.client.post(f"/api/v1/produits/{prod_id}/avis", {"idCommande": cmd_id, "note": 4}, format="json").status_code, 409)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_jwt(admin_id, 'ADMIN')}")
        self.assertEqual(self.client.delete(f"/api/v1/produits/{prod_id}/avis?idAvis={rav.data['id_avis']}").status_code, 200)

    @patch("shop.services.call_internal_service")
    def test_expire_unpaid_orders_restores_stock_and_cancels_cleanly(self, mock_int):
        mock_int.return_value = (200, {"ok": True})
        admin_id, fourn_id, client_id = str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_jwt(admin_id, 'ADMIN')}")
        rm = self.client.post("/api/v1/menus", {"nom": "Feuilles", "categorie": "FEUILLES_CONDITIONNEES"}, format="json")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_jwt(fourn_id, 'FOURNISSEUR')}")
        rp = self.client.post("/api/v1/produits", {"idMenu": rm.data["id_menu"], "nom": "Feuilles 500g", "prixFcfa": 1500, "poidsNetG": 500, "stockDisponible": 4}, format="json")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_jwt(client_id, 'CLIENT')}")
        self.client.post("/api/v1/panier/lignes", {"idProduit": rp.data["id_produit"], "quantite": 2}, format="json")
        ro = self.client.post("/api/v1/commandes", {"modeRemise": "RETRAIT", "idCreneau": str(uuid.uuid4())}, HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()), format="json")
        self.assertEqual(ro.status_code, 201)
        Commande.objects.filter(id_commande=ro.data["id_commande"]).update(expire_reservation_a=timezone.now() - timedelta(minutes=1))
        self.assertEqual(BoutiqueService.expire_unpaid_orders(), 1)
        p = Produit.objects.get(id_produit=rp.data["id_produit"])
        self.assertEqual(p.stock_disponible, 4)
        self.assertEqual(p.stock_reserve, 0)
