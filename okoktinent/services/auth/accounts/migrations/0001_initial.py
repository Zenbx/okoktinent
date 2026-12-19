from django.db import migrations, models
import django.db.models.deletion
import uuid


class Migration(migrations.Migration):
    initial = True
    dependencies = []

    operations = [
        migrations.CreateModel(
            name="RoleActeur",
            fields=[
                ("id_role", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("code_role", models.CharField(max_length=32, unique=True)),
                ("libelle", models.CharField(max_length=100)),
                ("permissions_json", models.JSONField(default=dict)),
            ],
            options={"db_table": "role_acteur"},
        ),
        migrations.CreateModel(
            name="CompteUtilisateur",
            fields=[
                ("id_utilisateur", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("nom", models.CharField(max_length=100)),
                ("prenom", models.CharField(blank=True, default="", max_length=100)),
                ("telephone", models.CharField(max_length=20, unique=True)),
                ("email", models.EmailField(blank=True, max_length=150, null=True, unique=True)),
                ("mot_de_passe_hache", models.CharField(max_length=255)),
                ("statut_compte", models.CharField(choices=[("NON_ACTIVE", "Non activé"), ("ACTIF", "Actif"), ("SUSPENDU", "Suspendu"), ("SUPPRIME", "Supprimé")], db_index=True, default="NON_ACTIVE", max_length=20)),
                ("langue_preferee", models.CharField(default="fr", max_length=2)),
                ("doit_changer_mdp", models.BooleanField(default=False)),
                ("expiration_provisoire", models.DateTimeField(blank=True, null=True)),
                ("tentatives_echec_connexion", models.SmallIntegerField(default=0)),
                ("bloque_jusqua", models.DateTimeField(blank=True, null=True)),
                ("date_inscription", models.DateTimeField(auto_now_add=True)),
                ("role", models.ForeignKey(db_column="id_role", on_delete=django.db.models.deletion.PROTECT, related_name="comptes", to="accounts.roleacteur")),
            ],
            options={"db_table": "compte_utilisateur", "ordering": ["-date_inscription"]},
        ),
        migrations.CreateModel(
            name="VerificationOtp",
            fields=[
                ("id_otp", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("telephone_cible", models.CharField(db_index=True, max_length=20)),
                ("code_hache", models.CharField(max_length=128)),
                ("motif", models.CharField(max_length=24)),
                ("nombre_tentatives", models.SmallIntegerField(default=0)),
                ("date_expiration", models.DateTimeField()),
                ("est_consomme", models.BooleanField(default=False)),
                ("date_creation", models.DateTimeField(auto_now_add=True)),
                ("utilisateur", models.ForeignKey(db_column="id_utilisateur", on_delete=django.db.models.deletion.CASCADE, related_name="otps", to="accounts.compteutilisateur")),
            ],
            options={"db_table": "verification_otp", "ordering": ["-date_creation"]},
        ),
        migrations.CreateModel(
            name="JetonRafraichissement",
            fields=[
                ("id_jeton", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("identifiant_jti", models.CharField(max_length=64, unique=True)),
                ("derniere_activite", models.DateTimeField(auto_now_add=True)),
                ("date_expiration", models.DateTimeField()),
                ("est_revoque", models.BooleanField(default=False)),
                ("utilisateur", models.ForeignKey(db_column="id_utilisateur", on_delete=django.db.models.deletion.CASCADE, related_name="refresh_tokens", to="accounts.compteutilisateur")),
            ],
            options={"db_table": "jeton_rafraichissement"},
        ),
        migrations.CreateModel(
            name="JournalActivite",
            fields=[
                ("id_journal", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("type_action", models.CharField(db_index=True, max_length=40)),
                ("adresse_ip", models.CharField(blank=True, default="", max_length=45)),
                ("details_json", models.JSONField(default=dict)),
                ("horodatage", models.DateTimeField(auto_now_add=True)),
                ("utilisateur", models.ForeignKey(blank=True, db_column="id_utilisateur", null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="journaux", to="accounts.compteutilisateur")),
            ],
            options={"db_table": "journal_activite", "ordering": ["-horodatage"]},
        ),
    ]
