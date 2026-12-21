"""Cree un compte de test actif par role (CLIENT, FOURNISSEUR, LIVREUR) pour l'equipe frontend.

Idempotent : un compte deja present n'est pas modifie (son mot de passe n'est pas reaffiche).
Les mots de passe sont generes aleatoirement et affiches UNE SEULE FOIS : a transmettre par canal prive.
Si la variable d'environnement SEED_TEST_PASSWORD est definie, ce mot de passe unique est applique a tous les comptes
(jamais ecrit dans le depot : le fournir au moment de la commande).
--reset-passwords regenere et reaffiche les mots de passe des comptes de test existants.

Le FOURNISSEUR et le LIVREUR sont aussi declares aupres de Boutique et Livraison, comme le fait
la creation de staff par l'admin. A lancer en production par le proprietaire :
  docker compose exec -T auth python manage.py seed_test_accounts
"""
from __future__ import annotations

import os
import secrets

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from okok_common.events import call_internal_service

from accounts.models import CompteUtilisateur, RoleActeur
from accounts.services import _log_audit, ensure_default_roles

# Pas de compte ADMIN de test : l'administrateur reel est cree au deploiement par seed_admin.
# Numeros fictifs reserves aux tests (plage +23769900000x), jamais attribues a une vraie personne.
TEST_ACCOUNTS = (
    {"role": "CLIENT", "telephone": "+237699000001", "nom": "Test", "prenom": "Client"},
    {"role": "FOURNISSEUR", "telephone": "+237699000002", "nom": "Test", "prenom": "Fournisseur"},
    {"role": "LIVREUR", "telephone": "+237699000003", "nom": "Test", "prenom": "Livreur"},
)


def _new_password() -> str:
    """Mot de passe commun si SEED_TEST_PASSWORD est defini (8 a 128 caracteres), sinon un mot de passe aleatoire."""
    commun = os.environ.get("SEED_TEST_PASSWORD", "")
    if commun:
        if not 8 <= len(commun) <= 128:
            raise CommandError("SEED_TEST_PASSWORD doit contenir entre 8 et 128 caracteres.")
        return commun
    # Lettres, chiffres et un symbole : respecte les regles de mot de passe et se recopie facilement.
    return f"Ok{secrets.token_urlsafe(9)}!7"


def provision_role_profile(user: CompteUtilisateur) -> int:
    """Declare le fournisseur ou le livreur aupres du service concerne. Renvoie le code HTTP (0 si sans objet)."""
    role = user.role.code_role
    if role == "FOURNISSEUR":
        code, _ = call_internal_service(
            f"{settings.BOUTIQUE_INTERNAL_URL}/fournisseurs",
            method="POST",
            payload={
                "idUtilisateur": str(user.id_utilisateur),
                "nomEtablissement": "Cuisine Test OkokTinent",
                "telephone": user.telephone,
                "adresse": "Yaoundé",
                "nomResponsable": f"{user.prenom} {user.nom}",
            },
        )
        return code
    if role == "LIVREUR":
        code, _ = call_internal_service(
            f"{settings.LIVRAISON_INTERNAL_URL}/livreurs",
            method="POST",
            payload={
                "idUtilisateur": str(user.id_utilisateur),
                "nom": user.nom,
                "prenom": user.prenom,
                "telephone": user.telephone,
                "vehicule": "Mototaxi",
            },
        )
        return code
    return 0


class Command(BaseCommand):
    help = "Cree un compte de test actif par role et affiche les mots de passe une seule fois."

    def add_arguments(self, parser):
        parser.add_argument("--reset-passwords", action="store_true", help="Regenere les mots de passe des comptes de test existants.")
        parser.add_argument(
            "--email",
            action="append",
            default=[],
            metavar="ROLE=adresse",
            help="Adresse e-mail d'un compte, ex. --email CLIENT=jeff@example.com (pour recevoir les e-mails).",
        )

    def handle(self, *args, **options):
        ensure_default_roles()
        emails = {}
        for item in options["email"]:
            role, _, addr = item.partition("=")
            emails[role.strip().upper()] = addr.strip() or None

        lignes = []
        for spec in TEST_ACCOUNTS:
            user = CompteUtilisateur.objects.select_related("role").filter(telephone=spec["telephone"]).first()
            password = None
            if user is None:
                password = _new_password()
                with transaction.atomic():
                    user = CompteUtilisateur.objects.create(
                        role=RoleActeur.objects.get(code_role=spec["role"]),
                        nom=spec["nom"],
                        prenom=spec["prenom"],
                        telephone=spec["telephone"],
                        email=emails.get(spec["role"]),
                        adresse="Yaoundé",
                        mot_de_passe_hache=make_password(password),
                        statut_compte=CompteUtilisateur.Statut.ACTIF,
                        doit_changer_mdp=False,
                        langue_preferee="fr",
                    )
                    _log_audit(user, "SEED_TEST_ACCOUNT", "127.0.0.1", {"role": spec["role"]})
                etat = "cree"
            elif user.role.code_role != spec["role"]:
                self.stderr.write(f"{spec['telephone']} existe deja avec le role {user.role.code_role} : ignore.")
                continue
            elif options["reset_passwords"]:
                password = _new_password()
                user.mot_de_passe_hache = make_password(password)
                user.statut_compte = CompteUtilisateur.Statut.ACTIF
                user.save(update_fields=["mot_de_passe_hache", "statut_compte"])
                _log_audit(user, "SEED_TEST_ACCOUNT_RESET", "127.0.0.1", {"role": spec["role"]})
                etat = "mot de passe regenere"
            else:
                etat = "deja present"

            code = provision_role_profile(user)
            if code and code not in (200, 201):
                self.stderr.write(f"Attention : profil {spec['role']} non declare (HTTP {code}). Relancer la commande plus tard.")
            lignes.append((spec["role"], spec["telephone"], password or "(inchange)", etat))

        self.stdout.write("\n===== COMPTES DE TEST (mots de passe affiches une seule fois) =====")
        for role, tel, pwd, etat in lignes:
            self.stdout.write(f"{role:<12} {tel}  {pwd:<20} {etat}")
        self.stdout.write("=================================================================")
        self.stdout.write("Connexion : POST /api/v1/auth/login avec telephone + motDePasse (en-tete X-App-Key).")
