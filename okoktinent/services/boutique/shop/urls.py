from django.urls import path

from .views import (
    CommandeAnnulerView,
    CommandeDetailView,
    CommandePreparationView,
    CommandesView,
    InternalClientActiveOrdersView,
    InternalCommandePaymentInfoView,
    InternalCommandeStatusView,
    InternalFournisseurProvisionView,
    InternalPaymentConfirmedView,
    InternalVerifyPinView,
    MenuOptionsView,
    MenusView,
    PanierLigneDetailView,
    PanierLignesView,
    ProduitAvisView,
    ProduitDetailView,
    ProduitsListCreateView,
    PromotionDetailView,
    PromotionsView,
)

urlpatterns = [
    path("menus", MenusView.as_view(), name="menus"),
    path("menus/options", MenuOptionsView.as_view(), name="menus-options"),
    path("produits", ProduitsListCreateView.as_view(), name="produits"),
    path("produits/<uuid:id_produit>", ProduitDetailView.as_view(), name="produit-detail"),
    path("produits/<uuid:id_produit>/avis", ProduitAvisView.as_view(), name="produit-avis"),
    path("promotions", PromotionsView.as_view(), name="promotions"),
    path("promotions/<uuid:id_offre>", PromotionDetailView.as_view(), name="promotion-detail"),
    path("panier/lignes", PanierLignesView.as_view(), name="panier-lignes"),
    path("panier/lignes/<uuid:id_ligne>", PanierLigneDetailView.as_view(), name="panier-ligne-detail"),
    path("commandes", CommandesView.as_view(), name="commandes"),
    path("commandes/<uuid:id_commande>", CommandeDetailView.as_view(), name="commande-detail"),
    path("commandes/<uuid:id_commande>/annuler", CommandeAnnulerView.as_view(), name="commande-annuler"),
    path("commandes/<uuid:id_commande>/preparation", CommandePreparationView.as_view(), name="commande-prep"),
]

internal_urlpatterns = [
    path("commandes/<uuid:id_commande>/verify-pin", InternalVerifyPinView.as_view(), name="internal-verify-pin"),
    path("commandes/<uuid:id_commande>/payment-confirmed", InternalPaymentConfirmedView.as_view(), name="internal-payment-confirmed"),
    path("commandes/<uuid:id_commande>/status", InternalCommandeStatusView.as_view(), name="internal-commande-status"),
    path("commandes/<uuid:id_commande>/payment-info", InternalCommandePaymentInfoView.as_view(), name="internal-commande-payment-info"),
    path("clients/<uuid:id_client>/active-orders", InternalClientActiveOrdersView.as_view(), name="internal-client-active-orders"),
    path("fournisseurs", InternalFournisseurProvisionView.as_view(), name="internal-fournisseur-provision"),
]
