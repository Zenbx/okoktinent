"""Commande Django idempotente pour seeder le compte ADMIN initial au démarrage."""
from __future__ import annotations

import os

from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import CompteUtilisateur, RoleActeur
from accounts.services import _log_audit, ensure_default_roles


class Command(BaseCommand):
    help = "Initialise de manière idempotente le compte administrateur (ADMIN) de démarrage."

    def handle(self, *args, **options):
        ensure_default_roles()

        telephone = os.environ.get("SEED_ADMIN_TELEPHONE", "+237600000000").strip() or "+237600000000"
        password = os.environ.get("SEED_ADMIN_PASSWORD", "").strip()
        nom = os.environ.get("SEED_ADMIN_NOM", "Administrateur").strip() or "Administrateur"
        email = os.environ.get("SEED_ADMIN_EMAIL", "").strip() or None

        if not password:
            raise CommandError("La variable d'environnement SEED_ADMIN_PASSWORD est obligatoire.")

        if CompteUtilisateur.objects.filter(role__code_role="ADMIN").exists():
            self.stdout.write(self.style.SUCCESS("Compte ADMIN déjà présent — aucune action requise."))
            return

        if CompteUtilisateur.objects.filter(telephone=telephone).exists():
            self.stdout.write(self.style.SUCCESS(f"Compte {telephone} déjà présent — aucune action requise."))
            return

        admin_role = RoleActeur.objects.get(code_role="ADMIN")
        with transaction.atomic():
            admin = CompteUtilisateur.objects.create(
                role=admin_role,
                nom=nom,
                prenom="Système",
                telephone=telephone,
                email=email,
                mot_de_passe_hache=make_password(password),
                statut_compte=CompteUtilisateur.Statut.ACTIF,
                doit_changer_mdp=True,
                langue_preferee="fr",
            )
            _log_audit(admin, "SEED_ADMIN_INIT", "127.0.0.1", {"telephone": telephone})

        self.stdout.write(self.style.SUCCESS(f"Compte ADMIN initial créé ({telephone})."))
