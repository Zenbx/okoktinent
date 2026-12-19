"""REST & /internal/* views for all 15 Livraison endpoints."""
from __future__ import annotations

import json
from datetime import time
from decimal import Decimal

from django.conf import settings
from okok_common.events import call_internal_service
from okok_common.exceptions import ForbiddenProblem, NotFoundProblem, UnprocessableProblem
from okok_common.pagination import paginate_queryset_response
from okok_common.permissions import IsInternalService, require_roles
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import CreneauHoraire, IncidentLivraison, Livraison, PositionGps, ZoneLivraison
from .serializers import CreneauSerializer, IncidentSerializer, LivraisonSerializer, ZoneSerializer
from .services import LivraisonService


class CreneauxView(APIView):
    def get_permissions(self):
        return [require_roles("ADMIN")()] if self.request.method == "POST" else [AllowAny()]

    def get(self, request):
        return paginate_queryset_response(CreneauHoraire.objects.filter(statut_creneau="ACTIF"), request, CreneauSerializer)

    def post(self, request):
        hd = time.fromisoformat(str(request.data["heureDebut"]))
        hf = time.fromisoformat(str(request.data["heureFin"]))
        cap = int(request.data.get("capaciteMax", 20))
        if cap <= 0:
            raise UnprocessableProblem("capaciteMax doit être > 0.")
        jour = request.data.get("jourSemaine")
        dspec = request.data.get("dateSpecifique")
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
        hd = time.fromisoformat(str(request.data.get("heureDebut", cr.heure_debut)))
        hf = time.fromisoformat(str(request.data.get("heureFin", cr.heure_fin)))
        LivraisonService.ensure_no_slot_overlap(
            jour_semaine=cr.jour_semaine, date_specifique=cr.date_specifique, heure_debut=hd, heure_fin=hf, exclude_id=cr.id_creneau
        )
        cr.heure_debut, cr.heure_fin = hd, hf
        if "capaciteMax" in request.data:
            cr.capacite_max = int(request.data["capaciteMax"])
        if "statutCreneau" in request.data:
            cr.statut_creneau = request.data["statutCreneau"]
        cr.save()
        return Response(CreneauSerializer(cr).data, status=status.HTTP_200_OK)


class ZonesView(APIView):
    def get_permissions(self):
        return [require_roles("ADMIN")()] if self.request.method == "POST" else [AllowAny()]

    def get(self, request):
        return paginate_queryset_response(ZoneLivraison.objects.filter(active=True), request, ZoneSerializer)

    def post(self, request):
        tarif = int(request.data.get("tarifFcfa", 0))
        if tarif <= 0:
            raise UnprocessableProblem("Le tarif zone doit être > 0.")
        zone = ZoneLivraison.objects.create(
            nom_zone=request.data["nomZone"],
            tarif_fcfa=tarif,
            duree_max_min=int(request.data.get("dureeMaxMin", 45)),
            max_arrets_autorises=int(request.data.get("maxArrets", 2)),
        )
        return Response(ZoneSerializer(zone).data, status=status.HTTP_201_CREATED)


class LivraisonsDisponiblesView(APIView):
    permission_classes = [require_roles("LIVREUR")]

    def get(self, request):
        return paginate_queryset_response(
            Livraison.objects.filter(statut_livraison="DISPONIBLE", livreur__isnull=True), request, LivraisonSerializer
        )


class LivraisonAccepterView(APIView):
    permission_classes = [require_roles("LIVREUR")]

    def post(self, request, id_livraison: str):
        liv = LivraisonService.accept_delivery(id_livraison=id_livraison, id_utilisateur_livreur=request.user.id)
        return Response(LivraisonSerializer(liv).data, status=status.HTTP_200_OK)


class LivraisonPositionView(APIView):
    permission_classes = [require_roles("LIVREUR")]

    def post(self, request, id_livraison: str):
        liv = Livraison.objects.select_related("livreur").filter(id_livraison=id_livraison).first()
        if not liv:
            raise NotFoundProblem("Livraison introuvable.")
        LivraisonService.record_gps(
            liv=liv,
            id_utilisateur_livreur=request.user.id,
            lat=Decimal(str(request.data["latitude"])),
            lon=Decimal(str(request.data["longitude"])),
        )
        return Response({"ok": True}, status=status.HTTP_200_OK)


class LivraisonSuiviView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, id_livraison: str):
        liv = Livraison.objects.filter(id_livraison=id_livraison).first()
        if not liv:
            raise NotFoundProblem("Référence de suivi introuvable.")

        # Anti-énumération : authentifié propriétaire OR visiteur avec référence + téléphone exacts
        uid = str(request.user.id) if getattr(request.user, "is_authenticated", False) else None
        is_owner = uid and (str(liv.id_client_ref) == uid or getattr(request.user, "role", "") == "ADMIN")
        ref = request.query_params.get("reference", "")
        tel = request.query_params.get("telephone", "")
        if not is_owner and not (ref and tel and ref == liv.reference_commande and tel == liv.tel_destinataire):
            raise ForbiddenProblem("Accès au suivi refusé.")

        pos_data = None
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

        payload = LivraisonSerializer(liv).data
        payload["position"] = pos_data
        payload["carteDisponible"] = pos_data is not None
        return Response(payload, status=status.HTTP_200_OK)


class LivraisonTerminerView(APIView):
    permission_classes = [require_roles("LIVREUR")]

    def post(self, request, id_livraison: str):
        liv = Livraison.objects.select_related("livreur").filter(id_livraison=id_livraison).first()
        if not liv:
            raise NotFoundProblem("Livraison introuvable.")
        updated = LivraisonService.finish_delivery(
            liv=liv,
            id_utilisateur_livreur=request.user.id,
            code_pin=str(request.data.get("codeRemise", "")),
            scelle_intact=bool(request.data.get("integriteScelle", True)),
            temp_c=Decimal(str(request.data.get("tempArriveeC", "65.0"))),
            correlation_id=getattr(request, "correlation_id", ""),
        )
        return Response(LivraisonSerializer(updated).data, status=status.HTTP_200_OK)


class LivraisonIncidentsView(APIView):
    permission_classes = [require_roles("LIVREUR", "ADMIN", "SUPERVISEUR")]

    def post(self, request, id_livraison: str):
        liv = Livraison.objects.filter(id_livraison=id_livraison).first()
        if not liv:
            raise NotFoundProblem("Livraison introuvable.")
        desc = str(request.data.get("description", "")).strip()
        if not desc:
            raise UnprocessableProblem("Description d'incident requise.")
        isole = bool(request.data.get("repasIsole", False))
        inc = IncidentLivraison.objects.create(
            livraison=liv,
            type_incident=request.data.get("typeIncident", "RETARD"),
            description=desc,
            repas_isole=isole,
        )
        if isole:
            call_internal_service(
                f"{settings.PAIEMENT_INTERNAL_URL}/paiements/refund",
                method="POST",
                payload={"idCommande": str(liv.id_commande_ref), "motif": desc},
                correlation_id=getattr(request, "correlation_id", ""),
            )
        return Response(IncidentSerializer(inc).data, status=status.HTTP_201_CREATED)


class LivraisonAnnulerView(APIView):
    permission_classes = [require_roles("ADMIN", "LIVREUR")]

    def post(self, request, id_livraison: str):
        liv = Livraison.objects.filter(id_livraison=id_livraison).first()
        if not liv:
            raise NotFoundProblem("Livraison introuvable.")
        motif = str(request.data.get("motifAnnulation", "")).strip()
        if not motif:
            raise UnprocessableProblem("Motif d'annulation requis.")
        if liv.statut_livraison == "LIVREE":
            raise UnprocessableProblem("Course déjà livrée.")
        liv.statut_livraison = "ANNULEE"
        liv.save(update_fields=["statut_livraison"])
        return Response(LivraisonSerializer(liv).data, status=status.HTTP_200_OK)


class InternalCreneauDispoView(APIView):
    authentication_classes = []
    permission_classes = [IsInternalService]

    def get(self, request, id_creneau: str):
        cr = CreneauHoraire.objects.filter(id_creneau=id_creneau, statut_creneau="ACTIF").first()
        if not cr:
            raise NotFoundProblem("Créneau introuvable.")
        restant = max(0, cr.capacite_max - cr.reservations_actuelles)
        return Response({"disponible": restant > 0, "placesRestantes": restant}, status=status.HTTP_200_OK)


class InternalCreneauReserveView(APIView):
    authentication_classes = []
    permission_classes = [IsInternalService]

    def post(self, request, id_creneau: str):
        res, created = LivraisonService.reserve_creneau(
            id_creneau=id_creneau,
            id_commande=str(request.data["idCommande"]),
            ttl_min=int(request.data.get("ttlMin", 15)),
        )
        return Response(
            {"idReservation": str(res.id_reservation), "expireA": res.expire_a.isoformat()},
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class InternalCreneauReleaseView(APIView):
    authentication_classes = []
    permission_classes = [IsInternalService]

    def delete(self, request, id_commande: str):
        LivraisonService.release_reservation(id_commande=id_commande)
        return Response({"ok": True}, status=status.HTTP_200_OK)
