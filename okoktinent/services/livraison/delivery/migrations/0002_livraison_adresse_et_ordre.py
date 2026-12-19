from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("delivery", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="livraison",
            name="adresse_livraison",
            field=models.CharField(blank=True, default="", max_length=255),
        ),
        migrations.AddField(
            model_name="livraison",
            name="repere_livraison",
            field=models.CharField(blank=True, default="", max_length=255),
        ),
        migrations.AddField(
            model_name="livraison",
            name="nb_articles",
            field=models.IntegerField(default=0),
        ),
        migrations.AddField(
            model_name="livraison",
            name="ordre_tournee",
            field=models.SmallIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="incidentlivraison",
            name="commentaire_admin",
            field=models.TextField(blank=True, default=""),
        ),
    ]
