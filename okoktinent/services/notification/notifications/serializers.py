import string
from rest_framework import serializers

from .models import ModeleNotification, Notification


class NotificationSerializer(serializers.ModelSerializer):
    code_evenement = serializers.CharField(source="modele.code_evenement", read_only=True)

    class Meta:
        model = Notification
        fields = [
            "id_notification",
            "code_evenement",
            "canal",
            "langue_utilisee",
            "contenu_rendu",
            "statut_envoi",
            "est_lue",
            "date_creation",
        ]


class ModeleSerializer(serializers.ModelSerializer):
    class Meta:
        model = ModeleNotification
        fields = ["id_modele", "code_evenement", "langue", "canal", "sujet", "corps_template", "actif"]
        read_only_fields = ["id_modele", "code_evenement"]


class ModeleUpdateSerializer(serializers.Serializer):
    langue = serializers.ChoiceField(choices=["fr", "en"], help_text="Langue du message.")
    canal = serializers.ChoiceField(choices=["SMS", "EMAIL", "IN_APP"], default="SMS", help_text="Canal de diffusion : SMS, e-mail ou notification dans l'application.")
    sujet = serializers.CharField(max_length=150, required=False, default="", allow_blank=True, help_text="Titre du message (canal in-app).")
    corpsTemplate = serializers.CharField(help_text="Texte du message avec variables entre accolades, par exemple 'Bonjour {prenom}'.")
    actif = serializers.BooleanField(default=True, help_text="Désactiver pour suspendre l'envoi de ce message.")

    def validate_corpsTemplate(self, value: str) -> str:
        if not value.strip():
            raise serializers.ValidationError("Le corps du template ne peut pas être vide.")
        try:
            list(string.Formatter().parse(value))
        except ValueError as exc:
            raise serializers.ValidationError("Syntaxe des variables {placeholder} invalide.") from exc
        return value
