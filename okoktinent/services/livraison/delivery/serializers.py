import json
from django.conf import settings
from rest_framework import serializers

from .models import CreneauHoraire, IncidentLivraison, Livraison, Livreur, PositionGps, ZoneLivraison


def resolve_live_gps(liv: Livraison) -> dict | None:
    if liv.statut_livraison not in ("ASSIGNEE", "EN_COURS"):
        return None
    rc = getattr(settings, "OKOK_REDIS_CACHE", None)
    if rc is not None:
        try:
            raw = rc.get(f"gps:livraison:{liv.id_livraison}")
            if raw:
                return json.loads(raw)
        except Exception:
            pass
    last = PositionGps.objects.filter(livraison=liv).first()
    if last:
        return {"lat": str(last.latitude), "lon": str(last.longitude)}
    return None


class ZoneSerializer(serializers.ModelSerializer):
    class Meta:
        model = ZoneLivraison
        fields = ["id_zone", "nom_zone", "tarif_fcfa", "duree_max_min", "max_arrets_autorises", "active"]


class CreneauSerializer(serializers.ModelSerializer):
    places_restantes = serializers.SerializerMethodField()

    class Meta:
        model = CreneauHoraire
        fields = [
            "id_creneau",
            "jour_semaine",
            "date_specifique",
            "heure_debut",
            "heure_fin",
            "capacite_max",
            "reservations_actuelles",
            "places_restantes",
            "statut_creneau",
        ]

    def get_places_restantes(self, obj) -> int:
        return max(0, obj.capacite_max - obj.reservations_actuelles)


class LivreurMeSerializer(serializers.ModelSerializer):
    nom_zone = serializers.CharField(source="zone_principale.nom_zone", read_only=True)

    class Meta:
        model = Livreur
        fields = [
            "id_livreur",
            "id_utilisateur_ref",
            "zone_principale",
            "nom_zone",
            "nom",
            "prenom",
            "telephone",
            "vehicule",
            "plaque_immatriculation",
            "disponibilite",
            "statut",
        ]


class LivraisonDisponibleSerializer(serializers.ModelSerializer):
    """Liste des courses disponibles avant acceptation : pas de téléphone client (B-09)."""

    nom_zone = serializers.CharField(source="zone.nom_zone", read_only=True)

    class Meta:
        model = Livraison
        fields = [
            "id_livraison",
            "id_commande_ref",
            "reference_commande",
            "creneau",
            "zone",
            "nom_zone",
            "date_livraison",
            "statut_livraison",
            "frais_livraison",
            "adresse_livraison",
            "nb_articles",
        ]


class LivraisonSerializer(serializers.ModelSerializer):
    nom_zone = serializers.CharField(source="zone.nom_zone", read_only=True)
    id_utilisateur_livreur = serializers.SerializerMethodField()

    class Meta:
        model = Livraison
        fields = [
            "id_livraison",
            "id_commande_ref",
            "reference_commande",
            "livreur",
            "id_utilisateur_livreur",
            "creneau",
            "zone",
            "nom_zone",
            "date_livraison",
            "heure_prise_en_charge",
            "heure_remise",
            "statut_livraison",
            "frais_livraison",
            "nom_destinataire",
            "tel_destinataire",
            "adresse_livraison",
            "repere_livraison",
            "nb_articles",
            "ordre_tournee",
            "integrite_scelle",
            "temp_arrivee_c",
            "code_remise_valide",
            "tentatives_pin",
        ]

    def get_id_utilisateur_livreur(self, obj: Livraison) -> str | None:
        return str(obj.livreur.id_utilisateur_ref) if obj.livreur else None


class LivraisonAdminSerializer(LivraisonSerializer):
    position = serializers.SerializerMethodField()

    class Meta(LivraisonSerializer.Meta):
        fields = LivraisonSerializer.Meta.fields + ["position"]

    def get_position(self, obj: Livraison) -> dict | None:
        return resolve_live_gps(obj)


class LivraisonPublicSuiviSerializer(serializers.ModelSerializer):
    class Meta:
        model = Livraison
        fields = [
            "id_livraison",
            "id_commande_ref",
            "reference_commande",
            "creneau",
            "zone",
            "date_livraison",
            "heure_prise_en_charge",
            "heure_remise",
            "statut_livraison",
            "frais_livraison",
        ]


class PositionGpsSerializer(serializers.ModelSerializer):
    class Meta:
        model = PositionGps
        fields = ["id_position", "latitude", "longitude", "horodatage"]


class IncidentSerializer(serializers.ModelSerializer):
    reference_commande = serializers.CharField(source="livraison.reference_commande", read_only=True)

    class Meta:
        model = IncidentLivraison
        fields = [
            "id_incident",
            "livraison",
            "reference_commande",
            "type_incident",
            "description",
            "decision_admin",
            "commentaire_admin",
            "repas_isole",
            "date_signalement",
        ]
