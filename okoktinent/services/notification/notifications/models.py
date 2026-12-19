"""MLD schema_notification models (strict alignment with notif_02_mld.puml & C-03)."""
from __future__ import annotations

import uuid
from django.db import models


class ModeleNotification(models.Model):
    id_modele = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code_evenement = models.CharField(max_length=50, db_index=True)
    langue = models.CharField(max_length=2, default="fr")
    canal = models.CharField(max_length=16, default="SMS")
    sujet = models.CharField(max_length=150, blank=True, default="")
    corps_template = models.TextField()
    actif = models.BooleanField(default=True)

    class Meta:
        db_table = "modele_notification"
        constraints = [
            models.UniqueConstraint(fields=["code_evenement", "langue", "canal"], name="uq_modele_code_lang_canal"),
        ]


class Notification(models.Model):
    class StatutEnvoi(models.TextChoices):
        EN_ATTENTE = "EN_ATTENTE", "En attente"
        ENVOYEE = "ENVOYEE", "Envoyée"
        ECHEC_REPRISE = "ECHEC_REPRISE", "Échec (reprise programmée)"
        ECHEC_DEFINITIF = "ECHEC_DEFINITIF", "Échec définitif"

    id_notification = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    modele = models.ForeignKey(
        ModeleNotification,
        db_column="id_modele",
        on_delete=models.PROTECT,
        related_name="notifications",
    )
    id_utilisateur_ref = models.UUIDField(null=True, blank=True, db_index=True)
    id_evenement_source = models.CharField(max_length=120)
    canal = models.CharField(max_length=16)  # SMS | IN_APP
    contact_destinataire = models.CharField(max_length=120)
    langue_utilisee = models.CharField(max_length=2, default="fr")
    contenu_rendu = models.TextField()
    statut_envoi = models.CharField(max_length=20, choices=StatutEnvoi.choices, default=StatutEnvoi.EN_ATTENTE)
    est_lue = models.BooleanField(default=False)
    date_creation = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "notification"
        ordering = ["-date_creation"]
        constraints = [
            # C-03 : permet de notifier client ET livreur pour le même événement
            models.UniqueConstraint(
                fields=["id_evenement_source", "canal", "contact_destinataire"],
                name="uq_notif_evt_canal_contact",
            ),
        ]


class TentativeEnvoi(models.Model):
    id_tentative = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    notification = models.ForeignKey(
        Notification,
        db_column="id_notification",
        on_delete=models.CASCADE,
        related_name="tentatives",
    )
    numero_tentative = models.SmallIntegerField()
    code_reponse_passerelle = models.CharField(max_length=32, blank=True, default="")
    message_erreur = models.TextField(blank=True, default="")
    date_tentative = models.DateTimeField(auto_now_add=True)
    prochaine_tentative = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "tentative_envoi"
        ordering = ["numero_tentative"]
