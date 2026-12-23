"""Ecarts entre le Swagger et l'API releves par le test de bout en bout (module separe)."""
import uuid
from datetime import timedelta

from django.test import override_settings
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework.test import APITestCase

from shop.models import Fournisseur, Menu, Produit
from shop.tests import _PUB, _jwt


@override_settings(JWT_PUBLIC_KEY=_PUB)
class ContratPromotionPanierTests(APITestCase):
    def setUp(self):
        f = Fournisseur.objects.create(id_utilisateur_ref=uuid.uuid4(), nom_etablissement="Cuisine C", telephone="+237690000501")
        self.menu = Menu.objects.create(nom="Okok contrat", categorie="OKOK")
        self.p = Produit.objects.create(
            menu=self.menu, fournisseur=f, nom="Okok portion", prix_fcfa=1500, poids_net_g=450,
            stock_disponible=5, statut_publication="PUBLIE",
        )

    def _promo(self, **extra):
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {_jwt(str(uuid.uuid4()), 'ADMIN')}")
        body = {"nom": f"Promo {uuid.uuid4().hex[:4]}", "typeReduction": "POURCENTAGE", "valeur": "10",
                "dateFin": (timezone.now() + timedelta(days=3)).isoformat(), "produits": [str(self.p.id_produit)]}
        body.update(extra)
        return self.client.post("/api/v1/promotions", body, format="json")

    def test_promotion_sans_date_de_debut_commence_tout_de_suite(self):
        avant = timezone.now()
        r = self._promo()
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["statut"], "ACTIVE")
        debut = parse_datetime(str(r.data["date_debut"]))
        self.assertLessEqual(abs((debut - avant).total_seconds()), 60)

    def test_promotion_date_de_debut_invalide_ou_apres_la_fin(self):
        self.assertEqual(self._promo(dateDebut="pas une date").status_code, 422)
        self.assertEqual(self._promo(dateDebut=(timezone.now() + timedelta(days=9)).isoformat()).status_code, 422)

    def test_promotion_programmee(self):
        r = self._promo(dateDebut=(timezone.now() + timedelta(days=1)).isoformat())
        self.assertEqual((r.status_code, r.data["statut"]), (201, "PROGRAMMEE"))

    def test_ajout_au_panier_repond_200_comme_le_swagger(self):
        r = self.client.post("/api/v1/panier/lignes", {"idProduit": str(self.p.id_produit), "quantite": 1}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.data["jeton_visiteur"])
        from drf_spectacular.generators import SchemaGenerator

        op = SchemaGenerator().get_schema(request=None, public=True)["paths"]["/api/v1/panier/lignes"]["post"]
        self.assertEqual(list(op["responses"]), ["200"])
