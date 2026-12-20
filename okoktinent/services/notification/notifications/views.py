"""Vues REST du microservice Notification."""
from __future__ import annotations

from okok_common.exceptions import ForbiddenProblem, NotFoundProblem, UnprocessableProblem
from okok_common.openapi import safe_extend_schema
from okok_common.pagination import paginate_queryset_response
from okok_common.permissions import require_roles
from drf_spectacular.utils import OpenApiParameter
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import ModeleNotification, Notification
from .serializers import ModeleSerializer, ModeleUpdateSerializer, NotificationSerializer


# Tag Swagger commun aux routes de ce module.
TAG = ["Notifications"]


class NotificationListView(APIView):
    permission_classes = [IsAuthenticated]

    @safe_extend_schema(
        tags=TAG,
        summary="Lister mes notifications",
        description="Retourne la boîte de réception (notifications in-app) de l'utilisateur connecté, de la plus récente à la plus ancienne. "
        "Les SMS à usage sensible (codes OTP, PIN) ne sont jamais affichés ici.",
        parameters=[OpenApiParameter("nonLues", bool, description="Si true, ne retourne que les notifications non lues.")],
        responses={200: NotificationSerializer(many=True), 401: None},
    )
    def get(self, request):
        # Sécurité : ne pas exposer les SMS OTP/PIN dans la boîte IN_APP
        qs = Notification.objects.select_related("modele").filter(
            id_utilisateur_ref=request.user.id,
            canal="IN_APP",
        )
        if request.query_params.get("nonLues", "").lower() == "true":
            qs = qs.filter(est_lue=False)
        return paginate_queryset_response(qs, request, NotificationSerializer)


class NotificationReadView(APIView):
    permission_classes = [IsAuthenticated]

    @safe_extend_schema(
        tags=TAG,
        summary="Marquer une notification comme lue",
        description="Passe une notification de l'utilisateur connecté à l'état lu. Aucun corps de requête n'est nécessaire. "
        "Retourne 403 si la notification appartient à un autre utilisateur.",
        parameters=[OpenApiParameter("id_notification", str, OpenApiParameter.PATH, description="Identifiant (UUID) de la notification.")],
        request=None,
        responses={200: NotificationSerializer, 401: None, 403: None, 404: None},
    )
    def patch(self, request, id_notification: str):
        notif = Notification.objects.select_related("modele").filter(id_notification=id_notification).first()
        if not notif:
            raise NotFoundProblem("Notification introuvable.")
        if str(notif.id_utilisateur_ref) != str(request.user.id):
            raise ForbiddenProblem("Cette notification appartient à un autre utilisateur.")
        notif.est_lue = True
        notif.save(update_fields=["est_lue"])
        return Response(NotificationSerializer(notif).data, status=status.HTTP_200_OK)


class TemplateDetailView(APIView):
    permission_classes = [require_roles("ADMIN")]

    def _validate_code(self, code: str) -> str:
        clean = code.strip().upper()
        if not clean or len(clean) > 50:
            raise UnprocessableProblem("Code d'événement invalide (1 à 50 caractères).")
        return clean

    @safe_extend_schema(
        tags=["Modèles de notification"],
        summary="Consulter les modèles d'un événement",
        description="Retourne les modèles de message (par langue et par canal) associés à un code d'événement, par exemple COMMANDE_CONFIRMEE. Réservé aux administrateurs.",
        parameters=[OpenApiParameter("code", str, OpenApiParameter.PATH, description="Code de l'événement (1 à 50 caractères, converti en majuscules).")],
        responses={200: ModeleSerializer(many=True), 401: None, 403: None, 422: None},
    )
    def get(self, request, code: str):
        clean_code = self._validate_code(code)
        qs = ModeleNotification.objects.filter(code_evenement=clean_code)
        return Response(ModeleSerializer(qs, many=True).data, status=status.HTTP_200_OK)

    @safe_extend_schema(
        tags=["Modèles de notification"],
        summary="Créer ou modifier un modèle de notification",
        description="Crée ou remplace le modèle de message d'un événement pour une langue et un canal donnés. Le corps du modèle accepte des variables entre accolades, par exemple {prenom}. Réservé aux administrateurs.",
        parameters=[OpenApiParameter("code", str, OpenApiParameter.PATH, description="Code de l'événement (1 à 50 caractères, converti en majuscules).")],
        request=ModeleUpdateSerializer,
        responses={200: ModeleSerializer, 401: None, 403: None, 422: None},
    )
    def put(self, request, code: str):
        clean_code = self._validate_code(code)
        ser = ModeleUpdateSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        tpl, _ = ModeleNotification.objects.update_or_create(
            code_evenement=clean_code,
            langue=d["langue"],
            canal=d["canal"],
            defaults={
                "sujet": d.get("sujet", ""),
                "corps_template": d["corpsTemplate"],
                "actif": d["actif"],
            },
        )
        return Response(ModeleSerializer(tpl).data, status=status.HTTP_200_OK)
