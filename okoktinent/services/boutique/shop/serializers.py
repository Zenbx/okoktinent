from rest_framework import serializers

from .models import (
    Accompagnement,
    Avis,
    Commande,
    HistoriqueStatutCommande,
    LigneCommande,
    LigneCommandeSupplement,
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
    accompagnements = serializers.SerializerMethodField()
    supplements = serializers.SerializerMethodField()

    class Meta:
        model = Menu
        fields = ["id_menu", "nom", "categorie", "description", "image_url", "statut", "accompagnements", "supplements"]

    def get_accompagnements(self, obj: Menu) -> list[dict]:
        rows = [ma.accompagnement for ma in obj.menu_accompagnements.select_related("accompagnement").all() if ma.accompagnement.actif]
        return AccompagnementSerializer(rows, many=True).data

    def get_supplements(self, obj: Menu) -> list[dict]:
        rows = [ms.supplement for ms in obj.menu_supplements.select_related("supplement").all()]
        return SupplementSerializer(rows, many=True).data


class ProduitSerializer(serializers.ModelSerializer):
    menu_nom = serializers.CharField(source="menu.nom", read_only=True)
    categorie = serializers.CharField(source="menu.categorie", read_only=True)
    id_fournisseur = serializers.UUIDField(source="fournisseur_id", read_only=True)

    class Meta:
        model = Produit
        fields = [
            "id_produit",
            "menu",
            "menu_nom",
            "categorie",
            "fournisseur",
            "id_fournisseur",
            "nom",
            "prix_fcfa",
            "poids_net_g",
            "unite_vente",
            "composition",
            "allergenes",
            "image_url",
            "stock_disponible",
            "stock_reserve",
            "stock_seuil_critique",
            "statut_publication",
            "version",
        ]
        read_only_fields = ["id_produit", "id_fournisseur", "stock_reserve", "version"]


class ProduitDetailSerializer(ProduitSerializer):
    accompagnements = serializers.SerializerMethodField()
    supplements = serializers.SerializerMethodField()

    class Meta(ProduitSerializer.Meta):
        fields = ProduitSerializer.Meta.fields + ["accompagnements", "supplements"]

    def get_accompagnements(self, obj: Produit) -> list[dict]:
        rows = [ma.accompagnement for ma in obj.menu.menu_accompagnements.select_related("accompagnement").all() if ma.accompagnement.actif]
        return AccompagnementSerializer(rows, many=True).data

    def get_supplements(self, obj: Produit) -> list[dict]:
        rows = [ms.supplement for ms in obj.menu.menu_supplements.select_related("supplement").all()]
        return SupplementSerializer(rows, many=True).data


class PromotionSerializer(serializers.ModelSerializer):
    class Meta:
        model = OffrePromotionnelle
        fields = ["id_offre", "nom", "type_reduction", "valeur", "date_debut", "date_fin", "statut"]


class LignePanierSerializer(serializers.ModelSerializer):
    nom_produit = serializers.CharField(source="produit.nom", read_only=True)
    prix_fcfa = serializers.DecimalField(source="produit.prix_fcfa", max_digits=12, decimal_places=0, read_only=True)
    nom_accompagnement = serializers.CharField(source="accompagnement.nom", read_only=True, default="")
    image_url = serializers.CharField(source="produit.image_url", read_only=True)

    class Meta:
        model = LignePanier
        fields = [
            "id_ligne_panier",
            "produit",
            "nom_produit",
            "prix_fcfa",
            "image_url",
            "accompagnement",
            "nom_accompagnement",
            "quantite",
            "supplements_json",
        ]


class LigneCommandeSupplementSerializer(serializers.ModelSerializer):
    class Meta:
        model = LigneCommandeSupplement
        fields = ["id_ligne_supplement", "supplement", "nom_supp_snapshot", "quantite", "prix_unitaire_snapshot", "sous_total"]


class LigneCommandeSerializer(serializers.ModelSerializer):
    supplements = LigneCommandeSupplementSerializer(many=True, read_only=True)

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
            "supplements",
        ]


class HistoriqueStatutSerializer(serializers.ModelSerializer):
    class Meta:
        model = HistoriqueStatutCommande
        fields = ["id_historique", "ancien_statut", "nouveau_statut", "auteur_ref", "horodatage"]


class CommandeSerializer(serializers.ModelSerializer):
    lignes = LigneCommandeSerializer(many=True, read_only=True)
    historiques = HistoriqueStatutSerializer(many=True, read_only=True)
    nom_destinataire = serializers.CharField(source="nom_visiteur", read_only=True)
    tel_destinataire = serializers.SerializerMethodField()
    nb_articles = serializers.SerializerMethodField()

    class Meta:
        model = Commande
        fields = [
            "id_commande",
            "reference",
            "id_creneau_ref",
            "id_zone_ref",
            "nom_destinataire",
            "tel_destinataire",
            "adresse_livraison",
            "repere_livraison",
            "nb_articles",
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
            "historiques",
        ]

    def get_tel_destinataire(self, obj: Commande) -> str:
        if self.context.get("hide_phone"):
            return ""
        return obj.tel_visiteur

    def get_nb_articles(self, obj: Commande) -> int:
        return sum(lc.quantite for lc in obj.lignes.all())


class AvisSerializer(serializers.ModelSerializer):
    produit_nom = serializers.CharField(source="produit.nom", read_only=True)
    auteur_nom = serializers.SerializerMethodField()

    class Meta:
        model = Avis
        fields = [
            "id_avis",
            "produit",
            "produit_nom",
            "commande",
            "auteur_nom",
            "note",
            "commentaire",
            "statut_moderation",
            "achat_verifie",
            "date_publication",
        ]
        read_only_fields = ["id_avis", "statut_moderation", "achat_verifie", "date_publication"]

    def get_auteur_nom(self, obj: Avis) -> str:
        return obj.auteur_nom or "Client vérifié"
