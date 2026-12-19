"""Business services for Livraison (ENF-03 exclusive race, R-01 reservation_creneau, PIN + 60C hot chain)."""
from __future__ import annotations

import json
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
    TooManyRequestsProblem,
    UnprocessableProblem,
)

from .models import (
    CreneauHoraire,
    EvenementOutbox,
    IncidentLivraison,
    Livraison,
    Livreur,
    PositionGps,
    ReservationCreneau,
)


class LivraisonService:
    @staticmethod
    def ensure_no_slot_overlap(*, jour_semaine: int | None, date_specifique: Any, heure_debut, heure_fin, exclude_id=None) -> None:
        if heure_fin <= heure_debut:
            raise UnprocessableProblem("L'heure de fin doit être strictement supérieure à l'heure de début.")
        qs = CreneauHoraire.objects.filter(statut_creneau="ACTIF", heure_debut__lt=heure_fin, heure_fin__gt=heure_debut)
        if date_specifique:
            qs = qs.filter(date_specifique=date_specifique)
        elif jour_semaine is not None:
            qs = qs.filter(jour_semaine=jour_semaine)
        if exclude_id:
            qs = qs.exclude(id_creneau=exclude_id)
        if qs.exists():
            raise ConflictProblem("Chevauchement détecté avec un créneau actif existant (EF-11).")

    @staticmethod
    @transaction.atomic
    def reserve_creneau(*, id_creneau: str, id_commande: str, ttl_min: int = 15) -> tuple[ReservationCreneau, bool]:
        existing = ReservationCreneau.objects.filter(id_commande_ref=id_commande).first()
        if existing:
            return existing, False

        creneau = CreneauHoraire.objects.filter(id_creneau=id_creneau, statut_creneau="ACTIF").first()
        if not creneau:
            raise ConflictProblem("Créneau inexistant ou désactivé.")

        updated = CreneauHoraire.objects.filter(
            id_creneau=id_creneau,
            statut_creneau="ACTIF",
            reservations_actuelles__lt=F("capacite_max"),
        ).update(reservations_actuelles=F("reservations_actuelles") + 1)
        if not updated:
            raise ConflictProblem("Capacité maximale du créneau atteinte.")

        res = ReservationCreneau.objects.create(
            creneau=creneau,
            id_commande_ref=id_commande,
            statut_reservation="RESERVEE",
            expire_a=timezone.now() + timedelta(minutes=ttl_min),
        )
        return res, True

    @staticmethod
    @transaction.atomic
    def release_reservation(*, id_commande: str) -> None:
        res = ReservationCreneau.objects.select_related("creneau").filter(
            id_commande_ref=id_commande,
            statut_reservation="RESERVEE",
        ).first()
        if not res:
            return
        res.statut_reservation = "LIBEREE"
        res.save(update_fields=["statut_reservation"])
        CreneauHoraire.objects.filter(id_creneau=res.creneau_id, reservations_actuelles__gt=0).update(
            reservations_actuelles=F("reservations_actuelles") - 1
        )

    @staticmethod
    @transaction.atomic
    def accept_delivery(*, id_livraison: str, id_utilisateur_livreur: str) -> Livraison:
        livreur = Livreur.objects.filter(id_utilisateur_ref=id_utilisateur_livreur).first()
        if not livreur or livreur.statut != "ACTIF" or not livreur.disponibilite:
            raise ForbiddenProblem("Livreur suspendu ou indisponible.")

        has_active = Livraison.objects.filter(
            livreur=livreur,
            statut_livraison__in=["ASSIGNEE", "EN_COURS"],
        ).exists()
        if has_active:
            raise ConflictProblem("Une seule course active autorisée par livreur (ENF-03).")

        updated = Livraison.objects.filter(
            id_livraison=id_livraison,
            statut_livraison="DISPONIBLE",
            livreur__isnull=True,
        ).update(
            livreur=livreur,
            statut_livraison="ASSIGNEE",
            version=F("version") + 1,
        )
        if not updated:
            raise ConflictProblem("Cette course a déjà été acceptée ou annulée.")

        liv = Livraison.objects.get(id_livraison=id_livraison)
        EvenementOutbox.objects.create(
            type_evenement="COURSE_ASSIGNEE",
            charge_json={"id_livraison": str(liv.id_livraison), "id_livreur": str(livreur.id_livreur)},
        )
        publish_domain_event(
            "events:notification",
            {
                "id_evenement_source": f"liv-assign:{liv.id_livraison}",
                "code_evenement": "COURSE_ASSIGNEE",
                "id_utilisateur_ref": str(liv.id_client_ref or ""),
                "canal": "SMS",
                "contact_destinataire": liv.tel_destinataire or "client",
                "langue": "fr",
                "variables": {"reference": liv.reference_commande},
            },
        )
        return liv

    @staticmethod
    def record_gps(*, liv: Livraison, id_utilisateur_livreur: str, lat: Decimal, lon: Decimal) -> PositionGps:
        if not liv.livreur or str(liv.livreur.id_utilisateur_ref) != str(id_utilisateur_livreur):
            raise ForbiddenProblem("Course non assignée à ce livreur.")
        if liv.statut_livraison not in ("ASSIGNEE", "EN_COURS"):
            raise ConflictProblem("Course inactive.")
        if liv.statut_livraison == "ASSIGNEE":
            liv.statut_livraison = "EN_COURS"
            liv.heure_prise_en_charge = timezone.localtime().time()
            liv.save(update_fields=["statut_livraison", "heure_prise_en_charge"])

        pos = PositionGps.objects.create(livraison=liv, latitude=lat, longitude=lon)
        rc = getattr(settings, "OKOK_REDIS_CACHE", None)
        if rc is not None:
            try:
                rc.setex(f"gps:livraison:{liv.id_livraison}", 30, json.dumps({"lat": str(lat), "lon": str(lon)}))
            except Exception:
                pass
        return pos

    @staticmethod
    @transaction.atomic
    def finish_delivery(*, liv: Livraison, id_utilisateur_livreur: str, code_pin: str, scelle_intact: bool, temp_c: Decimal, correlation_id: str = "") -> Livraison:
        if not liv.livreur or str(liv.livreur.id_utilisateur_ref) != str(id_utilisateur_livreur):
            raise ForbiddenProblem("Course non assignée à ce livreur.")
        if liv.tentatives_pin >= 5:
            raise TooManyRequestsProblem("Nombre maximal d'essais PIN (5) atteint.", retry_after=900)

        code_http, _ = call_internal_service(
            f"{settings.BOUTIQUE_INTERNAL_URL}/commandes/{liv.id_commande_ref}/verify-pin",
            method="POST",
            payload={"codePin": code_pin},
            correlation_id=correlation_id,
        )
        if code_http != 200:
            liv.tentatives_pin += 1
            liv.save(update_fields=["tentatives_pin"])
            raise UnprocessableProblem(f"Code PIN de remise invalide ({5 - liv.tentatives_pin} essai(s) restant(s)).")

        if not scelle_intact or temp_c < Decimal("60.0"):
            IncidentLivraison.objects.create(
                livraison=liv,
                type_incident="NON_CONFORMITE_CHAINE_CHAUD",
                description=f"Scellé={scelle_intact}, Temp={temp_c}C (<60C).",
                repas_isole=True,
            )
            liv.statut_livraison = "INCIDENT"
            liv.integrite_scelle = scelle_intact
            liv.temp_arrivee_c = temp_c
            liv.save(update_fields=["statut_livraison", "integrite_scelle", "temp_arrivee_c"])
            raise UnprocessableProblem("Non-conformité chaîne du chaud ou scellé rompu : repas isolé (UC-26/UC-27).")

        liv.statut_livraison = "LIVREE"
        liv.integrite_scelle = True
        liv.temp_arrivee_c = temp_c
        liv.code_remise_valide = True
        liv.heure_remise = timezone.localtime().time()
        liv.save()

        call_internal_service(
            f"{settings.BOUTIQUE_INTERNAL_URL}/commandes/{liv.id_commande_ref}/status",
            method="POST",
            payload={"statut": "LIVREE"},
            correlation_id=correlation_id,
        )
        EvenementOutbox.objects.create(
            type_evenement="LIVRAISON_TERMINEE",
            charge_json={"id_livraison": str(liv.id_livraison), "id_commande_ref": str(liv.id_commande_ref)},
        )
        return liv
