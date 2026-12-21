"""Catalogue de demonstration Boutique : les plats d'okok du pilote, accompagnements et supplements.

Les prix et les stocks sont des valeurs de DEMONSTRATION, a remplacer par le vrai catalogue.
Les produits sont rattaches au fournisseur de test (cree par `seed_test_accounts` du service auth).
Idempotent : rien n'est duplique ni modifie si le nom existe deja.
  docker compose exec -T boutique python manage.py seed_demo
"""
from __future__ import annotations

from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from shop.models import Accompagnement, Fournisseur, Menu, MenuAccompagnement, MenuSupplement, Produit, Supplement

ACCOMPAGNEMENTS = ("Bâton de manioc", "Manioc vapeur", "Plantain")
SUPPLEMENTS = (("Sachet de sucre blanc", Decimal("100")), ("Sachet de sucre brun", Decimal("150")))

# (nom du menu, categorie, prix d'une portion, supplements autorises, allergenes)
MENUS = (
    ("Okok naturel", "OKOK", Decimal("1500"), (), "arachide"),
    ("Okok au sucre blanc", "OKOK", Decimal("1500"), ("Sachet de sucre blanc",), "arachide"),
    ("Okok au sucre brun", "OKOK", Decimal("1700"), ("Sachet de sucre brun",), "arachide"),
    ("Okok au plantain mûr", "OKOK", Decimal("2000"), ("Sachet de sucre blanc",), "arachide"),
)
FEUILLES = ("Feuilles d'okok conditionnées", "FEUILLES_CONDITIONNEES", Decimal("1000"))


class Command(BaseCommand):
    help = "Cree le catalogue de demonstration (menus, produits, accompagnements, supplements)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--fournisseur-telephone",
            default="+237699000002",
            help="Telephone du fournisseur proprietaire des produits (defaut : le fournisseur de test).",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        fournisseur = Fournisseur.objects.filter(telephone=options["fournisseur_telephone"]).first()
        if not fournisseur:
            raise CommandError(
                "Fournisseur introuvable. Lancer d'abord, dans auth : python manage.py seed_test_accounts"
            )

        accomp = {nom: Accompagnement.objects.get_or_create(nom=nom)[0] for nom in ACCOMPAGNEMENTS}
        supp = {
            nom: Supplement.objects.get_or_create(nom=nom, defaults={"prix_fcfa": prix, "unite": "sachet"})[0]
            for nom, prix in SUPPLEMENTS
        }

        crees = 0
        for nom, categorie, prix, supplements, allergenes in MENUS:
            menu, _ = Menu.objects.get_or_create(nom=nom, defaults={"categorie": categorie, "description": f"{nom}, plat du pilote OkokTinent."})
            for a in accomp.values():
                MenuAccompagnement.objects.get_or_create(menu=menu, accompagnement=a)
            for s in supplements:
                MenuSupplement.objects.get_or_create(menu=menu, supplement=supp[s])
            crees += self._produit(menu, fournisseur, f"{nom} (portion)", prix, 450, allergenes)

        nom, categorie, prix = FEUILLES
        menu, _ = Menu.objects.get_or_create(nom=nom, defaults={"categorie": categorie, "description": "Feuilles d'okok lavées et coupées, prêtes à cuisiner."})
        crees += self._produit(menu, fournisseur, "Feuilles d'okok 500 g", prix, 500, "", unite="SACHET")

        self.stdout.write(self.style.SUCCESS(f"Catalogue de demonstration pret ({crees} produit(s) cree(s))."))

    @staticmethod
    def _produit(menu, fournisseur, nom, prix, poids, allergenes, unite="PLAT") -> int:
        _, created = Produit.objects.get_or_create(
            menu=menu,
            nom=nom,
            defaults={
                "fournisseur": fournisseur,
                "prix_fcfa": prix,
                "poids_net_g": poids,
                "unite_vente": unite,
                "allergenes": allergenes,
                "stock_disponible": 50,
                "statut_publication": "PUBLIE",
            },
        )
        return int(created)
