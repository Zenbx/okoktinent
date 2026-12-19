"""REST & /internal/* views for all 7 Paiement endpoints."""
from __future__ import annotations

from decimal import Decimal

from django.db import transaction
from okok_common.exceptions import ConflictProblem, ForbiddenProblem, NotFoundProblem, UnprocessableProblem
from okok_common.permissions import IsInternalService, require_roles
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import EcritureComptable, Paiement
from .serializers import PaiementSerializer, RemboursementSerializer
from .services import PaiementService, _next_ledger_ref


class PaiementsView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        idemp = request.headers.get("Idempotency-Key") or request.data.get("idempotencyKey")
        if not idemp:
            raise UnprocessableProblem("En-tête Idempotency-Key requis.")
        uid = str(request.user.id) if getattr(request.user, "is_authenticated", False) else None
        paiement, is_cash = PaiementService.initiate_payment(
            idemp_key=str(idemp),
            id_commande=str(request.data["idCommande"]),
            id_client_ref=uid,
            montant_fcfa=Decimal(str(request.data["montantFcfa"])),
            operateur=str(request.data.get("operateur", "SANDBOX")),
            tel_payeur=str(request.data.get("telPayeur", "")),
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

    @transaction.atomic
    def post(self, request, id_paiement: str):
        p = Paiement.objects.filter(id_paiement=id_paiement).first()
        if not p:
            raise NotFoundProblem("Paiement introuvable.")
        if p.mode_paiement != "ESPECES_LIVRAISON" or p.statut_paiement != "EN_ATTENTE":
            raise ConflictProblem("Paiement non éligible à l'encaissement espèces.")
        p.statut_paiement = "PAYE"
        p.save(update_fields=["statut_paiement"])
        EcritureComptable.objects.create(
            paiement=p, reference_comptable=_next_ledger_ref(), type_ecriture="ENCAISSEMENT", montant_fcfa=p.montant_fcfa
        )
        return Response(PaiementSerializer(p).data, status=status.HTTP_200_OK)


class PaiementRembourserAdminView(APIView):
    permission_classes = [require_roles("ADMIN")]

    def post(self, request, id_paiement: str):
        p = Paiement.objects.filter(id_paiement=id_paiement).first()
        if not p:
            raise NotFoundProblem("Paiement introuvable.")
        remb, immediate = PaiementService.refund(
            paiement=p,
            motif=str(request.data.get("motif", "Remboursement admin")),
            montant_fcfa=Decimal(str(request.data["montantFcfa"])) if "montantFcfa" in request.data else None,
        )
        return Response(
            RemboursementSerializer(remb).data,
            status=status.HTTP_200_OK if immediate else status.HTTP_202_ACCEPTED,
        )


class InternalPaiementRefundView(APIView):
    authentication_classes = []
    permission_classes = [IsInternalService]

    def post(self, request):
        p = Paiement.objects.filter(id_commande_ref=request.data.get("idCommande"), statut_paiement="PAYE").first()
        if not p:
            raise ConflictProblem("Aucun paiement payé remboursable pour cette commande.")
        remb, immediate = PaiementService.refund(paiement=p, motif=str(request.data.get("motif", "Annulation / incident")))
        return Response(
            RemboursementSerializer(remb).data,
            status=status.HTTP_200_OK if immediate else status.HTTP_202_ACCEPTED,
        )
