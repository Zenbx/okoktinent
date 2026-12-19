from rest_framework import serializers

from .models import (
    Accompagnement,
    Avis,
    Commande,
    LigneCommande,
    LignePanier,
    Menu,
    OffrePromotionnelle,
    Produit,
    Supplement,
)


class AccompagnementSerializer(serializers.ModelSerializer):
    class Meta:
        model = Accompagnement
        fields = ["id_accompagnement", "nom", "poids_net_g", "actif"]


class SupplementSerializer(serializers.ModelSerializer):
    class Meta:
        model = Supplement
        fields = ["id_supplement", "nom", "unite", "prix_fcfa", "qte_max_par_plat"]


class MenuSerializer(serializers.ModelSerializer):
    class Meta:
        model = Menu
        fields = ["id_menu", "nom", "categorie", "description", "image_url", "statut"]


class ProduitSerializer(serializers.ModelSerializer):
    menu_nom = serializers.CharField(source="menu.nom", read_only=True)
    categorie = serializers.CharField(source="menu.categorie", read_only=True)

    class Meta:
        model = Produit
        fields = [
            "id_produit",
            "menu",
            "menu_nom",
            "categorie",
            "fournisseur",
            "nom",
            "prix_fcfa",
            "poids_net_g",
            "unite_vente",
            "composition",
            "allergenes",
            "stock_disponible",
            "stock_reserve",
            "stock_seuil_critique",
            "statut_publication",
            "version",
        ]
        read_only_fields = ["id_produit", "stock_reserve", "version"]


class PromotionSerializer(serializers.ModelSerializer):
    class Meta:
        model = OffrePromotionnelle
        fields = ["id_offre", "nom", "type_reduction", "valeur", "date_debut", "date_fin", "statut"]


class LignePanierSerializer(serializers.ModelSerializer):
    nom_produit = serializers.CharField(source="produit.nom", read_only=True)
    prix_fcfa = serializers.DecimalField(source="produit.prix_fcfa", max_digits=12, decimal_places=0, read_only=True)

    class Meta:
        model = LignePanier
        fields = ["id_ligne_panier", "produit", "nom_produit", "prix_fcfa", "accompagnement", "quantite", "supplements_json"]


class LigneCommandeSerializer(serializers.ModelSerializer):
    class Meta:
        model = LigneCommande
        fields = [
            "id_ligne_commande",
            "produit",
            "nom_produit_snapshot",
            "prix_unitaire_snapshot",
            "montant_remise_ligne",
            "nom_accomp_snapshot",
            "quantite",
            "sous_total",
        ]


class CommandeSerializer(serializers.ModelSerializer):
    lignes = LigneCommandeSerializer(many=True, read_only=True)

    class Meta:
        model = Commande
        fields = [
            "id_commande",
            "reference",
            "id_creneau_ref",
            "id_zone_ref",
            "mode_remise",
            "canal_vente",
            "montant_produits",
            "frais_livraison",
            "montant_remise",
            "montant_total",
            "statut_commande",
            "expire_reservation_a",
            "date_commande",
            "lignes",
        ]


class AvisSerializer(serializers.ModelSerializer):
    class Meta:
        model = Avis
        fields = ["id_avis", "produit", "commande", "note", "commentaire", "statut_moderation", "achat_verifie", "date_publication"]
        read_only_fields = ["id_avis", "statut_moderation", "achat_verifie", "date_publication"]
