"""Business logic for Paiement (Idempotency, HMAC Anti-replay M-01, Outbox C-02, Refund UC-18 8a)."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
from datetime import timedelta
from decimal import Decimal
from typing import Any

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from okok_common.events import call_internal_service, publish_domain_event
from okok_common.exceptions import ConflictProblem, NotFoundProblem, UnauthorizedProblem, UnprocessableProblem

from .adapters import get_adapter
from .models import EcritureComptable, EvenementOutbox, Paiement, Remboursement


def _next_ledger_ref() -> str:
    return f"ECR-{secrets.token_hex(5).upper()}"


class PaiementService:
    @staticmethod
    @transaction.atomic
    def initiate_payment(*, idemp_key: str, id_commande: str, id_client_ref: str | None, montant_fcfa: Decimal, operateur: str, tel_payeur: str) -> tuple[Paiement, bool]:
        if Paiement.objects.filter(cle_idempotence=idemp_key).exists():
            raise ConflictProblem("Paiement déjà initié pour cette Idempotency-Key.")
        if montant_fcfa <= 0:
            raise UnprocessableProblem("Le montant doit être strictement positif.")

        op = operateur.upper()
        is_cash = op == "ESPECES"
        mode = "ESPECES_LIVRAISON" if is_cash else "MOBILE_MONEY"
        ref_tx = f"TX-{secrets.token_hex(5).upper()}"

        paiement = Paiement.objects.create(
            id_commande_ref=id_commande,
            id_client_ref=id_client_ref,
            reference_transaction=ref_tx,
            cle_idempotence=idemp_key,
            montant_fcfa=montant_fcfa,
            mode_paiement=mode,
            operateur=op,
            statut_paiement="EN_ATTENTE",
        )
        EcritureComptable.objects.create(
            paiement=paiement,
            reference_comptable=_next_ledger_ref(),
            type_ecriture="INITIATION",
            montant_fcfa=montant_fcfa,
        )
        if not is_cash:
            adapter = get_adapter(op, mode=settings.PAYMENT_MODE)
            res = adapter.request_payment(reference_tx=ref_tx, montant_fcfa=montant_fcfa, phone=tel_payeur)
            paiement.reference_operateur = res.external_ref
            paiement.save(update_fields=["reference_operateur"])
        return paiement, is_cash

    @staticmethod
    def verify_webhook_security(*, operateur: str, raw_body: bytes, signature: str, timestamp_hdr: str) -> None:
        secret_map = {
            "MTN_MOMO": os.environ.get("MOMO_WEBHOOK_SECRET", "dev_momo_hmac"),
            "ORANGE_MONEY": os.environ.get("OM_WEBHOOK_SECRET", "dev_om_hmac"),
        }
        secret = secret_map.get(operateur.upper(), os.environ.get("SANDBOX_WEBHOOK_SECRET", "dev_sandbox_hmac"))
        try:
            ts = int(timestamp_hdr)
        except (TypeError, ValueError) as exc:
            raise UnauthorizedProblem("Horodatage webhook invalide.") from exc

        now_ts = int(timezone.now().timestamp())
        if abs(now_ts - ts) > 300:  # M-01 : fenêtre 5 minutes
            raise UnauthorizedProblem("Webhook expiré hors fenêtre de tolérance (5 min).")

        expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
        if not signature or not hmac.compare_digest(expected, signature):
            raise UnauthorizedProblem("Signature HMAC webhook invalide.")

    @staticmethod
    @transaction.atomic
    def process_webhook(*, operateur: str, payload: dict[str, Any], correlation_id: str = "") -> Paiement:
        id_evt = str(payload.get("idEvenementOperateur", "")).strip()
        if not id_evt:
            raise UnprocessableProblem("idEvenementOperateur manquant.")
        if Paiement.objects.filter(id_evenement_operateur=id_evt).exists():
            raise ConflictProblem("Rejeu webhook détecté (événement déjà traité).")

        ref_tx = payload.get("referenceTransaction")
        paiement = Paiement.objects.filter(reference_transaction=ref_tx).first()
        if not paiement:
            raise NotFoundProblem("Transaction de paiement introuvable.")

        statut_op = str(payload.get("statut", "")).upper()
        paiement.id_evenement_operateur = id_evt
        if statut_op == "SUCCES":
            paiement.statut_paiement = "PAYE"
            paiement.save(update_fields=["id_evenement_operateur", "statut_paiement"])
            EcritureComptable.objects.create(
                paiement=paiement,
                reference_comptable=_next_ledger_ref(),
                type_ecriture="ENCAISSEMENT",
                montant_fcfa=paiement.montant_fcfa,
            )
            outbox = EvenementOutbox.objects.create(
                type_evenement="PAIEMENT_CONFIRME",
                charge_json={"id_commande_ref": str(paiement.id_commande_ref), "ref_tx": paiement.reference_transaction},
            )
            code_http, _ = call_internal_service(
                f"{settings.BOUTIQUE_INTERNAL_URL}/commandes/{paiement.id_commande_ref}/payment-confirmed",
                method="POST",
                payload={"refTx": paiement.reference_transaction},
                correlation_id=correlation_id,
            )
            if code_http == 200:
                outbox.statut_publication = "PUBLIE"
                outbox.publie_a = timezone.now()
            else:
                outbox.nb_tentatives = 1
                outbox.prochaine_tentative = timezone.now() + timedelta(seconds=60)
            outbox.save()
            publish_domain_event(
                "events:notification",
                {
                    "id_evenement_source": f"pay-ok:{paiement.id_paiement}",
                    "code_evenement": "PAIEMENT_RECU",
                    "id_utilisateur_ref": str(paiement.id_client_ref or ""),
                    "canal": "IN_APP",
                    "contact_destinataire": "client",
                    "langue": "fr",
                    "variables": {"ref_tx": paiement.reference_transaction, "montant": str(paiement.montant_fcfa)},
                },
            )
        else:
            paiement.statut_paiement = "ECHOUE"
            paiement.motif_echec = str(payload.get("motif", "Échec opérateur"))
            paiement.save(update_fields=["id_evenement_operateur", "statut_paiement", "motif_echec"])
        return paiement

    @staticmethod
    @transaction.atomic
    def refund(*, paiement: Paiement, motif: str, montant_fcfa: Decimal | None = None) -> tuple[Remboursement, bool]:
        if paiement.statut_paiement != "PAYE":
            raise ConflictProblem(f"Remboursement impossible au statut {paiement.statut_paiement}.")
        montant = montant_fcfa or paiement.montant_fcfa
        if montant <= 0 or montant > paiement.montant_fcfa:
            raise ConflictProblem("Montant de remboursement incohérent.")

        adapter = get_adapter(paiement.operateur, mode=settings.PAYMENT_MODE)
        res = adapter.refund_payment(reference_operateur=paiement.reference_operateur, montant_fcfa=montant)
        if res.success:
            remb = Remboursement.objects.create(
                paiement=paiement,
                motif=motif,
                montant_rembourse_fcfa=montant,
                statut_remboursement="EFFECTUE",
                date_traitement=timezone.now(),
            )
            paiement.statut_paiement = "REMBOURSE"
            paiement.save(update_fields=["statut_paiement"])
            EcritureComptable.objects.create(
                paiement=paiement,
                reference_comptable=_next_ledger_ref(),
                type_ecriture="REMBOURSEMENT",
                montant_fcfa=montant,
            )
            return remb, True

        # UC-18 8a : bascule en A_TRAITER_MANUELLEMENT
        remb = Remboursement.objects.create(
            paiement=paiement,
            motif=motif,
            montant_rembourse_fcfa=montant,
            statut_remboursement="A_TRAITER_MANUELLEMENT",
        )
        return remb, False
