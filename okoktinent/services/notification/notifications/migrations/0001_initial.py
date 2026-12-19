from django.db import migrations, models
import django.db.models.deletion
import uuid


class Migration(migrations.Migration):
    initial = True
    dependencies = []

    operations = [
        migrations.CreateModel(
            name="ModeleNotification",
            fields=[
                ("id_modele", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("code_evenement", models.CharField(db_index=True, max_length=50)),
                ("langue", models.CharField(default="fr", max_length=2)),
                ("canal", models.CharField(default="SMS", max_length=16)),
                ("sujet", models.CharField(blank=True, default="", max_length=150)),
                ("corps_template", models.TextField()),
                ("actif", models.BooleanField(default=True)),
            ],
            options={"db_table": "modele_notification"},
        ),
        migrations.AddConstraint(
            model_name="modelenotification",
            constraint=models.UniqueConstraint(fields=("code_evenement", "langue", "canal"), name="uq_modele_code_lang_canal"),
        ),
        migrations.CreateModel(
            name="Notification",
            fields=[
                ("id_notification", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("id_utilisateur_ref", models.UUIDField(blank=True, db_index=True, null=True)),
                ("id_evenement_source", models.CharField(max_length=120)),
                ("canal", models.CharField(max_length=16)),
                ("contact_destinataire", models.CharField(max_length=120)),
                ("langue_utilisee", models.CharField(default="fr", max_length=2)),
                ("contenu_rendu", models.TextField()),
                ("statut_envoi", models.CharField(choices=[("EN_ATTENTE", "En attente"), ("ENVOYEE", "Envoyée"), ("ECHEC_REPRISE", "Échec (reprise programmée)"), ("ECHEC_DEFINITIF", "Échec définitif")], default="EN_ATTENTE", max_length=20)),
                ("est_lue", models.BooleanField(default=False)),
                ("date_creation", models.DateTimeField(auto_now_add=True)),
                ("modele", models.ForeignKey(db_column="id_modele", on_delete=django.db.models.deletion.PROTECT, related_name="notifications", to="notifications.modelenotification")),
            ],
            options={"db_table": "notification", "ordering": ["-date_creation"]},
        ),
        migrations.AddConstraint(
            model_name="notification",
            constraint=models.UniqueConstraint(fields=("id_evenement_source", "canal", "contact_destinataire"), name="uq_notif_evt_canal_contact"),
        ),
        migrations.CreateModel(
            name="TentativeEnvoi",
            fields=[
                ("id_tentative", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("numero_tentative", models.SmallIntegerField()),
                ("code_reponse_passerelle", models.CharField(blank=True, default="", max_length=32)),
                ("message_erreur", models.TextField(blank=True, default="")),
                ("date_tentative", models.DateTimeField(auto_now_add=True)),
                ("prochaine_tentative", models.DateTimeField(blank=True, null=True)),
                ("notification", models.ForeignKey(db_column="id_notification", on_delete=django.db.models.deletion.CASCADE, related_name="tentatives", to="notifications.notification")),
            ],
            options={"db_table": "tentative_envoi", "ordering": ["numero_tentative"]},
        ),
    ]
