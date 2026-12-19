from rest_framework import serializers

from .models import Paiement, Remboursement


class PaiementSerializer(serializers.ModelSerializer):
    class Meta:
        model = Paiement
        fields = [
            "id_paiement",
            "id_commande_ref",
            "reference_transaction",
            "montant_fcfa",
            "devise",
            "mode_paiement",
            "operateur",
            "statut_paiement",
            "reference_operateur",
            "date_paiement",
        ]


class RemboursementSerializer(serializers.ModelSerializer):
    class Meta:
        model = Remboursement
        fields = ["id_remboursement", "paiement", "motif", "montant_rembourse_fcfa", "statut_remboursement", "date_demande", "date_traitement"]
