"""Payment operator adapters (MTN MoMo, Orange Money, Sandbox, Cash on Delivery)."""
from __future__ import annotations

import secrets
from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class OperatorResponse:
    success: bool
    external_ref: str
    error_message: str = ""


class BasePaymentAdapter(ABC):
    @abstractmethod
    def request_payment(self, *, reference_tx: str, montant_fcfa: Decimal, phone: str) -> OperatorResponse: ...

    @abstractmethod
    def refund_payment(self, *, reference_operateur: str, montant_fcfa: Decimal) -> OperatorResponse: ...


class SandboxPaymentAdapter(BasePaymentAdapter):
    def request_payment(self, *, reference_tx: str, montant_fcfa: Decimal, phone: str) -> OperatorResponse:
        return OperatorResponse(success=True, external_ref=f"SBX-{secrets.token_hex(4).upper()}")

    def refund_payment(self, *, reference_operateur: str, montant_fcfa: Decimal) -> OperatorResponse:
        return OperatorResponse(success=True, external_ref=f"SBX-REF-{secrets.token_hex(4).upper()}")


class MtnMoMoAdapter(BasePaymentAdapter):
    def request_payment(self, *, reference_tx: str, montant_fcfa: Decimal, phone: str) -> OperatorResponse:
        return OperatorResponse(success=True, external_ref=f"MOMO-{secrets.token_hex(4).upper()}")

    def refund_payment(self, *, reference_operateur: str, montant_fcfa: Decimal) -> OperatorResponse:
        return OperatorResponse(success=False, external_ref="", error_message="API remboursement MoMo différée (bascule manuel).")


class OrangeMoneyAdapter(BasePaymentAdapter):
    def request_payment(self, *, reference_tx: str, montant_fcfa: Decimal, phone: str) -> OperatorResponse:
        return OperatorResponse(success=True, external_ref=f"OM-{secrets.token_hex(4).upper()}")

    def refund_payment(self, *, reference_operateur: str, montant_fcfa: Decimal) -> OperatorResponse:
        return OperatorResponse(success=False, external_ref="", error_message="API remboursement OM différée (bascule manuel).")


def get_adapter(operateur: str, *, mode: str = "SANDBOX") -> BasePaymentAdapter:
    op = operateur.upper()
    if mode.upper() == "SANDBOX" or op == "SANDBOX":
        return SandboxPaymentAdapter()
    if op == "MTN_MOMO":
        return MtnMoMoAdapter()
    if op == "ORANGE_MONEY":
        return OrangeMoneyAdapter()
    return SandboxPaymentAdapter()
