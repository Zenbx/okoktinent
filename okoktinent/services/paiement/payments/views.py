"""REST & /internal/* views for Paiement microservice (incl. B-12, B-13)."""
from __future__ import annotations

from django.conf import settings
from okok_common.events import call_internal_service
from okok_common.exceptions import (
    ConflictProblem,
    ForbiddenProblem,
    NotFoundProblem,
    require_decimal,
    require_uuid,
)
from okok_common.pagination import paginate_queryset_response
from okok_common.permissions import IsInternalService, require_roles
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Paiement
from .serializers import PaiementSerializer, RemboursementSerializer
from .services import PaiementService


class PaiementsView(APIView):
    def get_permissions(self):
        return [require_roles("ADMIN")()] if self.request.method == "GET" else [AllowAny()]

    def get(self, request):
        """B-13 : Liste paginée des paiements pour ADMIN."""
        qs = Paiement.objects.all()
        if st := request.query_params.get("statut"):
            qs = qs.filter(statut_paiement=st.strip().upper())
        if op := request.query_params.get("operateur"):
            qs = qs.filter(operateur=op.strip().upper())
        return paginate_queryset_response(qs, request, PaiementSerializer)

    def post(self, request):
        idemp = request.headers.get("Idempotency-Key") or request.data.get("idempotencyKey")
        idemp_uuid = require_uuid(idemp, "Idempotency-Key")
        id_cmd = require_uuid(request.data.get("idCommande"), "idCommande")
        montant = require_decimal(request.data.get("montantFcfa"), "montantFcfa", allow_zero=False)
        uid = str(request.user.id) if getattr(request.user, "is_authenticated", False) else None
        paiement, is_cash = PaiementService.initiate_payment(
            idemp_key=idemp_uuid,
            id_commande=id_cmd,
            id_client_ref=uid,
            montant_fcfa=montant,
            operateur=str(request.data.get("operateur", "SANDBOX")),
            tel_payeur=str(request.data.get("telPayeur", "")),
            correlation_id=getattr(request, "correlation_id", ""),
        )
        return Response(
            PaiementSerializer(paiement).data,
            status=status.HTTP_201_CREATED if is_cash else status.HTTP_202_ACCEPTED,
        )


class PaiementDetailView(APIView):
    """B-12 : Consultation client/admin par JWT OU visiteur avec ?telephone=+237..."""

    permission_classes = [AllowAny]

    def get(self, request, id_paiement: str):
        p = Paiement.objects.filter(id_paiement=id_paiement).first()
        if not p:
            raise NotFoundProblem("Paiement introuvable.")
        if getattr(request.user, "is_authenticated", False):
            if request.user.role.upper() != "ADMIN" and str(p.id_client_ref) != str(request.user.id):
                raise ForbiddenProblem("Accès refusé.")
            return Response(PaiementSerializer(p).data, status=status.HTTP_200_OK)

        tel = request.query_params.get("telephone", "").strip()
        if not tel:
            raise NotFoundProblem("Paiement introuvable.")
        if p.tel_payeur and tel == p.tel_payeur:
            return Response(PaiementSerializer(p).data, status=status.HTTP_200_OK)
        code_http, info = call_internal_service(
            f"{settings.BOUTIQUE_INTERNAL_URL}/commandes/{p.id_commande_ref}/payment-info",
            method="GET",
            correlation_id=getattr(request, "correlation_id", ""),
        )
        if code_http == 200 and info.get("telDestinataire") and tel == info.get("telDestinataire"):
            return Response(PaiementSerializer(p).data, status=status.HTTP_200_OK)
        raise NotFoundProblem("Paiement introuvable.")


class _WebhookBaseView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    operateur_code = "MTN_MOMO"

    def post(self, request):
        PaiementService.verify_webhook_security(
            operateur=self.operateur_code,
            raw_body=request.body,
            signature=request.headers.get("X-Signature-HMAC", ""),
            timestamp_hdr=request.headers.get("X-Webhook-Timestamp", ""),
        )
        p = PaiementService.process_webhook(
            operateur=self.operateur_code,
            payload=request.data,
            correlation_id=getattr(request, "correlation_id", ""),
        )
        return Response(PaiementSerializer(p).data, status=status.HTTP_200_OK)


class WebhookMoMoView(_WebhookBaseView):
    operateur_code = "MTN_MOMO"


class WebhookOmView(_WebhookBaseView):
    operateur_code = "ORANGE_MONEY"


class PaiementEncaisserEspecesView(APIView):
    permission_classes = [require_roles("LIVREUR", "ADMIN")]

    def post(self, request, id_paiement: str):
        p = PaiementService.encaisser_especes(
            id_paiement=str(id_paiement),
            correlation_id=getattr(request, "correlation_id", ""),
        )
        return Response(PaiementSerializer(p).data, status=status.HTTP_200_OK)


class PaiementRembourserAdminView(APIView):
    permission_classes = [require_roles("ADMIN")]

    def post(self, request, id_paiement: str):
        montant = (
            require_decimal(request.data["montantFcfa"], "montantFcfa", allow_zero=False)
            if "montantFcfa" in request.data and request.data["montantFcfa"] is not None
            else None
        )
        remb, immediate = PaiementService.refund(
            id_paiement=str(id_paiement),
            motif=str(request.data.get("motif", "Remboursement admin")),
            montant_fcfa=montant,
        )
        return Response(
            RemboursementSerializer(remb).data,
            status=status.HTTP_200_OK if immediate else status.HTTP_202_ACCEPTED,
        )


class InternalPaiementRefundView(APIView):
    authentication_classes = []
    permission_classes = [IsInternalService]

    def post(self, request):
        id_cmd = require_uuid(request.data.get("idCommande"), "idCommande")
        p = Paiement.objects.filter(id_commande_ref=id_cmd, statut_paiement="PAYE").first()
        if not p:
            raise ConflictProblem("Aucun paiement payé remboursable pour cette commande.")
        remb, immediate = PaiementService.refund(
            id_paiement=str(p.id_paiement),
            motif=str(request.data.get("motif", "Annulation / incident")),
        )
        return Response(
            RemboursementSerializer(remb).data,
            status=status.HTTP_200_OK if immediate else status.HTTP_202_ACCEPTED,
        )


class InternalPaiementByCommandeView(APIView):
    """B-13 : Retourne le dernier paiement enregistré pour une commande."""

    authentication_classes = []
    permission_classes = [IsInternalService]

    def get(self, _request, id_commande: str):
        p = Paiement.objects.filter(id_commande_ref=id_commande).first()
        if not p:
            raise NotFoundProblem("Paiement introuvable pour cette commande.")
        return Response(PaiementSerializer(p).data, status=status.HTTP_200_OK)
