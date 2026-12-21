"""Donnees de demonstration Livraison : zones de Yaounde et creneaux du pilote (mardi et jeudi, 12h-14h).

Idempotent : ce qui existe deja (meme nom de zone, meme jour et horaire) n'est ni duplique ni modifie.
  docker compose exec -T livraison python manage.py seed_demo
"""
from __future__ import annotations

from datetime import time
from decimal import Decimal

from django.core.management.base import BaseCommand

from delivery.models import CreneauHoraire, ZoneLivraison

ZONES = (
    ("Yaoundé Centre (Bastos, Essos, Mvan)", Decimal("1000")),
    ("Yaoundé Périphérie (Biyem-Assi, Odza, Mendong)", Decimal("1500")),
)
# Convention du service : 0 = lundi ... 6 = dimanche.
CRENEAUX = ((1, "mardi"), (3, "jeudi"))


class Command(BaseCommand):
    help = "Cree les zones de livraison et les creneaux mardi/jeudi 12h-14h de demonstration."

    def handle(self, *args, **options):
        for nom, tarif in ZONES:
            _, created = ZoneLivraison.objects.get_or_create(nom_zone=nom, defaults={"tarif_fcfa": tarif})
            self.stdout.write(f"Zone {nom} : {'creee' if created else 'deja presente'}")
        for jour, libelle in CRENEAUX:
            _, created = CreneauHoraire.objects.get_or_create(
                jour_semaine=jour,
                date_specifique=None,
                heure_debut=time(12, 0),
                heure_fin=time(14, 0),
                defaults={"capacite_max": 20, "statut_creneau": "ACTIF"},
            )
            self.stdout.write(f"Creneau {libelle} 12h-14h : {'cree' if created else 'deja present'}")
