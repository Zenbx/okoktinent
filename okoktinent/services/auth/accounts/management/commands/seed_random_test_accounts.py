"""Cree des comptes de test aleatoires (CLIENT, FOURNISSEUR, LIVREUR) pour l'equipe frontend et les tests de charge.

Chaque compte recoit un numero fictif aleatoire dans la plage reservee +2376991XXXXXX (jamais attribuee a une vraie
personne, distincte des 3 comptes fixes de seed_test_accounts) et un nom tire au hasard. Les comptes sont actifs.

Exemples (a lancer par le proprietaire) :
  docker compose exec -T auth python manage.py seed_random_test_accounts --count 6
  docker compose exec -T auth python manage.py seed_random_test_accounts --count 4 --role CLIENT
  docker compose exec -T -e SEED_TEST_PASSWORD='MotDePasseCommun' auth python manage.py seed_random_test_accounts --count 10
  docker compose exec -T auth python manage.py seed_random_test_accounts --purge

Mot de passe : SEED_TEST_PASSWORD s'il est defini (le meme pour tous), sinon un mot de passe aleatoire par compte,
affiche UNE SEULE FOIS. --purge supprime uniquement les comptes de la plage aleatoire cote Auth (les profils
fournisseur et livreur deja declares chez Boutique et Livraison ne sont pas retires).
"""
from __future__ import annotations

import secrets

from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.management.commands.seed_test_accounts import _new_password, provision_role_profile
from accounts.models import CompteUtilisateur, RoleActeur
from accounts.services import _log_audit, ensure_default_roles

PREFIXE_TEL = "+2376991"
ROLES = ("CLIENT", "FOURNISSEUR", "LIVREUR")
MAX_COMPTES = 50
PRENOMS = ("Aminata", "Brice", "Carine", "Dieudonne", "Estelle", "Fabrice", "Grace", "Herve", "Ines", "Junior", "Karelle", "Landry")
NOMS = ("Mballa", "Nkou", "Tchoua", "Fotso", "Essomba", "Ngono", "Kamga", "Abena", "Mvondo", "Tagne", "Owona", "Biya")


def _telephone_libre() -> str:
    for _ in range(20):
        tel = f"{PREFIXE_TEL}{secrets.randbelow(10**6):06d}"
        if not CompteUtilisateur.objects.filter(telephone=tel).exists():
            return tel
    raise CommandError("Impossible de trouver un numero libre dans la plage de test.")


class Command(BaseCommand):
    help = "Cree des comptes de test aleatoires actifs et affiche leurs mots de passe une seule fois."

    def add_arguments(self, parser):
        parser.add_argument("--count", type=int, default=5, help=f"Nombre de comptes a creer (1 a {MAX_COMPTES}, defaut 5).")
        parser.add_argument(
            "--role",
            action="append",
            default=[],
            choices=ROLES,
            help="Role des comptes (repetable). Par defaut : alterne CLIENT, FOURNISSEUR, LIVREUR.",
        )
        parser.add_argument("--purge", action="store_true", help="Supprime les comptes de la plage aleatoire et ne cree rien.")

    def handle(self, *args, **options):
        if options["purge"]:
            n, _ = CompteUtilisateur.objects.filter(telephone__startswith=PREFIXE_TEL).delete()
            self.stdout.write(f"{n} enregistrement(s) supprime(s) (comptes aleatoires et donnees liees cote Auth).")
            return

        count = options["count"]
        if not 1 <= count <= MAX_COMPTES:
            raise CommandError(f"--count doit etre compris entre 1 et {MAX_COMPTES}.")
        roles = options["role"] or list(ROLES)

        ensure_default_roles()
        objets_role = {r.code_role: r for r in RoleActeur.objects.filter(code_role__in=ROLES)}
        lignes = []
        for i in range(count):
            role = roles[i % len(roles)]
            password = _new_password()
            with transaction.atomic():
                user = CompteUtilisateur.objects.create(
                    role=objets_role[role],
                    nom=secrets.choice(NOMS),
                    prenom=secrets.choice(PRENOMS),
                    telephone=_telephone_libre(),
                    adresse="Yaoundé",
                    mot_de_passe_hache=make_password(password),
                    statut_compte=CompteUtilisateur.Statut.ACTIF,
                    doit_changer_mdp=False,
                    langue_preferee="fr",
                )
                _log_audit(user, "SEED_RANDOM_TEST_ACCOUNT", "127.0.0.1", {"role": role})
            code = provision_role_profile(user)
            if code and code not in (200, 201):
                self.stderr.write(f"Attention : profil {role} {user.telephone} non declare (HTTP {code}).")
            lignes.append((role, user.telephone, f"{user.prenom} {user.nom}", password))

        self.stdout.write("\n===== COMPTES DE TEST ALEATOIRES (mots de passe affiches une seule fois) =====")
        for role, tel, nom, pwd in lignes:
            self.stdout.write(f"{role:<12} {tel}  {pwd:<20} {nom}")
        self.stdout.write("============================================================================")
