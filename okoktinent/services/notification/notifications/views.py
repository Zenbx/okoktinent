"""REST views for the 4 Notification endpoints."""
from __future__ import annotations

from okok_common.exceptions import ForbiddenProblem, NotFoundProblem
from okok_common.pagination import paginate_queryset_response
from okok_common.permissions import require_roles
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import ModeleNotification, Notification
from .serializers import ModeleSerializer, ModeleUpdateSerializer, NotificationSerializer


class NotificationListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        qs = Notification.objects.select_related("modele").filter(id_utilisateur_ref=request.user.id)
        if request.query_params.get("nonLues", "").lower() == "true":
            qs = qs.filter(est_lue=False)
        return paginate_queryset_response(qs, request, NotificationSerializer)


class NotificationReadView(APIView):
    permission_classes = [IsAuthenticated]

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

    def get(self, request, code: str):
        qs = ModeleNotification.objects.filter(code_evenement=code)
        return Response(ModeleSerializer(qs, many=True).data, status=status.HTTP_200_OK)

    def put(self, request, code: str):
        ser = ModeleUpdateSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        tpl, _ = ModeleNotification.objects.update_or_create(
            code_evenement=code,
            langue=d["langue"],
            canal=d["canal"],
            defaults={
                "sujet": d.get("sujet", ""),
                "corps_template": d["corpsTemplate"],
                "actif": d["actif"],
            },
        )
        return Response(ModeleSerializer(tpl).data, status=status.HTTP_200_OK)
