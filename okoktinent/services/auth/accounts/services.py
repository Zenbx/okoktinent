"""Business services for Auth microservice (JWT RS256, OTP, RBAC, Lockout, Audit)."""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import uuid
from datetime import timedelta
from typing import Any

import jwt
from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.db import transaction
from django.utils import timezone
from okok_common.events import publish_domain_event
from okok_common.exceptions import (
    ConflictProblem,
    ForbiddenProblem,
    NotFoundProblem,
    TooManyRequestsProblem,
    UnauthorizedProblem,
    UnprocessableProblem,
)

from .models import (
    CompteUtilisateur,
    JetonRafraichissement,
    JournalActivite,
    RoleActeur,
    VerificationOtp,
)

DEFAULT_ROLES = [
    ("CLIENT", "Client", {"panier": True, "commande": True, "avis": True}),
    ("FOURNISSEUR", "Fournisseur", {"catalogue": True, "preparation": True}),
    ("LIVREUR", "Livreur", {"courses": True, "gps": True, "remise": True}),
    ("ADMIN", "Administrateur", {"all": True}),
    ("SUPERVISEUR", "Superviseur", {"incidents": True, "audit": True}),
]


def ensure_default_roles() -> None:
    for code, libelle, perms in DEFAULT_ROLES:
        RoleActeur.objects.get_or_create(
            code_role=code,
            defaults={"libelle": libelle, "permissions_json": perms},
        )


def _hash_otp(code: str) -> str:
    salt = settings.SECRET_KEY.encode("utf-8")
    return hmac.new(salt, code.encode("utf-8"), hashlib.sha256).hexdigest()


def _load_private_key() -> str:
    env_pem = os.environ.get("JWT_PRIVATE_KEY_PEM", "").strip()
    if env_pem:
        return env_pem.replace("\\n", "\n")
    path = os.environ.get("JWT_PRIVATE_KEY_FILE", "")
    if path and os.path.exists(path):
        with open(path, "r", encoding="utf-8") as fh:
            return fh.read()
    val = getattr(settings, "JWT_PRIVATE_KEY", "")
    if val:
        return val
    raise RuntimeError("Clé privée JWT RS256 absente.")


def _load_public_key() -> str:
    from okok_common.auth import load_jwt_public_key

    return load_jwt_public_key()


def _log_audit(user: CompteUtilisateur | None, action: str, ip: str, details: dict[str, Any] | None = None) -> None:
    JournalActivite.objects.create(
        utilisateur=user,
        type_action=action,
        adresse_ip=ip or "",
        details_json=details or {},
    )


def _revoke_in_redis(jti: str, ttl_sec: int = 900) -> None:
    rc = getattr(settings, "OKOK_REDIS_CACHE", None)
    if rc is not None:
        try:
            rc.setex(f"jwt:revoked:{jti}", ttl_sec, "1")
        except Exception:
            pass


class AuthService:
    """Implements all 11 Auth sequences and rules cleanly."""

    @staticmethod
    @transaction.atomic
    def register_client(*, nom: str, prenom: str, telephone: str, email: str | None, mot_de_passe: str, langue: str, ip: str) -> CompteUtilisateur:
        ensure_default_roles()
        if CompteUtilisateur.objects.filter(telephone=telephone).exists():
            raise ConflictProblem("Ce numéro de téléphone est déjà enregistré.")
        if email and CompteUtilisateur.objects.filter(email=email).exists():
            raise ConflictProblem("Cette adresse e-mail est déjà enregistrée.")

        recent = VerificationOtp.objects.filter(
            telephone_cible=telephone,
            motif="INSCRIPTION",
            est_consomme=False,
            date_creation__gt=timezone.now() - timedelta(seconds=60),
        ).exists()
        if recent:
            raise TooManyRequestsProblem("Veuillez patienter 60 secondes avant de redemander un code OTP.", retry_after=60)

        role_client = RoleActeur.objects.get(code_role="CLIENT")
        user = CompteUtilisateur.objects.create(
            role=role_client,
            nom=nom,
            prenom=prenom,
            telephone=telephone,
            email=email or None,
            mot_de_passe_hache=make_password(mot_de_passe),
            statut_compte=CompteUtilisateur.Statut.NON_ACTIVE,
            langue_preferee=langue,
        )
        code = f"{secrets.randbelow(1000000):06d}"
        VerificationOtp.objects.create(
            utilisateur=user,
            telephone_cible=telephone,
            code_hache=_hash_otp(code),
            motif="INSCRIPTION",
            date_expiration=timezone.now() + timedelta(minutes=10),
        )
        publish_domain_event(
            "events:notification",
            {
                "id_evenement_source": f"otp:{user.id_utilisateur}:{int(timezone.now().timestamp())}",
                "code_evenement": "OTP_INSCRIPTION",
                "id_utilisateur_ref": str(user.id_utilisateur),
                "canal": "SMS",
                "contact_destinataire": telephone,
                "langue": langue,
                "variables": {"code": code, "nom": nom},
            },
        )
        _log_audit(user, "REGISTER_INITIATED", ip)
        return user

    @staticmethod
    @transaction.atomic
    def verify_otp(*, telephone: str, code_otp: str, ip: str) -> CompteUtilisateur:
        otp = VerificationOtp.objects.filter(
            telephone_cible=telephone,
            est_consomme=False,
        ).order_by("-date_creation").first()
        if not otp or otp.date_expiration < timezone.now():
            raise UnprocessableProblem("Code OTP absent ou expiré.")
        if otp.nombre_tentatives >= 5:
            raise TooManyRequestsProblem("Nombre maximal d'essais OTP dépassé.", retry_after=300)

        if not hmac.compare_digest(otp.code_hache, _hash_otp(code_otp)):
            otp.nombre_tentatives += 1
            otp.save(update_fields=["nombre_tentatives"])
            raise UnprocessableProblem("Code OTP incorrect.")

        otp.est_consomme = True
        otp.save(update_fields=["est_consomme"])
        user = otp.utilisateur
        if otp.motif == "CHANGEMENT_NUMERO":
            user.telephone = otp.telephone_cible
        user.statut_compte = CompteUtilisateur.Statut.ACTIF
        user.save(update_fields=["telephone", "statut_compte"])

        publish_domain_event(
            "events:notification",
            {
                "id_evenement_source": f"activated:{user.id_utilisateur}",
                "code_evenement": "COMPTE_ACTIVE",
                "id_utilisateur_ref": str(user.id_utilisateur),
                "canal": "IN_APP",
                "contact_destinataire": user.telephone,
                "langue": user.langue_preferee,
                "variables": {"nom": user.nom},
            },
        )
        _log_audit(user, "OTP_VERIFIED", ip, {"motif": otp.motif})
        return user

    @staticmethod
    def _issue_tokens(user: CompteUtilisateur) -> dict[str, Any]:
        priv = _load_private_key()
        now = timezone.now()
        jti_access = str(uuid.uuid4())
        jti_refresh = str(uuid.uuid4())

        access_payload = {
            "iss": settings.JWT_ISSUER,
            "sub": str(user.id_utilisateur),
            "role": user.role.code_role,
            "lang": user.langue_preferee,
            "jti": jti_access,
            "token_type": "access",
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=settings.JWT_ACCESS_TTL_MIN)).timestamp()),
        }
        refresh_exp = now + timedelta(days=settings.JWT_REFRESH_TTL_DAYS)
        refresh_payload = {
            "iss": settings.JWT_ISSUER,
            "sub": str(user.id_utilisateur),
            "role": user.role.code_role,
            "jti": jti_refresh,
            "token_type": "refresh",
            "iat": int(now.timestamp()),
            "exp": int(refresh_exp.timestamp()),
        }
        JetonRafraichissement.objects.create(
            utilisateur=user,
            identifiant_jti=jti_refresh,
            date_expiration=refresh_exp,
        )
        return {
            "accessToken": jwt.encode(access_payload, priv, algorithm="RS256"),
            "refreshToken": jwt.encode(refresh_payload, priv, algorithm="RS256"),
            "expiresIn": settings.JWT_ACCESS_TTL_MIN * 60,
            "role": user.role.code_role,
            "doitChangerMdp": user.doit_changer_mdp,
        }

    @staticmethod
    def login(*, telephone: str, mot_de_passe: str, ip: str) -> dict[str, Any]:
        user = CompteUtilisateur.objects.select_related("role").filter(telephone=telephone).first()
        if not user:
            _log_audit(None, "LOGIN_FAILED_UNKNOWN", ip, {"tel": telephone[-4:]})
            raise UnauthorizedProblem("Identifiants invalides.")

        if user.bloque_jusqua and user.bloque_jusqua > timezone.now():
            rem = int((user.bloque_jusqua - timezone.now()).total_seconds())
            raise TooManyRequestsProblem("Compte temporairement bloqué suite à plusieurs échecs.", retry_after=max(rem, 1))

        if not check_password(mot_de_passe, user.mot_de_passe_hache):
            user.tentatives_echec_connexion += 1
            fields = ["tentatives_echec_connexion"]
            if user.tentatives_echec_connexion >= 5:
                user.bloque_jusqua = timezone.now() + timedelta(minutes=15)
                fields.append("bloque_jusqua")
            user.save(update_fields=fields)
            _log_audit(user, "LOGIN_FAILED", ip)
            if user.bloque_jusqua and user.bloque_jusqua > timezone.now():
                raise TooManyRequestsProblem("Trop d'échecs de connexion. Réessayez dans 15 minutes.", retry_after=900)
            raise UnauthorizedProblem("Identifiants invalides.")

        if user.expiration_provisoire and user.expiration_provisoire < timezone.now() and user.doit_changer_mdp:
            raise UnauthorizedProblem("Identifiants provisoires expirés (72 h). Contactez un administrateur.")

        if user.statut_compte != CompteUtilisateur.Statut.ACTIF:
            raise ForbiddenProblem(f"Compte {user.statut_compte}. Accès refusé.")

        user.tentatives_echec_connexion = 0
        user.bloque_jusqua = None
        user.save(update_fields=["tentatives_echec_connexion", "bloque_jusqua"])
        tokens = AuthService._issue_tokens(user)
        _log_audit(user, "LOGIN_SUCCESS", ip)
        return tokens

    @staticmethod
    def refresh_session(*, refresh_token: str) -> dict[str, Any]:
        try:
            claims = jwt.decode(
                refresh_token,
                _load_public_key(),
                algorithms=["RS256"],
                issuer=settings.JWT_ISSUER,
                options={"require": ["exp", "sub", "jti"]},
            )
        except jwt.InvalidTokenError as exc:
            raise UnauthorizedProblem("Jeton de rafraîchissement invalide ou expiré.") from exc

        if claims.get("token_type") != "refresh":
            raise UnauthorizedProblem("Type de jeton invalide.")

        jti = claims["jti"]
        session = JetonRafraichissement.objects.select_related("utilisateur__role").filter(identifiant_jti=jti).first()
        if not session or session.est_revoque or session.date_expiration < timezone.now():
            raise UnauthorizedProblem("Session révoquée ou expirée.")

        if session.derniere_activite < timezone.now() - timedelta(minutes=settings.INACTIVITY_TIMEOUT_MIN):
            session.est_revoque = True
            session.save(update_fields=["est_revoque"])
            raise UnauthorizedProblem("Session expirée après 30 minutes d'inactivité (UC-03).")

        session.derniere_activite = timezone.now()
        session.save(update_fields=["derniere_activite"])

        priv = _load_private_key()
        now = timezone.now()
        user = session.utilisateur
        access_payload = {
            "iss": settings.JWT_ISSUER,
            "sub": str(user.id_utilisateur),
            "role": user.role.code_role,
            "lang": user.langue_preferee,
            "jti": str(uuid.uuid4()),
            "token_type": "access",
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=settings.JWT_ACCESS_TTL_MIN)).timestamp()),
        }
        return {
            "accessToken": jwt.encode(access_payload, priv, algorithm="RS256"),
            "expiresIn": settings.JWT_ACCESS_TTL_MIN * 60,
        }

    @staticmethod
    def logout(*, access_jti: str, refresh_token: str | None, user_id: str, ip: str) -> None:
        _revoke_in_redis(access_jti, ttl_sec=settings.JWT_ACCESS_TTL_MIN * 60)
        if refresh_token:
            try:
                claims = jwt.decode(
                    refresh_token,
                    _load_public_key(),
                    algorithms=["RS256"],
                    issuer=settings.JWT_ISSUER,
                    options={"verify_exp": False},
                )
                JetonRafraichissement.objects.filter(identifiant_jti=claims.get("jti", "")).update(est_revoque=True)
            except jwt.InvalidTokenError:
                pass
        user = CompteUtilisateur.objects.filter(id_utilisateur=user_id).first()
        _log_audit(user, "LOGOUT", ip)

    @staticmethod
    @transaction.atomic
    def update_profile(*, user: CompteUtilisateur, validated_data: dict[str, Any], ip: str) -> tuple[CompteUtilisateur, bool]:
        new_phone = validated_data.pop("telephone", None)
        for field in ("nom", "prenom", "langue_preferee"):
            if field in validated_data:
                setattr(user, field, validated_data[field])
        user.save()

        otp_required = False
        if new_phone and new_phone != user.telephone:
            if CompteUtilisateur.objects.filter(telephone=new_phone).exists():
                raise ConflictProblem("Ce numéro de téléphone est déjà attribué à un autre compte.")
            code = f"{secrets.randbelow(1000000):06d}"
            VerificationOtp.objects.create(
                utilisateur=user,
                telephone_cible=new_phone,
                code_hache=_hash_otp(code),
                motif="CHANGEMENT_NUMERO",
                date_expiration=timezone.now() + timedelta(minutes=10),
            )
            publish_domain_event(
                "events:notification",
                {
                    "id_evenement_source": f"otp-chg:{user.id_utilisateur}:{int(timezone.now().timestamp())}",
                    "code_evenement": "OTP_CHANGEMENT_NUMERO",
                    "id_utilisateur_ref": str(user.id_utilisateur),
                    "canal": "SMS",
                    "contact_destinataire": new_phone,
                    "langue": user.langue_preferee,
                    "variables": {"code": code},
                },
            )
            otp_required = True

        _log_audit(user, "PROFILE_UPDATED", ip, {"otp_required": otp_required})
        return user, otp_required

    @staticmethod
    @transaction.atomic
    def delete_own_account(*, user: CompteUtilisateur, mot_de_passe: str, motif: str, access_jti: str, has_active_orders: bool, ip: str) -> None:
        if user.bloque_jusqua and user.bloque_jusqua > timezone.now():
            raise TooManyRequestsProblem("Action bloquée 15 minutes suite à 3 mots de passe erronés.", retry_after=900)

        if not check_password(mot_de_passe, user.mot_de_passe_hache):
            user.tentatives_echec_connexion += 1
            fields = ["tentatives_echec_connexion"]
            if user.tentatives_echec_connexion >= 3:
                user.bloque_jusqua = timezone.now() + timedelta(minutes=15)
                fields.append("bloque_jusqua")
            user.save(update_fields=fields)
            if user.bloque_jusqua and user.bloque_jusqua > timezone.now():
                raise TooManyRequestsProblem("3 mots de passe incorrects : blocage de 15 minutes.", retry_after=900)
            raise UnauthorizedProblem("Mot de passe de confirmation incorrect.")

        if has_active_orders:
            raise ConflictProblem("Impossible de supprimer le compte tant qu'une commande est en cours.")

        user.statut_compte = CompteUtilisateur.Statut.SUPPRIME
        user.nom = "Compte supprimé"
        user.prenom = ""
        user.email = None
        user.telephone = f"DEL-{str(user.id_utilisateur)[:15]}"
        user.save()
        JetonRafraichissement.objects.filter(utilisateur=user).update(est_revoque=True)
        _revoke_in_redis(access_jti, ttl_sec=900)
        _log_audit(user, "ACCOUNT_DELETED", ip, {"motif": motif})

    @staticmethod
    @transaction.atomic
    def create_staff(*, role_code: str, nom: str, prenom: str, telephone: str, email: str | None, ip: str) -> tuple[CompteUtilisateur, str]:
        ensure_default_roles()
        role_code_upper = role_code.upper()
        if role_code_upper not in {"LIVREUR", "FOURNISSEUR"}:
            raise UnprocessableProblem("Rôle staff invalide (LIVREUR ou FOURNISSEUR attendu).")
        if CompteUtilisateur.objects.filter(telephone=telephone).exists():
            raise ConflictProblem("Numéro de téléphone déjà utilisé.")
        if email and CompteUtilisateur.objects.filter(email=email).exists():
            raise ConflictProblem("Adresse e-mail déjà utilisée.")

        role = RoleActeur.objects.get(code_role=role_code_upper)
        temp_password = secrets.token_urlsafe(10)
        user = CompteUtilisateur.objects.create(
            role=role,
            nom=nom,
            prenom=prenom,
            telephone=telephone,
            email=email or None,
            mot_de_passe_hache=make_password(temp_password),
            statut_compte=CompteUtilisateur.Statut.ACTIF,
            doit_changer_mdp=True,
            expiration_provisoire=timezone.now() + timedelta(hours=72),
        )
        publish_domain_event(
            "events:notification",
            {
                "id_evenement_source": f"staff:{user.id_utilisateur}",
                "code_evenement": "IDENTIFIANTS_STAFF",
                "id_utilisateur_ref": str(user.id_utilisateur),
                "canal": "SMS",
                "contact_destinataire": telephone,
                "langue": "fr",
                "variables": {"nom": nom, "role": role_code_upper},
            },
        )
        _log_audit(user, "STAFF_CREATED", ip, {"role": role_code_upper})
        return user, temp_password

    @staticmethod
    @transaction.atomic
    def change_account_status(*, id_utilisateur: str, action: str, ip: str) -> CompteUtilisateur:
        user = CompteUtilisateur.objects.select_related("role").filter(id_utilisateur=id_utilisateur).first()
        if not user:
            raise NotFoundProblem("Compte utilisateur introuvable.")
        act = action.upper()
        if act == "SUSPENDRE":
            user.statut_compte = CompteUtilisateur.Statut.SUSPENDU
            JetonRafraichissement.objects.filter(utilisateur=user).update(est_revoque=True)
        elif act == "REACTIVER":
            user.statut_compte = CompteUtilisateur.Statut.ACTIF
        else:
            raise UnprocessableProblem("Action invalide (SUSPENDRE ou REACTIVER).")
        user.save(update_fields=["statut_compte"])
        publish_domain_event(
            "events:notification",
            {
                "id_evenement_source": f"statut:{user.id_utilisateur}:{int(timezone.now().timestamp())}",
                "code_evenement": "STATUT_COMPTE",
                "id_utilisateur_ref": str(user.id_utilisateur),
                "canal": "SMS",
                "contact_destinataire": user.telephone,
                "langue": user.langue_preferee,
                "variables": {"statut": user.statut_compte},
            },
        )
        _log_audit(user, f"STATUS_{act}", ip)
        return user
