"""Serializers for Auth microservice."""
from __future__ import annotations

import re
from rest_framework import serializers

from .models import CompteUtilisateur

PHONE_REGEX = re.compile(r"^\+?[0-9]{8,15}$")


class RegisterSerializer(serializers.Serializer):
    nom = serializers.CharField(max_length=100)
    prenom = serializers.CharField(max_length=100, required=False, default="", allow_blank=True)
    telephone = serializers.CharField(max_length=20)
    email = serializers.EmailField(required=False, allow_null=True, allow_blank=True)
    motDePasse = serializers.CharField(min_length=8, max_length=128)
    languePreferee = serializers.ChoiceField(choices=["fr", "en"], default="fr")

    def validate_telephone(self, value: str) -> str:
        if not PHONE_REGEX.match(value):
            raise serializers.ValidationError("Format de numéro de téléphone invalide.")
        return value


class VerifyOtpSerializer(serializers.Serializer):
    telephone = serializers.CharField(max_length=20)
    codeOtp = serializers.CharField(min_length=4, max_length=10)


class LoginSerializer(serializers.Serializer):
    telephone = serializers.CharField(max_length=20)
    motDePasse = serializers.CharField(max_length=128)


class RefreshSerializer(serializers.Serializer):
    refreshToken = serializers.CharField()


class LogoutSerializer(serializers.Serializer):
    refreshToken = serializers.CharField(required=False, allow_blank=True)


class ProfileOutSerializer(serializers.ModelSerializer):
    role = serializers.CharField(source="role.code_role", read_only=True)

    class Meta:
        model = CompteUtilisateur
        fields = [
            "id_utilisateur",
            "role",
            "nom",
            "prenom",
            "telephone",
            "email",
            "statut_compte",
            "langue_preferee",
            "doit_changer_mdp",
            "date_inscription",
        ]


class ProfilePatchSerializer(serializers.Serializer):
    nom = serializers.CharField(max_length=100, required=False)
    prenom = serializers.CharField(max_length=100, required=False, allow_blank=True)
    telephone = serializers.CharField(max_length=20, required=False)
    languePreferee = serializers.ChoiceField(choices=["fr", "en"], required=False, source="langue_preferee")

    def validate_telephone(self, value: str) -> str:
        if not PHONE_REGEX.match(value):
            raise serializers.ValidationError("Format de numéro de téléphone invalide.")
        return value


class DeleteAccountSerializer(serializers.Serializer):
    motDePasse = serializers.CharField(max_length=128)
    motif = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")


class StaffCreateSerializer(serializers.Serializer):
    role = serializers.CharField(max_length=24)
    nom = serializers.CharField(max_length=100)
    prenom = serializers.CharField(max_length=100, required=False, default="", allow_blank=True)
    telephone = serializers.CharField(max_length=20)
    email = serializers.EmailField(required=False, allow_null=True, allow_blank=True)

    def validate_telephone(self, value: str) -> str:
        if not PHONE_REGEX.match(value):
            raise serializers.ValidationError("Format de numéro de téléphone invalide.")
        return value


class StatutChangeSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=["SUSPENDRE", "REACTIVER"])
