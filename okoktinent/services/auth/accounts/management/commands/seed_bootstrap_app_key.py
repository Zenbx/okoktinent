"""Commande Django idempotente pour seeder la clé bootstrap initiale (nom='bootstrap')."""
from __future__ import annotations

import os

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.app_key_service import APP_KEY_PREFIX, hash_app_key
from accounts.models import ApplicationClient
from accounts.services import _log_audit


class Command(BaseCommand):
    help = "Initialise de manière idempotente la clé d'application bootstrap depuis BOOTSTRAP_APP_KEY."

    def handle(self, *args, **options):
        if ApplicationClient.objects.filter(nom="bootstrap").exists():
            self.stdout.write(self.style.SUCCESS("Clé 'bootstrap' déjà présente — aucune action requise."))
            return

        raw_key = os.environ.get("BOOTSTRAP_APP_KEY", "").strip()
        if not raw_key:
            raise CommandError("La variable d'environnement BOOTSTRAP_APP_KEY est obligatoire.")
        if not raw_key.startswith(APP_KEY_PREFIX):
            raise CommandError(f"BOOTSTRAP_APP_KEY doit commencer par '{APP_KEY_PREFIX}'.")

        prefix = raw_key[:16]
        hashed = hash_app_key(raw_key)
        with transaction.atomic():
            app = ApplicationClient.objects.create(
                nom="bootstrap",
                description="Clé initiale générée au premier déploiement (à révoquer après création de la clé frontend).",
                prefixe_cle=prefix,
                cle_hachee=hashed,
                est_active=True,
                cree_par=None,
            )
            _log_audit(None, "SEED_BOOTSTRAP_APP_KEY", "127.0.0.1", {"id_application": str(app.id_application), "prefixe_cle": prefix})

        self.stdout.write(self.style.SUCCESS(f"Clé d'application bootstrap créée ({prefix}...)."))
