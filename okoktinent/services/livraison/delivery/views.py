"""REST & /internal/* views for Livraison microservice."""
from __future__ import annotations

import json
from datetime import date, time
from decimal import Decimal

from django.conf import settings
from django.db import IntegrityError, models, transaction
from okok_common.events import call_internal_service, publish_domain_event
from okok_common.exceptions import (
    ConflictProblem,
    ForbiddenProblem,
    NotFoundProblem,
    UnprocessableProblem,
    parse_bool_strict,
    require_decimal,
    require_int,
    require_uuid,
)
from okok_common.pagination import paginate_queryset_response
from okok_common.permissions import IsInternalService, require_roles
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import CreneauHoraire, IncidentLivraison, Livraison, Livreur, PositionGps, ZoneLivraison
from .serializers import (
    CreneauSerializer,
    IncidentSerializer,
    LivraisonPublicSuiviSerializer,
    LivraisonSerializer,
    ZoneSerializer,
)
from .services import LivraisonService

VALID_INCIDENT_TYPES = {"RETARD", "CLIENT_ABSENT", "COLIS_ENDOMMAGE", "NON_CONFORMITE_CHAINE_CHAUD", "AUTRE"}


def _parse_time_strict(raw: object, field: str) -> time:
    try:
        return time.fromisoformat(str(raw).strip())
    except (ValueError, TypeError) as exc:
        raise UnprocessableProblem(f"Format d'heure invalide pour '{field}' (HH:MM attendu).") from exc


class CreneauxView(APIView):
    def get_permissions(self):
        return [require_roles("ADMIN")()] if self.request.method == "POST" else [AllowAny()]

    def get(self, request):
        qs = CreneauHoraire.objects.filter(statut_creneau="ACTIF")
        if raw_date := request.query_params.get("dateCible"):
            try:
                target = date.fromisoformat(raw_date.strip())
            except ValueError as exc:
                raise UnprocessableProblem("dateCible invalide (YYYY-MM-DD attendu).") from exc
            qs = qs.filter(
                models.Q(date_specifique=target) | models.Q(date_specifique__isnull=True, jour_semaine=target.weekday())
            )
        return paginate_queryset_response(qs, request, CreneauSerializer)

    def post(self, request):
        if "heureDebut" not in request.data or "heureFin" not in request.data:
            raise UnprocessableProblem("heureDebut et heureFin sont requis.")
        hd = _parse_time_strict(request.data["heureDebut"], "heureDebut")
        hf = _parse_time_strict(request.data["heureFin"], "heureFin")
        cap = require_int(request.data.get("capaciteMax", 20), "capaciteMax", min_val=1)
        jour = request.data.get("jourSemaine")
        if jour is not None:
            jour = require_int(jour, "jourSemaine", min_val=0, max_val=6)
        dspec = request.data.get("dateSpecifique")
        if dspec is not None:
            try:
                dspec = date.fromisoformat(str(dspec))
            except ValueError as exc:
                raise UnprocessableProblem("dateSpecifique invalide (YYYY-MM-DD).") from exc
        if jour is None and dspec is None:
            raise UnprocessableProblem("Indiquer jourSemaine ou dateSpecifique.")

        LivraisonService.ensure_no_slot_overlap(jour_semaine=jour, date_specifique=dspec, heure_debut=hd, heure_fin=hf)
        cr = CreneauHoraire.objects.create(
            jour_semaine=jour, date_specifique=dspec, heure_debut=hd, heure_fin=hf, capacite_max=cap
        )
        return Response(CreneauSerializer(cr).data, status=status.HTTP_201_CREATED)


class CreneauDetailView(APIView):
    permission_classes = [require_roles("ADMIN")]

    def patch(self, request, id_creneau: str):
        cr = CreneauHoraire.objects.filter(id_creneau=id_creneau).first()
        if not cr:
            raise NotFoundProblem("Créneau introuvable.")
        hd = _parse_time_strict(request.data["heureDebut"], "heureDebut") if "heureDebut" in request.data else cr.heure_debut
        hf = _parse_time_strict(request.data["heureFin"], "heureFin") if "heureFin" in request.data else cr.heure_fin
        LivraisonService.ensure_no_slot_overlap(
            jour_semaine=cr.jour_semaine, date_specifique=cr.date_specifique, heure_debut=hd, heure_fin=hf, exclude_id=cr.id_creneau
        )
        cr.heure_debut, cr.heure_fin = hd, hf
        if "capaciteMax" in request.data:
            new_cap = require_int(request.data["capaciteMax"], "capaciteMax", min_val=1)
            if new_cap < cr.reservations_actuelles:
                raise ConflictProblem(
                    f"Impossible de réduire la capacité sous les réservations actives ({cr.reservations_actuelles})."
                )
            cr.capacite_max = new_cap
        if "statutCreneau" in request.data:
            new_st = str(request.data["statutCreneau"]).upper()
            if new_st not in ("ACTIF", "INACTIF"):
                raise UnprocessableProblem("statutCreneau invalide (ACTIF ou INACTIF).")
            if new_st == "INACTIF" and cr.reservations_actuelles > 0:
                raise ConflictProblem("Impossible de désactiver un créneau ayant des réservations en cours (UC-22 3b).")
            cr.statut_creneau = new_st
        cr.save()
        return Response(CreneauSerializer(cr).data, status=status.HTTP_200_OK)


class ZonesView(APIView):
    def get_permissions(self):
        return [require_roles("ADMIN")()] if self.request.method == "POST" else [AllowAny()]

    def get(self, request):
        return paginate_queryset_response(ZoneLivraison.objects.filter(active=True), request, ZoneSerializer)

    def post(self, request):
        nom = str(request.data.get("nomZone", "")).strip()
        if not nom:
            raise UnprocessableProblem("nomZone est requis.")
        tarif = require_int(request.data.get("tarifFcfa"), "tarifFcfa", min_val=1)
        duree = require_int(request.data.get("dureeMaxMin", 45), "dureeMaxMin", min_val=1)
        arrets = require_int(request.data.get("maxArrets", 2), "maxArrets", min_val=1)
        try:
            zone = ZoneLivraison.objects.create(
                nom_zone=nom,
                tarif_fcfa=tarif,
                duree_max_min=duree,
                max_arrets_autorises=arrets,
            )
        except IntegrityError as exc:
            raise ConflictProblem("Une zone portant ce nom existe déjà.") from exc
        return Response(ZoneSerializer(zone).data, status=status.HTTP_201_CREATED)


class LivraisonsDisponiblesView(APIView):
    permission_classes = [require_roles("LIVREUR")]

    def get(self, request):
        livreur = Livreur.objects.filter(id_utilisateur_ref=request.user.id).first()
        if not livreur or livreur.statut != "ACTIF" or not livreur.disponibilite:
            raise ForbiddenProblem("Livreur suspendu ou indisponible (UC-17 5g).")
        qs = Livraison.objects.filter(statut_livraison="DISPONIBLE", livreur__isnull=True).order_by("date_livraison", "id_livraison")
        return paginate_queryset_response(qs, request, LivraisonSerializer)


class LivraisonAccepterView(APIView):
    permission_classes = [require_roles("LIVREUR")]

    def post(self, request, id_livraison: str):
        liv = LivraisonService.accept_delivery(id_livraison=str(id_livraison), id_utilisateur_livreur=request.user.id)
        return Response(LivraisonSerializer(liv).data, status=status.HTTP_200_OK)


class LivraisonPositionView(APIView):
    permission_classes = [require_roles("LIVREUR")]

    def post(self, request, id_livraison: str):
        liv = Livraison.objects.select_related("livreur").filter(id_livraison=id_livraison).first()
        if not liv:
            raise NotFoundProblem("Livraison introuvable.")
        if "latitude" not in request.data or "longitude" not in request.data:
            raise UnprocessableProblem("latitude et longitude sont requis.")
        try:
            lat = Decimal(str(request.data["latitude"]))
            lon = Decimal(str(request.data["longitude"]))
        except Exception as exc:
            raise UnprocessableProblem("latitude/longitude invalides.") from exc
        if not lat.is_finite() or not lon.is_finite():
            raise UnprocessableProblem("latitude/longitude doivent être finis.")
        LivraisonService.record_gps(
            liv=liv,
            id_utilisateur_livreur=request.user.id,
            lat=lat,
            lon=lon,
            correlation_id=getattr(request, "correlation_id", ""),
        )
        return Response({"ok": True}, status=status.HTTP_200_OK)


class LivraisonSuiviView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, id_livraison: str):
        liv = Livraison.objects.filter(id_livraison=id_livraison).first()
        if not liv:
            raise NotFoundProblem("Référence de suivi introuvable.")

        uid = str(request.user.id) if getattr(request.user, "is_authenticated", False) else None
        role = getattr(request.user, "role", "").upper() if getattr(request.user, "is_authenticated", False) else ""
        is_owner = uid and (str(liv.id_client_ref) == uid or role in ("ADMIN", "SUPERVISEUR"))
        ref = request.query_params.get("reference", "")
        tel = request.query_params.get("telephone", "")
        if not is_owner and not (ref and tel and ref == liv.reference_commande and tel == liv.tel_destinataire):
            raise ForbiddenProblem("Accès au suivi refusé.")

        # UC-16 : masquer la carte GPS avant prise en charge, après livraison ou annulation
        pos_data = None
        if liv.statut_livraison in ("ASSIGNEE", "EN_COURS"):
            rc = getattr(settings, "OKOK_REDIS_CACHE", None)
            if rc is not None:
                try:
                    raw = rc.get(f"gps:livraison:{liv.id_livraison}")
                    if raw:
                        pos_data = json.loads(raw)
                except Exception:
                    pass
            if pos_data is None:
                last = PositionGps.objects.filter(livraison=liv).first()
                if last:
                    pos_data = {"lat": str(last.latitude), "lon": str(last.longitude)}

        payload = LivraisonPublicSuiviSerializer(liv).data
        payload["position"] = pos_data
        payload["carteDisponible"] = pos_data is not None
        return Response(payload, status=status.HTTP_200_OK)


class LivraisonTerminerView(APIView):
    permission_classes = [require_roles("LIVREUR")]

    def post(self, request, id_livraison: str):
        liv = Livraison.objects.select_related("livreur").filter(id_livraison=id_livraison).first()
        if not liv:
            raise NotFoundProblem("Livraison introuvable.")
        if "tempArriveeC" not in request.data:
            raise UnprocessableProblem("La température à l'arrivée (tempArriveeC) est obligatoire (contrôle >= 60 C).")
        temp_c = require_decimal(request.data["tempArriveeC"], "tempArriveeC", allow_zero=True)
        scelle_intact = (
            parse_bool_strict(request.data["integriteScelle"], "integriteScelle")
            if "integriteScelle" in request.data
            else True
        )
        updated = LivraisonService.finish_delivery(
            liv=liv,
            id_utilisateur_livreur=request.user.id,
            code_pin=str(request.data.get("codeRemise", "")),
            scelle_intact=scelle_intact,
            temp_c=temp_c,
            correlation_id=getattr(request, "correlation_id", ""),
        )
        return Response(LivraisonSerializer(updated).data, status=status.HTTP_200_OK)


class LivraisonIncidentsView(APIView):
    permission_classes = [require_roles("LIVREUR", "ADMIN", "SUPERVISEUR")]

    @transaction.atomic
    def post(self, request, id_livraison: str):
        liv = Livraison.objects.select_for_update().select_related("livreur").filter(id_livraison=id_livraison).first()
        if not liv:
            raise NotFoundProblem("Livraison introuvable.")
        if request.user.role.upper() == "LIVREUR":
            if not liv.livreur or str(liv.livreur.id_utilisateur_ref) != str(request.user.id):
                raise ForbiddenProblem("Un livreur ne peut signaler un incident que sur sa propre course.")
        desc = str(request.data.get("description", "")).strip()
        if not desc:
            raise UnprocessableProblem("Description d'incident requise.")
        type_inc = str(request.data.get("typeIncident", "RETARD")).upper()
        if type_inc not in VALID_INCIDENT_TYPES:
            raise UnprocessableProblem("typeIncident invalide.")
        isole = parse_bool_strict(request.data["repasIsole"], "repasIsole") if "repasIsole" in request.data else False

        inc = IncidentLivraison.objects.create(
            livraison=liv,
            type_incident=type_inc,
            description=desc,
            repas_isole=isole,
        )
        liv.statut_livraison = "INCIDENT"
        liv.save(update_fields=["statut_livraison"])
        if isole:
            call_internal_service(
                f"{settings.PAIEMENT_INTERNAL_URL}/paiements/refund",
                method="POST",
                payload={"idCommande": str(liv.id_commande_ref), "motif": desc},
                correlation_id=getattr(request, "correlation_id", ""),
            )
            call_internal_service(
                f"{settings.BOUTIQUE_INTERNAL_URL}/commandes/{liv.id_commande_ref}/status",
                method="POST",
                payload={"statut": "ECHEC_LIVRAISON"},
                correlation_id=getattr(request, "correlation_id", ""),
            )
        publish_domain_event(
            "events:notification",
            {
                "id_evenement_source": f"inc:{inc.id_incident}",
                "code_evenement": "INCIDENT_LIVRAISON",
                "id_utilisateur_ref": str(liv.id_client_ref or ""),
                "canal": "IN_APP",
                "contact_destinataire": "admin",
                "langue": "fr",
                "variables": {"reference": liv.reference_commande, "motif": desc},
            },
        )
        return Response(IncidentSerializer(inc).data, status=status.HTTP_201_CREATED)


class LivraisonAnnulerView(APIView):
    permission_classes = [require_roles("ADMIN", "LIVREUR")]

    def post(self, request, id_livraison: str):
        updated = LivraisonService.cancel_delivery(
            id_livraison=str(id_livraison),
            actor_id=request.user.id,
            actor_role=request.user.role,
            motif=str(request.data.get("motifAnnulation", "")),
            correlation_id=getattr(request, "correlation_id", ""),
        )
        return Response(LivraisonSerializer(updated).data, status=status.HTTP_200_OK)


class InternalCreneauDispoView(APIView):
    authentication_classes = []
    permission_classes = [IsInternalService]

    def get(self, _request, id_creneau: str):
        cr = CreneauHoraire.objects.filter(id_creneau=id_creneau, statut_creneau="ACTIF").first()
        if not cr:
            raise NotFoundProblem("Créneau introuvable.")
        restant = max(0, cr.capacite_max - cr.reservations_actuelles)
        return Response({"disponible": restant > 0, "placesRestantes": restant}, status=status.HTTP_200_OK)


class InternalCreneauReserveView(APIView):
    authentication_classes = []
    permission_classes = [IsInternalService]

    def post(self, request, id_creneau: str):
        id_cmd = require_uuid(request.data.get("idCommande"), "idCommande")
        ttl_min = require_int(request.data.get("ttlMin", 15), "ttlMin", min_val=1, max_val=120)
        res, created = LivraisonService.reserve_creneau(
            id_creneau=str(id_creneau),
            id_commande=id_cmd,
            ttl_min=ttl_min,
        )
        return Response(
            {"idReservation": str(res.id_reservation), "expireA": res.expire_a.isoformat()},
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class InternalCreneauReleaseView(APIView):
    authentication_classes = []
    permission_classes = [IsInternalService]

    def delete(self, _request, id_commande: str):
        LivraisonService.release_reservation(id_commande=str(id_commande))
        return Response({"ok": True}, status=status.HTTP_200_OK)


class InternalZoneDetailView(APIView):
    authentication_classes = []
    permission_classes = [IsInternalService]

    def get(self, _request, id_zone: str):
        zone = ZoneLivraison.objects.filter(id_zone=id_zone, active=True).first()
        if not zone:
            raise NotFoundProblem("Zone de livraison introuvable ou inactive.")
        return Response(ZoneSerializer(zone).data, status=status.HTTP_200_OK)


class InternalLivraisonCreateView(APIView):
    authentication_classes = []
    permission_classes = [IsInternalService]

    def post(self, request):
        id_cmd = require_uuid(request.data.get("idCommande"), "idCommande")
        id_creneau = require_uuid(request.data.get("idCreneauRef"), "idCreneauRef")
        id_zone = require_uuid(request.data.get("idZoneRef"), "idZoneRef")
        existing = Livraison.objects.filter(id_commande_ref=id_cmd).first()
        if existing:
            return Response(LivraisonSerializer(existing).data, status=status.HTTP_200_OK)
        cr = CreneauHoraire.objects.filter(id_creneau=id_creneau).first()
        zone = ZoneLivraison.objects.filter(id_zone=id_zone).first()
        if not cr or not zone:
            raise NotFoundProblem("Créneau ou zone introuvable pour créer la livraison.")
        liv = Livraison.objects.create(
            id_commande_ref=id_cmd,
            reference_commande=str(request.data.get("referenceCommande", "")),
            id_client_ref=request.data.get("idClientRef") or None,
            creneau=cr,
            zone=zone,
            frais_livraison=Decimal(str(request.data.get("fraisLivraison", zone.tarif_fcfa))),
            nom_destinataire=str(request.data.get("nomDestinataire", "Client")),
            tel_destinataire=str(request.data.get("telDestinataire", "")),
            statut_livraison="DISPONIBLE",
        )
        return Response(LivraisonSerializer(liv).data, status=status.HTTP_201_CREATED)


class InternalLivreurProvisionView(APIView):
    authentication_classes = []
    permission_classes = [IsInternalService]

    def post(self, request):
        uid = require_uuid(request.data.get("idUtilisateur"), "idUtilisateur")
        zone = None
        if raw_z := request.data.get("idZone"):
            zone = ZoneLivraison.objects.filter(id_zone=require_uuid(raw_z, "idZone")).first()
        if not zone:
            zone = ZoneLivraison.objects.filter(active=True).first()
        if not zone:
            zone = ZoneLivraison.objects.create(nom_zone="Zone Défaut Yaoundé", tarif_fcfa=1000)

        livreur, created = Livreur.objects.update_or_create(
            id_utilisateur_ref=uid,
            defaults={
                "zone_principale": zone,
                "nom": str(request.data.get("nom", "")),
                "prenom": str(request.data.get("prenom", "")),
                "telephone": str(request.data.get("telephone", "")),
                "vehicule": str(request.data.get("vehicule", "Mototaxi")),
                "plaque_immatriculation": str(request.data.get("plaque", "")),
                "statut": "ACTIF",
                "disponibilite": True,
            },
        )
        return Response({"id_livreur": str(livreur.id_livreur)}, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)
