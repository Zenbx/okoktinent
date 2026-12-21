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

from django.core.management import call_command

from shop.models import Commande, EvenementOutbox, Produit
from shop.services import OUTBOX_MAX_TENTATIVES, BoutiqueService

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

        # 4. Cart lines differentiate supplements  + delete line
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
        self.assertTrue(any(c.args and c.args[0].endswith("/livraisons") for c in mock_svc_int.call_args_list))
        self.assertFalse(EvenementOutbox.objects.filter(type_evenement="LIVRAISON_A_CREER").exists())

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

    @patch.dict(os.environ, {"INTERNAL_SERVICE_TOKEN": "s2s-btq"})
    @patch("shop.views.call_internal_service")
    @patch("shop.services.call_internal_service")
    def test_frontend_evolutions_b01_to_b07_b11_b13_b16_b18(self, mock_svc_int, mock_view_int):
        mock_svc_int.return_value = (201, {"tarif_fcfa": 1000})
        admin_id, fourn_id, client_id = str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())

        # Menu + Produit image_url + ?mine=true + GET /produits/{id} + PATCH/DELETE menu
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_jwt(admin_id, 'ADMIN')}")
        rm = self.client.post("/api/v1/menus", {"nom": "Menu B16", "categorie": "FEUILLES_CONDITIONNEES"}, format="json")
        menu_id = rm.data["id_menu"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_jwt(fourn_id, 'FOURNISSEUR')}")
        rp = self.client.post("/api/v1/produits", {"idMenu": menu_id, "nom": "Okok B16", "prixFcfa": 2000, "poidsNetG": 300, "stockDisponible": 5, "imageUrl": "https://cdn.cm/okok.jpg", "statutPublication": "BROUILLON"}, format="json")
        prod_id = rp.data["id_produit"]
        self.assertEqual(rp.data["image_url"], "https://cdn.cm/okok.jpg")

        # Public cannot see BROUILLON, owner sees ?mine=true & GET /produits/{id}
        self.client.credentials()
        self.assertEqual(self.client.get(f"/api/v1/produits/{prod_id}").status_code, 404)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_jwt(fourn_id, 'FOURNISSEUR')}")
        self.assertEqual(len(self.client.get("/api/v1/produits?mine=true").data["data"]), 1)
        self.assertEqual(self.client.get(f"/api/v1/produits/{prod_id}").status_code, 200)
        self.assertEqual(self.client.patch(f"/api/v1/produits/{prod_id}", {"statutPublication": "PUBLIE"}, format="json").status_code, 200)

        # Public reads published product
        self.client.credentials()
        r_pub = self.client.get(f"/api/v1/produits/{prod_id}")
        self.assertEqual(r_pub.status_code, 200)
        self.assertIn("accompagnements", r_pub.data)

        # Admin cannot delete menu with active product -> 409
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_jwt(admin_id, 'ADMIN')}")
        self.assertEqual(self.client.delete(f"/api/v1/menus/{menu_id}").status_code, 409)
        self.assertEqual(self.client.patch(f"/api/v1/menus/{menu_id}", {"description": "Modifiée"}, format="json").status_code, 200)

        # Visitor adds to cart + PATCH quantite
        self.client.credentials()
        r_add = self.client.post("/api/v1/panier/lignes", {"idProduit": prod_id, "quantite": 3}, format="json")
        visitor_tok = r_add.data["jeton_visiteur"]
        line_id = r_add.data["lignes"][0]["id_ligne_panier"]
        r_upd = self.client.patch(f"/api/v1/panier/lignes/{line_id}", {"quantite": 1}, HTTP_X_VISITOR_TOKEN=visitor_tok, format="json")
        self.assertEqual(r_upd.status_code, 200)
        self.assertEqual(r_upd.data["lignes"][0]["quantite"], 1)
        self.assertEqual(self.client.patch(f"/api/v1/panier/lignes/{line_id}", {"quantite": 99}, HTTP_X_VISITOR_TOKEN=visitor_tok, format="json").status_code, 409)

        # Visitor checkout with nomDestinataire/telDestinataire/adresseLivraison + visitor lookup
        ro = self.client.post(
            "/api/v1/commandes",
            {
                "modeRemise": "LIVRAISON",
                "idCreneau": str(uuid.uuid4()),
                "idZone": str(uuid.uuid4()),
                "nomDestinataire": "Aïcha N.",
                "telDestinataire": "+237690123456",
                "adresseLivraison": "Mvan carrefour Abbia",
                "repereLivraison": "Portail vert",
            },
            HTTP_X_VISITOR_TOKEN=visitor_tok,
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
            format="json",
        )
        self.assertEqual(ro.status_code, 201)
        cmd_id = ro.data["id_commande"]
        ref = ro.data["reference"]
        self.assertEqual(ro.data["adresse_livraison"], "Mvan carrefour Abbia")
        self.assertEqual(self.client.get(f"/api/v1/commandes/{cmd_id}").status_code, 404)
        self.assertEqual(self.client.get(f"/api/v1/commandes/{cmd_id}?telephone=%2B237690123456").status_code, 200)
        self.assertEqual(self.client.get(f"/api/v1/commandes/suivi?reference={ref}&telephone=%2B237690123456").status_code, 200)

        # Supplier lists & reads orders containing their products (phone masked)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_jwt(fourn_id, 'FOURNISSEUR')}")
        r_flist = self.client.get("/api/v1/commandes")
        self.assertEqual(r_flist.status_code, 200)
        self.assertEqual(len(r_flist.data["data"]), 1)
        self.assertEqual(r_flist.data["data"][0]["tel_destinataire"], "")

        # Order -> Livraison & Paiement lookup + dashboards
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_jwt(admin_id, 'ADMIN')}")
        mock_view_int.return_value = (404, {"detail": "None"})
        self.assertIsNone(self.client.get(f"/api/v1/commandes/{cmd_id}/livraison").data["id_livraison"])
        mock_view_int.return_value = (200, {"id_paiement": str(uuid.uuid4()), "statut_paiement": "EN_ATTENTE"})
        self.assertEqual(self.client.get(f"/api/v1/commandes/{cmd_id}/paiement").status_code, 200)
        self.assertEqual(self.client.get("/api/v1/admin/tableau-de-bord").status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_jwt(fourn_id, 'FOURNISSEUR')}")
        self.assertEqual(self.client.get("/api/v1/fournisseur/tableau-de-bord").status_code, 200)

        # Public product reviews + supplier/admin /avis list
        self.client.credentials()
        self.assertEqual(self.client.get(f"/api/v1/produits/{prod_id}/avis").data["summary"]["nombre_avis"], 0)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_jwt(fourn_id, 'FOURNISSEUR')}")
        self.assertEqual(self.client.get("/api/v1/avis").status_code, 200)


class OpenApiContractTests(APITestCase):
    """Garde-fou : le schema Boutique doit etre complet et lisible."""

    def test_every_write_operation_has_body_and_clean_french_docs(self):
        import re

        from drf_spectacular.generators import SchemaGenerator

        schema = SchemaGenerator().get_schema(request=None, public=True)
        self.assertTrue(schema["paths"])
        for path, methods in schema["paths"].items():
            for method, op in methods.items():
                if method not in {"get", "post", "put", "patch", "delete"}:
                    continue
                label = f"{method.upper()} {path}"
                self.assertTrue(op.get("summary"), f"summary manquant : {label}")
                text = f"{op.get('summary', '')} {op.get('description', '')}"
                self.assertIsNone(re.search(r"\b(UC|B|EF)-\d", text), f"code interne dans la doc : {label}")
                if method in {"post", "put", "patch"} and "/internal/" not in path:
                    self.assertIn("requestBody", op, f"requestBody manquant : {label}")


@override_settings(JWT_PUBLIC_KEY=_PUB)
class SchedulerAndOutboxTests(APITestCase):
    """Expiration planifiee des commandes et rejeu des appels inter-services rates."""

    def _pending_order(self) -> str:
        admin_id, fourn_id, client_id = str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_jwt(admin_id, 'ADMIN')}")
        rm = self.client.post("/api/v1/menus", {"nom": "Feuilles", "categorie": "FEUILLES_CONDITIONNEES"}, format="json")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_jwt(fourn_id, 'FOURNISSEUR')}")
        rp = self.client.post("/api/v1/produits", {"idMenu": rm.data["id_menu"], "nom": "Feuilles 500g", "prixFcfa": 1500, "poidsNetG": 500, "stockDisponible": 4}, format="json")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_jwt(client_id, 'CLIENT')}")
        self.client.post("/api/v1/panier/lignes", {"idProduit": rp.data["id_produit"], "quantite": 2}, format="json")
        ro = self.client.post("/api/v1/commandes", {"modeRemise": "RETRAIT", "idCreneau": str(uuid.uuid4())}, HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()), format="json")
        self.assertEqual(ro.status_code, 201)
        self.client.credentials()
        self.produit_id = rp.data["id_produit"]
        return ro.data["id_commande"]

    @staticmethod
    def _urls(mock_int):
        return [c.args[0] for c in mock_int.call_args_list if c.args]

    @patch("shop.services.call_internal_service")
    def test_payment_confirms_slot_reservation(self, mock_int):
        mock_int.return_value = (200, {"ok": True})
        cmd_id = self._pending_order()
        BoutiqueService.confirm_payment(id_commande=cmd_id, ref_tx="TX-1")
        self.assertTrue(any(u.endswith(f"/creneaux/reservations/{cmd_id}/confirm") for u in self._urls(mock_int)))
        self.assertFalse(EvenementOutbox.objects.filter(type_evenement="CRENEAU_A_CONFIRMER").exists())

    @patch("shop.services.call_internal_service")
    def test_failed_slot_confirmation_is_replayed_until_success(self, mock_int):
        mock_int.return_value = (200, {"ok": True})
        cmd_id = self._pending_order()
        mock_int.return_value = (503, {})
        BoutiqueService.confirm_payment(id_commande=cmd_id, ref_tx="TX-1")
        evt = EvenementOutbox.objects.get(type_evenement="CRENEAU_A_CONFIRMER")
        self.assertEqual(evt.statut_publication, "EN_ATTENTE")

        self.assertEqual(BoutiqueService.replay_outbox(), 0)  # pas encore l'heure
        EvenementOutbox.objects.filter(pk=evt.pk).update(prochaine_tentative=timezone.now() - timedelta(seconds=1))
        self.assertEqual(BoutiqueService.replay_outbox(), 0)  # Livraison toujours en panne
        evt.refresh_from_db()
        self.assertEqual((evt.statut_publication, evt.nb_tentatives), ("EN_ATTENTE", 2))
        self.assertGreater(evt.prochaine_tentative, timezone.now() + timedelta(seconds=90))  # delai double

        mock_int.return_value = (200, {"ok": True})
        EvenementOutbox.objects.filter(pk=evt.pk).update(prochaine_tentative=timezone.now() - timedelta(seconds=1))
        self.assertEqual(BoutiqueService.replay_outbox(), 1)
        evt.refresh_from_db()
        self.assertEqual(evt.statut_publication, "PUBLIE")
        self.assertIsNotNone(evt.publie_a)

    @patch("shop.services.call_internal_service")
    def test_outbox_gives_up_after_max_attempts(self, mock_int):
        mock_int.return_value = (503, {})
        evt = EvenementOutbox.objects.create(
            type_evenement="CRENEAU_A_CONFIRMER", charge_json={"id_commande": str(uuid.uuid4())},
            nb_tentatives=OUTBOX_MAX_TENTATIVES - 1, prochaine_tentative=timezone.now() - timedelta(seconds=1),
        )
        with self.assertLogs("okok.boutique", level="ERROR"):
            BoutiqueService.replay_outbox()
        evt.refresh_from_db()
        self.assertEqual(evt.statut_publication, "ECHEC")

    @patch("shop.services.call_internal_service")
    def test_refund_replay_stops_on_client_error_and_retries_on_server_error(self, mock_int):
        past = timezone.now() - timedelta(seconds=1)
        a = EvenementOutbox.objects.create(type_evenement="REMBOURSEMENT_A_RELANCER", charge_json={"id_commande": str(uuid.uuid4()), "motif": "x"}, nb_tentatives=1, prochaine_tentative=past)
        mock_int.return_value = (409, {"detail": "Aucun paiement payé remboursable."})
        BoutiqueService.replay_outbox()
        a.refresh_from_db()
        self.assertEqual(a.statut_publication, "PUBLIE")
        self.assertEqual(mock_int.call_args.kwargs["payload"]["motif"], "x")

        b = EvenementOutbox.objects.create(type_evenement="REMBOURSEMENT_A_RELANCER", charge_json={"id_commande": str(uuid.uuid4()), "motif": "y"}, nb_tentatives=1, prochaine_tentative=past)
        mock_int.return_value = (503, {})
        BoutiqueService.replay_outbox()
        b.refresh_from_db()
        self.assertEqual(b.statut_publication, "EN_ATTENTE")

    @patch("shop.services.call_internal_service")
    def test_delivery_creation_not_replayed_for_order_no_longer_ready(self, mock_int):
        mock_int.return_value = (200, {"ok": True})
        cmd_id = self._pending_order()  # statut EN_ATTENTE_PAIEMENT, pas PRETE
        mock_int.reset_mock()
        evt = EvenementOutbox.objects.create(type_evenement="LIVRAISON_A_CREER", charge_json={"id_commande": cmd_id}, nb_tentatives=1, prochaine_tentative=timezone.now() - timedelta(seconds=1))
        BoutiqueService.replay_outbox()
        evt.refresh_from_db()
        self.assertEqual(evt.statut_publication, "PUBLIE")
        self.assertFalse(mock_int.called)

    @patch("shop.services.call_internal_service")
    def test_run_scheduler_once_expires_unpaid_orders(self, mock_int):
        mock_int.return_value = (200, {"ok": True})
        cmd_id = self._pending_order()
        Commande.objects.filter(id_commande=cmd_id).update(expire_reservation_a=timezone.now() - timedelta(minutes=1))
        call_command("run_scheduler", "--once")
        self.assertEqual(Commande.objects.get(id_commande=cmd_id).statut_commande, "EXPIREE")
        p = Produit.objects.get(id_produit=self.produit_id)
        self.assertEqual((p.stock_disponible, p.stock_reserve), (4, 0))
        self.assertTrue(any(u.endswith(f"/creneaux/reservations/{cmd_id}") for u in self._urls(mock_int)))


from shop import ia  # noqa: E402
import json  # noqa: E402

from shop.models import Accompagnement, Avis, Fournisseur, LigneCommande, Menu  # noqa: E402

IA_SETTINGS = {"JWT_PUBLIC_KEY": _PUB, "AI_SERVICE_TOKEN": "jeton-ia-factice", "IA_CATALOGUE_TOKEN": "jeton-catalogue-factice", "OKOK_REDIS_CACHE": None}


@override_settings(**IA_SETTINGS)
class IaIntegrationTests(APITestCase):
    def setUp(self):
        f = Fournisseur.objects.create(id_utilisateur_ref=uuid.uuid4(), nom_etablissement="Cuisine Ndi", telephone="+237690000222")
        self.menu = Menu.objects.create(nom="Okok naturel", categorie="OKOK")
        self.p1 = Produit.objects.create(menu=self.menu, fournisseur=f, nom="Okok portion", prix_fcfa=1500, poids_net_g=450, stock_disponible=10, allergenes="arachide, gluten")
        self.p_brouillon = Produit.objects.create(menu=self.menu, fournisseur=f, nom="Brouillon", prix_fcfa=1, poids_net_g=1, statut_publication="BROUILLON")
        self.acc = Accompagnement.objects.create(nom="Bâton de manioc")

    # ---- proxy recommandations
    @patch("shop.ia._post_json")
    def test_recommendations_forward_contract_fields_and_drop_unknown_items(self, mock_post):
        mock_post.return_value = (200, {"items": [
            {"idProduit": str(self.p1.id_produit), "type": "produit", "score": 0.9, "motif": "Populaire"},
            {"idProduit": str(self.p_brouillon.id_produit), "type": "produit", "score": 0.8, "motif": "x"},
            {"idProduit": str(uuid.uuid4()), "type": "produit", "score": 0.7, "motif": "inconnu"},
            {"idProduit": str(self.acc.id_accompagnement), "type": "accompagnement", "score": 0.6, "motif": "Souvent pris avec"},
        ], "strategie": "panier"})
        r = self.client.post("/api/v1/ia/recommendations", {"contexte": "home", "limite": 3, "telephone": "+237690000000"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual([i["idProduit"] for i in r.data["items"]], [str(self.p1.id_produit), str(self.acc.id_accompagnement)])
        self.assertEqual(r.data["strategie"], "panier")
        url, body = mock_post.call_args.args
        self.assertTrue(url.endswith("/api/v1/ia/recommendations"))
        self.assertNotIn("telephone", body)  # champ hors contrat jamais transmis
        self.assertEqual(mock_post.call_args.kwargs["timeout"], 1.5)
        self.assertEqual(mock_post.call_args.kwargs["token"], "")  # visiteur : pas d'historique, pas de jeton

    @patch("shop.ia._post_json", return_value=(0, {}))
    def test_ia_down_gives_empty_list_never_an_error(self, _mock):
        r = self.client.post("/api/v1/ia/recommendations", {"contexte": "home"}, format="json")
        self.assertEqual((r.status_code, r.data), (200, {"items": [], "strategie": "defaut"}))

    def test_product_context_requires_product_id(self):
        self.assertEqual(self.client.post("/api/v1/ia/recommendations", {"contexte": "product"}, format="json").status_code, 422)
        self.assertEqual(self.client.post("/api/v1/ia/recommendations", {"contexte": "autre"}, format="json").status_code, 422)

    @patch("shop.ia._post_json", return_value=(200, {"items": [], "strategie": "personnalise"}))
    def test_logged_client_history_is_sent_without_identity(self, mock_post):
        client_id = str(uuid.uuid4())
        cmd = Commande.objects.create(reference="OKK-H1", id_client_ref=client_id, statut_commande="LIVREE", montant_produits=1500, montant_total=1500, mode_remise="RETRAIT", id_creneau_ref=uuid.uuid4(), expire_reservation_a=timezone.now())
        LigneCommande.objects.create(commande=cmd, produit=self.p1, nom_produit_snapshot="x", prix_unitaire_snapshot=1500, quantite=1, sous_total=1500)
        Avis.objects.create(produit=self.p1, commande=cmd, id_client_ref=client_id, note=5)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_jwt(client_id, 'CLIENT')}")
        self.client.post("/api/v1/ia/recommendations", {"contexte": "home"}, format="json")
        body = mock_post.call_args.args[1]
        self.assertEqual(body["historique"], [{"idMenu": str(self.menu.id_menu), "nbAchats": 1, "notes": [5]}])
        self.assertNotIn(client_id, json.dumps(body))
        self.assertEqual(mock_post.call_args.kwargs["token"], "jeton-ia-factice")

    # ---- catalogue pour l'IA
    def test_catalogue_requires_token_and_has_no_personal_data(self):
        self.assertEqual(self.client.get("/api/v1/ia/catalogue").status_code, 401)
        self.assertEqual(self.client.get("/api/v1/ia/catalogue", HTTP_AUTHORIZATION="Bearer faux").status_code, 401)
        r = self.client.get("/api/v1/ia/catalogue", HTTP_AUTHORIZATION="Bearer jeton-catalogue-factice")
        self.assertEqual(r.status_code, 200)
        p = next(x for x in r.data["produits"] if x["id_produit"] == str(self.p1.id_produit))
        self.assertEqual((p["prix_fcfa"], p["allergenes"], p["categorie"]), (1500, ["arachide", "gluten"], "OKOK"))
        self.assertNotIn("+237690000222", json.dumps(r.data))
        self.assertNotIn("Cuisine Ndi", json.dumps(r.data))

    @override_settings(IA_CATALOGUE_TOKEN="")
    def test_catalogue_closed_when_no_token_configured(self):
        self.assertEqual(self.client.get("/api/v1/ia/catalogue", HTTP_AUTHORIZATION="Bearer ").status_code, 401)

    # ---- evenements
    def _paid_order(self):
        cmd = Commande.objects.create(reference="OKK-E1", id_client_ref=uuid.uuid4(), statut_commande="CONFIRMEE", montant_produits=3000, montant_total=3000, mode_remise="RETRAIT", id_creneau_ref=uuid.uuid4(), expire_reservation_a=timezone.now())
        LigneCommande.objects.create(commande=cmd, produit=self.p1, accompagnement=self.acc, nom_produit_snapshot="x", prix_unitaire_snapshot=1500, quantite=2, sous_total=3000)
        return cmd

    @patch("shop.ia._post_json")
    def test_sale_event_is_anonymous_and_pushed_in_batch(self, mock_post):
        cmd = self._paid_order()
        ia.queue_sale(cmd)
        ia.queue_sale(cmd)  # meme idEvenement : l'IA ignore le doublon
        evt = EvenementOutbox.objects.filter(type_evenement="IA_EVENEMENT").first().charge_json
        self.assertEqual(evt["typeEvenement"], "VENTE_PAYEE")
        self.assertEqual(evt["lignes"], [{"idProduit": str(self.p1.id_produit), "quantite": 2, "idAccompagnement": str(self.acc.id_accompagnement)}])
        self.assertNotIn(str(cmd.id_commande), json.dumps(evt))
        self.assertNotIn(str(cmd.id_client_ref), json.dumps(evt))
        self.assertEqual(evt["idCommandeAnonyme"], ia.anonymous_order_id(cmd.id_commande))

        mock_post.return_value = (200, {"acceptes": 1, "doublons": 1, "rejetes": 0})
        self.assertEqual(ia.push_ia_events(), 2)
        url, lot = mock_post.call_args.args
        self.assertTrue(url.endswith("/api/v1/ia/evenements"))
        self.assertEqual(len(lot), 2)
        self.assertEqual(lot[0]["idEvenement"], lot[1]["idEvenement"])
        self.assertEqual(EvenementOutbox.objects.filter(type_evenement="IA_EVENEMENT", statut_publication="PUBLIE").count(), 2)
        self.assertEqual(ia.push_ia_events(), 0)

    @patch("shop.ia._post_json", return_value=(503, {}))
    def test_ia_down_keeps_events_for_later(self, _mock):
        ia.queue_cancellation(self._paid_order())
        self.assertEqual(ia.push_ia_events(), 0)
        row = EvenementOutbox.objects.get(type_evenement="IA_EVENEMENT")
        self.assertEqual((row.statut_publication, row.nb_tentatives), ("EN_ATTENTE", 1))
        self.assertGreater(row.prochaine_tentative, timezone.now())

    @override_settings(AI_SERVICE_TOKEN="")
    def test_no_event_queued_without_ia_token(self):
        ia.queue_sale(self._paid_order())
        self.assertFalse(EvenementOutbox.objects.filter(type_evenement="IA_EVENEMENT").exists())

    @patch.dict(os.environ, {"INTERNAL_SERVICE_TOKEN": "s2s-btq"})
    def test_delivery_failure_and_review_removal_queue_events(self):
        cmd = self._paid_order()
        Commande.objects.filter(pk=cmd.pk).update(statut_commande="EN_LIVRAISON")
        r = self.client.post(f"/internal/commandes/{cmd.id_commande}/status", {"statut": "ECHEC_LIVRAISON"}, HTTP_X_INTERNAL_SERVICE_TOKEN="s2s-btq", format="json")
        self.assertEqual(r.status_code, 200)
        types = [e.charge_json["typeEvenement"] for e in EvenementOutbox.objects.filter(type_evenement="IA_EVENEMENT")]
        self.assertEqual(types, ["INCIDENT"])
        ia.queue_review_removed(uuid.uuid4())
        self.assertEqual(EvenementOutbox.objects.filter(type_evenement="IA_EVENEMENT").last().charge_json["statutModeration"], "SUPPRIME")

    @patch("shop.services.call_internal_service", return_value=(200, {"ok": True}))
    def test_payment_confirmation_queues_sale_and_admin_cancel_queues_cancellation(self, _mock):
        cmd = self._paid_order()
        Commande.objects.filter(pk=cmd.pk).update(statut_commande="EN_ATTENTE_PAIEMENT")
        BoutiqueService.confirm_payment(id_commande=str(cmd.id_commande), ref_tx="TX-IA")
        BoutiqueService.cancel_order(id_commande=str(cmd.id_commande), motif="test", actor_id=str(uuid.uuid4()), actor_role="ADMIN")
        types = [e.charge_json["typeEvenement"] for e in EvenementOutbox.objects.filter(type_evenement="IA_EVENEMENT").order_by("date_creation")]
        self.assertEqual(types, ["VENTE_PAYEE", "ANNULATION"])
