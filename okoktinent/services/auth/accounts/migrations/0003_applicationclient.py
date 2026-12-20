from django.db import migrations, models
import django.db.models.deletion
import uuid


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0002_compteutilisateur_adresse"),
    ]

    operations = [
        migrations.CreateModel(
            name="ApplicationClient",
            fields=[
                ("id_application", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("nom", models.CharField(max_length=100, unique=True)),
                ("description", models.CharField(blank=True, default="", max_length=255)),
                ("prefixe_cle", models.CharField(db_index=True, max_length=24)),
                ("cle_hachee", models.CharField(db_index=True, max_length=128)),
                ("est_active", models.BooleanField(db_index=True, default=True)),
                ("date_creation", models.DateTimeField(auto_now_add=True)),
                ("date_derniere_utilisation", models.DateTimeField(blank=True, null=True)),
                ("date_revocation", models.DateTimeField(blank=True, null=True)),
                (
                    "cree_par",
                    models.ForeignKey(
                        blank=True,
                        db_column="id_utilisateur_createur",
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="app_keys_crees",
                        to="accounts.compteutilisateur",
                    ),
                ),
            ],
            options={
                "db_table": "application_client",
                "ordering": ["-date_creation"],
            },
        ),
    ]
