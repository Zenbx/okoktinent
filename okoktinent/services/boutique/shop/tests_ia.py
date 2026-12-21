"""Tests ajoutes par la branche ia (module separe pour eviter les conflits de fusion)."""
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

from shop.tests import _PUB, _jwt  # noqa: E402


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

    @patch("shop.ia.call_internal_service", return_value=(503, {}))
    @patch("shop.ia._post_json")
    def test_sale_event_is_anonymous_and_pushed_in_batch(self, mock_post, _mock_livraison):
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

    @patch("shop.ia.call_internal_service")
    @patch("shop.ia._post_json")
    def test_sale_event_carries_slot_label_and_never_the_slot_id(self, mock_post, mock_livraison):
        cmd = self._paid_order()
        Commande.objects.filter(pk=cmd.pk).update(reference="OKK-E0")
        autre = self._paid_order()
        Commande.objects.filter(pk=autre.pk).update(id_creneau_ref=cmd.id_creneau_ref)
        autre.refresh_from_db()
        ia.queue_sale(cmd)
        ia.queue_sale(autre)
        mock_livraison.return_value = (200, {"libelleIa": "jeudi-12h"})
        mock_post.return_value = (200, {"acceptes": 2})
        self.assertEqual(ia.push_ia_events(), 2)
        lot = mock_post.call_args.args[1]
        self.assertEqual([e["creneau"] for e in lot], ["jeudi-12h", "jeudi-12h"])
        self.assertNotIn(str(cmd.id_creneau_ref), json.dumps(lot))
        self.assertNotIn("_idCreneauRef", json.dumps(lot))
        self.assertEqual(mock_livraison.call_count, 1)  # un seul appel par creneau et par lot
        self.assertTrue(mock_livraison.call_args.args[0].endswith(f"/creneaux/{cmd.id_creneau_ref}"))

    @patch("shop.ia.call_internal_service", return_value=(503, {}))
    @patch("shop.ia._post_json", return_value=(200, {"acceptes": 1}))
    def test_slot_unknown_or_livraison_down_sends_sale_without_slot(self, mock_post, _mock_livraison):
        ia.queue_sale(self._paid_order())
        self.assertEqual(ia.push_ia_events(), 1)
        evt = mock_post.call_args.args[1][0]
        self.assertNotIn("creneau", evt)
        self.assertNotIn("_idCreneauRef", evt)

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


class IaCatalogueSwaggerTests(APITestCase):
    def test_swagger_asks_for_the_ia_token_and_the_app_key(self):
        from drf_spectacular.generators import SchemaGenerator

        op = SchemaGenerator().get_schema(request=None, public=True)["paths"]["/api/v1/ia/catalogue"]["get"]
        self.assertEqual(op["security"], [{"BearerAuth": [], "AppKeyAuth": []}])
        self.assertIn("401", op["responses"])
