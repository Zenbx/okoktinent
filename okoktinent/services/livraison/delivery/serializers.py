from rest_framework import serializers

from .models import CreneauHoraire, IncidentLivraison, Livraison, PositionGps, ZoneLivraison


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


class LivraisonSerializer(serializers.ModelSerializer):
    class Meta:
        model = Livraison
        fields = [
            "id_livraison",
            "id_commande_ref",
            "reference_commande",
            "livreur",
            "creneau",
            "zone",
            "date_livraison",
            "heure_prise_en_charge",
            "heure_remise",
            "statut_livraison",
            "frais_livraison",
            "integrite_scelle",
            "temp_arrivee_c",
            "code_remise_valide",
            "tentatives_pin",
        ]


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
    class Meta:
        model = IncidentLivraison
        fields = ["id_incident", "livraison", "type_incident", "description", "decision_admin", "repas_isole", "date_signalement"]
