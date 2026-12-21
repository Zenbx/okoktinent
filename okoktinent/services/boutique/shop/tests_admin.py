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
from django.core.management import call_command
from shop.models import Commande, EvenementOutbox, Produit
from shop.services import OUTBOX_MAX_TENTATIVES, BoutiqueService

from shop.tests import _PUB, _jwt  # noqa: E402


from shop.models import Accompagnement, Fournisseur, LigneCommande, LigneCommandeSupplement, Menu, MenuSupplement, OffrePromotionnelle, Supplement  # noqa: E402


@override_settings(JWT_PUBLIC_KEY=_PUB)
class BoutiqueAdminCoverageTests(APITestCase):
    def setUp(self):
        self.f = Fournisseur.objects.create(id_utilisateur_ref=uuid.uuid4(), nom_etablissement="Cuisine A", telephone="+237690000401")
        menu = Menu.objects.create(nom="Okok", categorie="OKOK")
        self.p = Produit.objects.create(menu=menu, fournisseur=self.f, nom="Okok portion", prix_fcfa=1500, poids_net_g=450, stock_disponible=5)
        self.acc = Accompagnement.objects.create(nom="Manioc")
        self.supp = Supplement.objects.create(nom="Sucre", prix_fcfa=100)
        MenuSupplement.objects.create(menu=menu, supplement=self.supp)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_jwt(str(uuid.uuid4()), 'ADMIN')}")

    def test_suppliers_list_and_suspend_unpublishes_products(self):
        r = self.client.get("/api/v1/fournisseurs")
        self.assertEqual((r.status_code, r.data["data"][0]["nb_produits"]), (200, 1))
        r = self.client.patch(f"/api/v1/fournisseurs/{self.f.id_fournisseur}", {"statut": "SUSPENDU", "adresse": "Mvan"}, format="json")
        self.assertEqual((r.status_code, r.data["statut"], r.data["adresse"]), (200, "SUSPENDU", "Mvan"))
        self.p.refresh_from_db()
        self.assertEqual(self.p.statut_publication, "BROUILLON")
        self.assertEqual(self.client.patch(f"/api/v1/fournisseurs/{self.f.id_fournisseur}", {"nomEtablissement": " "}, format="json").status_code, 422)
        self.assertEqual(len(self.client.get("/api/v1/fournisseurs?statut=ACTIF").data["data"]), 0)

    def test_side_and_extra_edit_and_delete(self):
        r = self.client.patch(f"/api/v1/menus/options/accompagnements/{self.acc.id_accompagnement}", {"poidsNetG": 300}, format="json")
        self.assertEqual((r.status_code, r.data["poids_net_g"]), (200, 300))
        self.assertEqual(self.client.delete(f"/api/v1/menus/options/accompagnements/{self.acc.id_accompagnement}").data["actif"], False)
        r = self.client.patch(f"/api/v1/menus/options/supplements/{self.supp.id_supplement}", {"prixFcfa": 150}, format="json")
        self.assertEqual((r.status_code, int(r.data["prix_fcfa"])), (200, 150))
        # Supplement deja commande : suppression refusee.
        cmd = Commande.objects.create(reference="OKK-A1", statut_commande="LIVREE", montant_produits=1, montant_total=1, mode_remise="RETRAIT", id_creneau_ref=uuid.uuid4(), expire_reservation_a=timezone.now())
        lc = LigneCommande.objects.create(commande=cmd, produit=self.p, nom_produit_snapshot="x", prix_unitaire_snapshot=1, quantite=1, sous_total=1)
        lcs = LigneCommandeSupplement.objects.create(ligne_commande=lc, supplement=self.supp, nom_supp_snapshot="x", quantite=1, prix_unitaire_snapshot=1, sous_total=1)
        self.assertEqual(self.client.delete(f"/api/v1/menus/options/supplements/{self.supp.id_supplement}").status_code, 409)
        lcs.delete()
        self.assertEqual(self.client.delete(f"/api/v1/menus/options/supplements/{self.supp.id_supplement}").status_code, 200)
        self.assertFalse(Supplement.objects.filter(pk=self.supp.pk).exists())

    def test_promotion_patch(self):
        now = timezone.now()
        o = OffrePromotionnelle.objects.create(nom="Noel", type_reduction="POURCENTAGE", valeur=10, date_debut=now - timedelta(days=1), date_fin=now + timedelta(days=5))
        url = f"/api/v1/promotions/{o.id_offre}"
        r = self.client.patch(url, {"valeur": 20, "dateFin": (now + timedelta(days=10)).isoformat()}, format="json")
        self.assertEqual((r.status_code, float(r.data["valeur"]), r.data["statut"]), (200, 20.0, "ACTIVE"))
        self.assertEqual(self.client.patch(url, {"valeur": 150}, format="json").status_code, 422)
        self.assertEqual(self.client.patch(url, {"dateFin": (now - timedelta(days=3)).isoformat()}, format="json").status_code, 422)
        self.client.delete(url)
        self.assertEqual(self.client.patch(url, {"nom": "x"}, format="json").status_code, 409)

    def test_non_admin_refused(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_jwt(str(self.f.id_utilisateur_ref), 'FOURNISSEUR')}")
        self.assertEqual(self.client.get("/api/v1/fournisseurs").status_code, 403)
        self.assertEqual(self.client.patch(f"/api/v1/menus/options/supplements/{self.supp.id_supplement}", {"prixFcfa": 1}, format="json").status_code, 403)
