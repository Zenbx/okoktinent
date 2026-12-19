"""REST & /internal/* views for all 7 Paiement endpoints."""
from __future__ import annotations

from okok_common.exceptions import (
    ConflictProblem,
    ForbiddenProblem,
    NotFoundProblem,
    UnprocessableProblem,
    require_decimal,
    require_uuid,
)
from okok_common.permissions import IsInternalService, require_roles
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Paiement
from .serializers import PaiementSerializer, RemboursementSerializer
from .services import PaiementService


class PaiementsView(APIView):
    permission_classes = [AllowAny]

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
    permission_classes = [IsAuthenticated]

    def get(self, request, id_paiement: str):
        p = Paiement.objects.filter(id_paiement=id_paiement).first()
        if not p:
            raise NotFoundProblem("Paiement introuvable.")
        if request.user.role.upper() != "ADMIN" and str(p.id_client_ref) != str(request.user.id):
            raise ForbiddenProblem("Accès refusé.")
        return Response(PaiementSerializer(p).data, status=status.HTTP_200_OK)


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
