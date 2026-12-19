from django.urls import path

from .views import (
    CreneauDetailView,
    CreneauxView,
    InternalCreneauDispoView,
    InternalCreneauReleaseView,
    InternalCreneauReserveView,
    InternalLivraisonCreateView,
    InternalLivreurProvisionView,
    InternalZoneDetailView,
    LivraisonAccepterView,
    LivraisonAnnulerView,
    LivraisonIncidentsView,
    LivraisonPositionView,
    LivraisonsDisponiblesView,
    LivraisonSuiviView,
    LivraisonTerminerView,
    ZonesView,
)

urlpatterns = [
    path("creneaux", CreneauxView.as_view(), name="creneaux"),
    path("creneaux/<uuid:id_creneau>", CreneauDetailView.as_view(), name="creneau-detail"),
    path("zones", ZonesView.as_view(), name="zones"),
    path("livraisons/disponibles", LivraisonsDisponiblesView.as_view(), name="livraisons-disponibles"),
    path("livraisons/<uuid:id_livraison>/accepter", LivraisonAccepterView.as_view(), name="livraison-accepter"),
    path("livraisons/<uuid:id_livraison>/position", LivraisonPositionView.as_view(), name="livraison-position"),
    path("livraisons/<uuid:id_livraison>/suivi", LivraisonSuiviView.as_view(), name="livraison-suivi"),
    path("livraisons/<uuid:id_livraison>/terminer", LivraisonTerminerView.as_view(), name="livraison-terminer"),
    path("livraisons/<uuid:id_livraison>/incidents", LivraisonIncidentsView.as_view(), name="livraison-incidents"),
    path("livraisons/<uuid:id_livraison>/annuler", LivraisonAnnulerView.as_view(), name="livraison-annuler"),
]

internal_urlpatterns = [
    path("creneaux/<uuid:id_creneau>/disponibilite", InternalCreneauDispoView.as_view(), name="internal-creneau-dispo"),
    path("creneaux/<uuid:id_creneau>/reserve", InternalCreneauReserveView.as_view(), name="internal-creneau-reserve"),
    path("creneaux/reservations/<uuid:id_commande>", InternalCreneauReleaseView.as_view(), name="internal-creneau-release"),
    path("zones/<uuid:id_zone>", InternalZoneDetailView.as_view(), name="internal-zone-detail"),
    path("livraisons", InternalLivraisonCreateView.as_view(), name="internal-livraison-create"),
    path("livreurs", InternalLivreurProvisionView.as_view(), name="internal-livreur-provision"),
]
