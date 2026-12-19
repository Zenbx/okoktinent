"""Business logic for Boutique (Catalogue, Promos, Panier, Commande C-01 TTL, Avis R-04, Outbox R-02)."""
from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from datetime import timedelta
from decimal import Decimal
from typing import Any

from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from okok_common.events import call_internal_service, publish_domain_event
from okok_common.exceptions import (
    ConflictProblem,
    ForbiddenProblem,
    NotFoundProblem,
    UnprocessableProblem,
)

from .models import (
    Accompagnement,
    Avis,
    Commande,
    EvenementOutbox,
    Fournisseur,
    HistoriqueStatutCommande,
    LigneCommande,
    LigneCommandeSupplement,
    LignePanier,
    Menu,
    MenuAccompagnement,
    MenuSupplement,
    OffreMenu,
    OffreProduit,
    OffrePromotionnelle,
    Panier,
    Produit,
    Supplement,
)


def _hash_pin(pin: str) -> str:
    return hmac.new(settings.SECRET_KEY.encode("utf-8"), pin.encode("utf-8"), hashlib.sha256).hexdigest()


def active_promo_discount(produit: Produit, now=None) -> tuple[Decimal, OffrePromotionnelle | None]:
    now = now or timezone.now()
    offre = (
        OffrePromotionnelle.objects.filter(statut="ACTIVE", date_debut__lte=now, date_fin__gte=now)
        .filter(models.Q(cibles_produits__produit=produit) | models.Q(cibles_menus__menu=produit.menu))
        .order_by("-date_debut")
        .first()
    ) if hasattr(OffrePromotionnelle, "objects") else None
    if not offre:
        return Decimal("0"), None
    if offre.type_reduction == "POURCENTAGE":
        remise = (produit.prix_fcfa * offre.valeur / Decimal("100")).quantize(Decimal("1"))
    else:
        remise = min(produit.prix_fcfa, offre.valeur.quantize(Decimal("1")))
    return remise, offre


# Need models import for Q above
from django.db import models  # noqa: E402


def resolve_or_create_panier(user_id: str | None, jeton_visiteur: str | None) -> Panier:
    exp = timezone.now() + timedelta(days=3)
    if user_id:
        panier, _ = Panier.objects.get_or_create(id_client_ref=user_id, defaults={"date_expiration": exp})
        return panier
    if jeton_visiteur:
        try:
            u = uuid.UUID(str(jeton_visiteur))
            panier, _ = Panier.objects.get_or_create(jeton_visiteur=u, defaults={"date_expiration": exp})
            return panier
        except ValueError:
            pass
    return Panier.objects.create(date_expiration=exp)


class BoutiqueService:
    @staticmethod
    @transaction.atomic
    def create_order(
        *,
        user_id: str | None,
        jeton_visiteur: str | None,
        idemp_key: str,
        mode_remise: str,
        id_creneau_ref: str,
        id_zone_ref: str | None,
        nom_visiteur: str,
        tel_visiteur: str,
        frais_livraison_fcfa: int,
        canal_vente: str = "EN_LIGNE",
        correlation_id: str = "",
    ) -> Commande:
        existing = Commande.objects.filter(cle_idempotence=idemp_key).first()
        if existing:
            return existing

        panier = resolve_or_create_panier(user_id, jeton_visiteur)
        lignes = list(panier.lignes.select_related("produit__menu", "accompagnement").all())
        if not lignes:
            raise UnprocessableProblem("Le panier est vide.")

        if mode_remise == "LIVRAISON" and not id_zone_ref:
            raise UnprocessableProblem("La zone de livraison est obligatoire en mode LIVRAISON.")

        now = timezone.now()
        montant_produits = Decimal("0")
        montant_remise = Decimal("0")
        best_offre: OffrePromotionnelle | None = None

        # Reserve local stocks atomically
        reserved_items: list[tuple[Produit, int]] = []
        for lp in lignes:
            updated = Produit.objects.filter(
                id_produit=lp.produit.id_produit,
                statut_publication="PUBLIE",
                stock_disponible__gte=lp.quantite,
            ).update(
                stock_disponible=F("stock_disponible") - lp.quantite,
                stock_reserve=F("stock_reserve") + lp.quantite,
            )
            if not updated:
                raise ConflictProblem(f"Stock insuffisant pour {lp.produit.nom}.")
            reserved_items.append((lp.produit, lp.quantite))

        # C-01 : Reserve slot synchronously in Livraison (/internal/creneaux/{id}/reserve)
        temp_order_id = uuid.uuid4()
        code_http, resp_liv = call_internal_service(
            f"{settings.LIVRAISON_INTERNAL_URL}/creneaux/{id_creneau_ref}/reserve",
            method="POST",
            payload={"idCommande": str(temp_order_id), "ttlMin": 15},
            correlation_id=correlation_id,
        )
        if code_http not in (200, 201):
            # Compensate local stock reservations (C-01)
            for prod, qty in reserved_items:
                Produit.objects.filter(id_produit=prod.id_produit).update(
                    stock_disponible=F("stock_disponible") + qty,
                    stock_reserve=F("stock_reserve") - qty,
                )
            raise ConflictProblem(resp_liv.get("detail", "Créneau complet ou indisponible."))

        # Server-authoritative totals
        line_payloads: list[dict[str, Any]] = []
        for lp in lignes:
            prod = lp.produit
            remise_u, offre = active_promo_discount(prod, now=now)
            if offre and not best_offre:
                best_offre = offre
            pu = prod.prix_fcfa
            line_sub = (pu - remise_u) * lp.quantite

            supp_models: list[tuple[Supplement, int, Decimal]] = []
            for s_entry in lp.supplements_json or []:
                s_id = s_entry.get("id_supplement")
                s_qte = int(s_entry.get("quantite", 1))
                supp = Supplement.objects.filter(id_supplement=s_id).first()
                if supp and s_qte > 0:
                    s_sub = supp.prix_fcfa * s_qte
                    line_sub += s_sub
                    supp_models.append((supp, s_qte, s_sub))

            montant_produits += pu * lp.quantite
            montant_remise += remise_u * lp.quantite
            line_payloads.append({
                "lp": lp,
                "pu": pu,
                "remise_u": remise_u,
                "line_sub": line_sub,
                "supp_models": supp_models,
            })

        frais = Decimal(str(frais_livraison_fcfa if mode_remise == "LIVRAISON" else 0))
        montant_total = sum(x["line_sub"] for x in line_payloads) + frais

        cmd = Commande.objects.create(
            id_commande=temp_order_id,
            id_client_ref=user_id,
            id_creneau_ref=id_creneau_ref,
            id_zone_ref=id_zone_ref,
            offre_promo=best_offre,
            cle_idempotence=idemp_key,
            reference=f"OKK-{secrets.token_hex(4).upper()}",
            nom_visiteur=nom_visiteur,
            tel_visiteur=tel_visiteur,
            mode_remise=mode_remise,
            canal_vente=canal_vente,
            montant_produits=montant_produits,
            frais_livraison=frais,
            montant_remise=montant_remise,
            montant_total=montant_total,
            statut_commande="EN_ATTENTE_PAIEMENT",
            expire_reservation_a=now + timedelta(minutes=15),
        )

        for entry in line_payloads:
            lp = entry["lp"]
            lc = LigneCommande.objects.create(
                commande=cmd,
                produit=lp.produit,
                accompagnement=lp.accompagnement,
                nom_produit_snapshot=lp.produit.nom,
                prix_unitaire_snapshot=entry["pu"],
                montant_remise_ligne=entry["remise_u"] * lp.quantite,
                nom_accomp_snapshot=lp.accompagnement.nom if lp.accompagnement else "",
                quantite=lp.quantite,
                sous_total=entry["line_sub"],
            )
            for supp, s_qte, s_sub in entry["supp_models"]:
                LigneCommandeSupplement.objects.create(
                    ligne_commande=lc,
                    supplement=supp,
                    nom_supp_snapshot=supp.nom,
                    quantite=s_qte,
                    prix_unitaire_snapshot=supp.prix_fcfa,
                    sous_total=s_sub,
                )

        HistoriqueStatutCommande.objects.create(
            commande=cmd, ancien_statut="", nouveau_statut="EN_ATTENTE_PAIEMENT", auteur_ref=user_id
        )
        EvenementOutbox.objects.create(
            type_evenement="COMMANDE_CREEE",
            charge_json={"id_commande": str(cmd.id_commande), "reference": cmd.reference, "montant_total": str(montant_total)},
        )
        panier.lignes.all().delete()
        publish_domain_event(
            "events:notification",
            {
                "id_evenement_source": f"cmd-created:{cmd.id_commande}",
                "code_evenement": "COMMANDE_CREEE",
                "id_utilisateur_ref": str(user_id or ""),
                "canal": "SMS",
                "contact_destinataire": tel_visiteur or "client",
                "langue": "fr",
                "variables": {"reference": cmd.reference},
            },
        )
        return cmd

    @staticmethod
    @transaction.atomic
    def cancel_order(*, cmd: Commande, motif: str, actor_id: str | None, correlation_id: str = "") -> Commande:
        if not motif.strip():
            raise UnprocessableProblem("Le motif d'annulation est obligatoire (UC-18 4a).")
        if cmd.statut_commande in ("EN_LIVRAISON", "LIVREE", "ANNULEE"):
            raise ConflictProblem(f"Commande non annulable au statut {cmd.statut_commande}.")

        was_paid = cmd.statut_commande in ("CONFIRMEE", "EN_PREPARATION", "PRETE")
        ancien = cmd.statut_commande
        cmd.statut_commande = "ANNULEE"
        cmd.save(update_fields=["statut_commande"])

        for lc in cmd.lignes.select_related("produit").all():
            if was_paid:
                Produit.objects.filter(id_produit=lc.produit_id).update(stock_disponible=F("stock_disponible") + lc.quantite)
            else:
                Produit.objects.filter(id_produit=lc.produit_id).update(
                    stock_disponible=F("stock_disponible") + lc.quantite,
                    stock_reserve=F("stock_reserve") - lc.quantite,
                )

        call_internal_service(
            f"{settings.LIVRAISON_INTERNAL_URL}/creneaux/reservations/{cmd.id_commande}",
            method="DELETE",
            correlation_id=correlation_id,
        )
        if was_paid:
            call_internal_service(
                f"{settings.PAIEMENT_INTERNAL_URL}/paiements/refund",
                method="POST",
                payload={"idCommande": str(cmd.id_commande), "motif": motif},
                correlation_id=correlation_id,
            )

        HistoriqueStatutCommande.objects.create(
            commande=cmd, ancien_statut=ancien, nouveau_statut="ANNULEE", auteur_ref=actor_id
        )
        EvenementOutbox.objects.create(
            type_evenement="COMMANDE_ANNULEE",
            charge_json={"id_commande": str(cmd.id_commande), "motif": motif},
        )
        return cmd

    @staticmethod
    @transaction.atomic
    def confirm_payment(*, cmd: Commande) -> str:
        if cmd.statut_commande in ("CONFIRMEE", "EN_PREPARATION", "PRETE", "EN_LIVRAISON", "LIVREE"):
            return "ALREADY_CONFIRMED"
        pin = f"{secrets.randbelow(10000):04d}"
        ancien = cmd.statut_commande
        cmd.statut_commande = "CONFIRMEE"
        cmd.code_remise_hache = _hash_pin(pin)
        cmd.save(update_fields=["statut_commande", "code_remise_hache"])

        for lc in cmd.lignes.all():
            Produit.objects.filter(id_produit=lc.produit_id, stock_reserve__gte=lc.quantite).update(
                stock_reserve=F("stock_reserve") - lc.quantite
            )

        HistoriqueStatutCommande.objects.create(commande=cmd, ancien_statut=ancien, nouveau_statut="CONFIRMEE")
        publish_domain_event(
            "events:notification",
            {
                "id_evenement_source": f"cmd-paid:{cmd.id_commande}",
                "code_evenement": "COMMANDE_CONFIRMEE",
                "id_utilisateur_ref": str(cmd.id_client_ref or ""),
                "canal": "SMS",
                "contact_destinataire": cmd.tel_visiteur or "client",
                "langue": "fr",
                "variables": {"reference": cmd.reference, "pin": pin},
            },
        )
        return pin

    @staticmethod
    def verify_pin(*, cmd: Commande, code_pin: str) -> bool:
        if not cmd.code_remise_hache:
            return False
        return hmac.compare_digest(cmd.code_remise_hache, _hash_pin(code_pin))
