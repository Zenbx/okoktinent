"""REST & /internal/* views for all 22 Boutique endpoints."""
from __future__ import annotations

from django.db import IntegrityError, transaction
from django.utils import timezone
from okok_common.events import publish_domain_event
from okok_common.exceptions import ConflictProblem, ForbiddenProblem, NotFoundProblem, UnprocessableProblem
from okok_common.pagination import paginate_queryset_response
from okok_common.permissions import IsInternalService, require_roles
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    Avis,
    Commande,
    Fournisseur,
    HistoriqueStatutCommande,
    LignePanier,
    Menu,
    OffreMenu,
    OffreProduit,
    OffrePromotionnelle,
    Produit,
)
from .serializers import (
    AvisSerializer,
    CommandeSerializer,
    LignePanierSerializer,
    MenuSerializer,
    ProduitSerializer,
    PromotionSerializer,
)
from .services import BoutiqueService, resolve_or_create_panier


def _identity_from_request(request):
    uid = str(request.user.id) if getattr(request.user, "is_authenticated", False) else None
    visitor = request.headers.get("X-Visitor-Token")
    return uid, visitor


class MenusView(APIView):
    def get_permissions(self):
        return [require_roles("ADMIN")()] if self.request.method == "POST" else [AllowAny()]

    def get(self, request):
        return paginate_queryset_response(Menu.objects.filter(statut="ACTIF"), request, MenuSerializer)

    def post(self, request):
        nom = str(request.data.get("nom", "")).strip()
        if not nom:
            raise UnprocessableProblem("Nom du menu requis.")
        if Menu.objects.filter(nom__iexact=nom).exists():
            raise ConflictProblem("Un menu portant ce nom existe déjà.")
        menu = Menu.objects.create(
            nom=nom,
            categorie=request.data.get("categorie", "OKOK"),
            description=request.data.get("description", ""),
            image_url=request.data.get("imageUrl", ""),
        )
        return Response(MenuSerializer(menu).data, status=status.HTTP_201_CREATED)


class ProduitsListCreateView(APIView):
    def get_permissions(self):
        return [require_roles("FOURNISSEUR", "ADMIN")()] if self.request.method == "POST" else [AllowAny()]

    def get(self, request):
        qs = Produit.objects.select_related("menu").exclude(statut_publication="SUPPRIME")
        cat = request.query_params.get("categorie")
        if cat:
            qs = qs.filter(menu__categorie__iexact=cat)
        if request.query_params.get("disponible", "").lower() == "true":
            qs = qs.filter(stock_disponible__gt=0, statut_publication="PUBLIE")
        return paginate_queryset_response(qs, request, ProduitSerializer)

    def post(self, request):
        menu = Menu.objects.filter(id_menu=request.data.get("idMenu"), statut="ACTIF").first()
        if not menu:
            raise NotFoundProblem("Menu parent introuvable.")
        fournisseur, _ = Fournisseur.objects.get_or_create(
            id_utilisateur_ref=request.user.id,
            defaults={"nom_etablissement": "Fournisseur OkokTinent", "telephone": "+237600000000"},
        )
        try:
            prix = int(request.data.get("prixFcfa", 0))
            poids = int(request.data.get("poidsNetG", 0))
            stock = int(request.data.get("stockDisponible", 0))
        except (TypeError, ValueError) as exc:
            raise UnprocessableProblem("Prix, poids et stock doivent être numériques.") from exc
        if prix <= 0 or poids <= 0 or stock < 0:
            raise UnprocessableProblem("Prix et poids doivent être > 0, stock >= 0.")

        statut_pub = "PUBLIE" if stock > 0 else "INDISPONIBLE"
        prod = Produit.objects.create(
            menu=menu,
            fournisseur=fournisseur,
            nom=request.data.get("nom", menu.nom),
            prix_fcfa=prix,
            poids_net_g=poids,
            unite_vente=request.data.get("uniteVente", "PLAT"),
            composition=request.data.get("composition", ""),
            allergenes=request.data.get("allergenes", ""),
            stock_disponible=stock,
            statut_publication=statut_pub,
        )
        return Response(ProduitSerializer(prod).data, status=status.HTTP_201_CREATED)


class ProduitDetailView(APIView):
    permission_classes = [require_roles("FOURNISSEUR", "ADMIN")]

    def _get_owned_product(self, id_produit: str, request) -> Produit:
        prod = Produit.objects.select_related("fournisseur", "menu").filter(id_produit=id_produit).exclude(statut_publication="SUPPRIME").first()
        if not prod:
            raise NotFoundProblem("Produit introuvable.")
        if request.user.role.upper() != "ADMIN" and str(prod.fournisseur.id_utilisateur_ref) != str(request.user.id):
            raise ForbiddenProblem("Ce produit appartient à un autre fournisseur.")
        return prod

    def patch(self, request, id_produit: str):
        prod = self._get_owned_product(id_produit, request)
        client_version = request.data.get("version")
        if client_version is not None and int(client_version) != prod.version:
            raise ConflictProblem("Modification concurrente détectée sur le produit.")
        for src, dst in [("prixFcfa", "prix_fcfa"), ("stockDisponible", "stock_disponible"), ("nom", "nom"), ("statutPublication", "statut_publication")]:
            if src in request.data:
                setattr(prod, dst, request.data[src])
        prod.version += 1
        prod.save()
        if prod.stock_disponible <= prod.stock_seuil_critique:
            publish_domain_event(
                "events:notification",
                {
                    "id_evenement_source": f"stock:{prod.id_produit}:v{prod.version}",
                    "code_evenement": "ALERTE_STOCK_BAS",
                    "id_utilisateur_ref": str(prod.fournisseur.id_utilisateur_ref),
                    "canal": "IN_APP",
                    "contact_destinataire": prod.fournisseur.telephone,
                    "langue": "fr",
                    "variables": {"produit": prod.nom, "stock": prod.stock_disponible},
                },
            )
        return Response(ProduitSerializer(prod).data, status=status.HTTP_200_OK)

    @transaction.atomic
    def delete(self, request, id_produit: str):
        prod = self._get_owned_product(id_produit, request)
        LignePanier.objects.filter(produit=prod).delete()
        prod.statut_publication = "SUPPRIME"
        prod.save(update_fields=["statut_publication"])
        return Response({"ok": True}, status=status.HTTP_200_OK)


class PromotionsView(APIView):
    def get_permissions(self):
        return [require_roles("ADMIN")()] if self.request.method == "POST" else [AllowAny()]

    def get(self, request):
        qs = OffrePromotionnelle.objects.all()
        if statut := request.query_params.get("statut"):
            qs = qs.filter(statut=statut.upper())
        return paginate_queryset_response(qs, request, PromotionSerializer)

    @transaction.atomic
    def post(self, request):
        prod_ids = request.data.get("produits", [])
        menu_ids = request.data.get("menus", [])
        if (prod_ids and menu_ids) or (not prod_ids and not menu_ids):
            raise UnprocessableProblem("Une promotion cible des produits OU des menus (EF-12).")
        offre = OffrePromotionnelle.objects.create(
            nom=request.data["nom"],
            type_reduction=request.data["typeReduction"],
            valeur=request.data["valeur"],
            date_debut=request.data["dateDebut"],
            date_fin=request.data["dateFin"],
        )
        for pid in prod_ids:
            if p := Produit.objects.filter(id_produit=pid).first():
                OffreProduit.objects.create(offre=offre, produit=p)
        for mid in menu_ids:
            if m := Menu.objects.filter(id_menu=mid).first():
                OffreMenu.objects.create(offre=offre, menu=m)
        return Response(PromotionSerializer(offre).data, status=status.HTTP_201_CREATED)


class PromotionDetailView(APIView):
    permission_classes = [require_roles("ADMIN")]

    def delete(self, request, id_offre: str):
        offre = OffrePromotionnelle.objects.filter(id_offre=id_offre).first()
        if not offre:
            raise NotFoundProblem("Promotion introuvable.")
        offre.statut = "ANNULEE"
        offre.save(update_fields=["statut"])
        return Response({"ok": True}, status=status.HTTP_200_OK)


class PanierLignesView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        uid, visitor = _identity_from_request(request)
        panier = resolve_or_create_panier(uid, visitor)
        lignes = panier.lignes.select_related("produit").all()
        return Response({
            "id_panier": str(panier.id_panier),
            "jeton_visiteur": str(panier.jeton_visiteur),
            "lignes": LignePanierSerializer(lignes, many=True).data,
        })

    def post(self, request):
        uid, visitor = _identity_from_request(request)
        panier = resolve_or_create_panier(uid, visitor)
        prod = Produit.objects.filter(id_produit=request.data.get("idProduit"), statut_publication="PUBLIE").first()
        qte = int(request.data.get("quantite", 1))
        if not prod or prod.stock_disponible < qte or qte <= 0:
            raise ConflictProblem("Produit indisponible ou stock insuffisant.")
        lp, created = LignePanier.objects.get_or_create(
            panier=panier,
            produit=prod,
            accompagnement_id=request.data.get("idAccomp"),
            defaults={"quantite": qte, "supplements_json": request.data.get("supplements", [])},
        )
        if not created:
            if lp.quantite + qte > prod.stock_disponible:
                raise ConflictProblem("Quantité cumulée supérieure au stock disponible.")
            lp.quantite += qte
            lp.save(update_fields=["quantite"])
        lignes = panier.lignes.select_related("produit").all()
        return Response({"id_panier": str(panier.id_panier), "jeton_visiteur": str(panier.jeton_visiteur), "lignes": LignePanierSerializer(lignes, many=True).data})


class PanierLigneDetailView(APIView):
    permission_classes = [AllowAny]

    def delete(self, request, id_ligne: str):
        uid, visitor = _identity_from_request(request)
        panier = resolve_or_create_panier(uid, visitor)
        deleted, _ = LignePanier.objects.filter(id_ligne_panier=id_ligne, panier=panier).delete()
        if not deleted:
            raise NotFoundProblem("Ligne de panier introuvable.")
        return Response({"ok": True}, status=status.HTTP_200_OK)


class CommandesView(APIView):
    def get_permissions(self):
        return [IsAuthenticated()] if self.request.method == "GET" else [AllowAny()]

    def get(self, request):
        qs = Commande.objects.prefetch_related("lignes").all()
        if request.user.role.upper() != "ADMIN":
            qs = qs.filter(id_client_ref=request.user.id)
        if st := request.query_params.get("statut"):
            qs = qs.filter(statut_commande=st.upper())
        return paginate_queryset_response(qs, request, CommandeSerializer)

    def post(self, request):
        idemp_key = request.headers.get("Idempotency-Key") or request.data.get("idempotencyKey")
        if not idemp_key:
            raise UnprocessableProblem("En-tête Idempotency-Key requis.")
        uid, visitor = _identity_from_request(request)
        cmd = BoutiqueService.create_order(
            user_id=uid,
            jeton_visiteur=visitor,
            idemp_key=str(idemp_key),
            mode_remise=request.data.get("modeRemise", "LIVRAISON"),
            id_creneau_ref=str(request.data.get("idCreneau")),
            id_zone_ref=request.data.get("idZone"),
            nom_visiteur=request.data.get("nomVisiteur", ""),
            tel_visiteur=request.data.get("telVisiteur", ""),
            frais_livraison_fcfa=int(request.data.get("fraisLivraisonFcfa", 0)),
            canal_vente=request.data.get("canalVente", "EN_LIGNE"),
            correlation_id=getattr(request, "correlation_id", ""),
        )
        return Response(CommandeSerializer(cmd).data, status=status.HTTP_201_CREATED)


class CommandeDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, id_commande: str):
        cmd = Commande.objects.prefetch_related("lignes").filter(id_commande=id_commande).first()
        if not cmd:
            raise NotFoundProblem("Commande introuvable.")
        if request.user.role.upper() != "ADMIN" and str(cmd.id_client_ref) != str(request.user.id):
            raise ForbiddenProblem("Accès refusé.")
        return Response(CommandeSerializer(cmd).data, status=status.HTTP_200_OK)


class CommandeAnnulerView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, id_commande: str):
        cmd = Commande.objects.filter(id_commande=id_commande).first()
        if not cmd:
            raise NotFoundProblem("Commande introuvable.")
        if request.user.role.upper() != "ADMIN" and str(cmd.id_client_ref) != str(request.user.id):
            raise ForbiddenProblem("Accès refusé.")
        updated = BoutiqueService.cancel_order(
            cmd=cmd,
            motif=str(request.data.get("motifAnnulation", "")),
            actor_id=request.user.id,
            correlation_id=getattr(request, "correlation_id", ""),
        )
        return Response(CommandeSerializer(updated).data, status=status.HTTP_200_OK)


class CommandePreparationView(APIView):
    permission_classes = [require_roles("FOURNISSEUR", "ADMIN")]

    def patch(self, request, id_commande: str):
        cmd = Commande.objects.filter(id_commande=id_commande).first()
        if not cmd:
            raise NotFoundProblem("Commande introuvable.")
        new_st = str(request.data.get("statut", "")).upper()
        if new_st not in ("EN_PREPARATION", "PRETE"):
            raise UnprocessableProblem("Statut de préparation invalide.")
        ancien = cmd.statut_commande
        if ancien not in ("CONFIRMEE", "EN_PREPARATION"):
            raise ConflictProblem(f"Transition impossible depuis {ancien}.")
        cmd.statut_commande = new_st
        cmd.save(update_fields=["statut_commande"])
        HistoriqueStatutCommande.objects.create(commande=cmd, ancien_statut=ancien, nouveau_statut=new_st, auteur_ref=request.user.id)
        return Response(CommandeSerializer(cmd).data, status=status.HTTP_200_OK)


class ProduitAvisView(APIView):
    def get_permissions(self):
        return [require_roles("ADMIN")()] if self.request.method == "DELETE" else [require_roles("CLIENT")()]

    def post(self, request, id_produit: str):
        note = int(request.data.get("note", 0))
        if note < 1 or note > 5:
            raise UnprocessableProblem("La note doit être comprise entre 1 et 5.")
        cmd = Commande.objects.filter(
            id_commande=request.data.get("idCommande"),
            id_client_ref=request.user.id,
            statut_commande="LIVREE",
            lignes__produit_id=id_produit,
        ).first()
        if not cmd:
            raise ForbiddenProblem("Seul un achat livré vérifié permet de déposer un avis.")
        try:
            avis = Avis.objects.create(
                produit_id=id_produit,
                commande=cmd,
                id_client_ref=request.user.id,
                note=note,
                commentaire=request.data.get("commentaire", ""),
            )
        except IntegrityError as exc:
            raise ConflictProblem("Vous avez déjà déposé un avis pour ce produit sur cette commande.") from exc
        return Response(AvisSerializer(avis).data, status=status.HTTP_201_CREATED)

    def delete(self, request, id_produit: str):
        id_avis = request.data.get("idAvis") or request.query_params.get("idAvis")
        deleted, _ = Avis.objects.filter(id_avis=id_avis, produit_id=id_produit).delete()
        if not deleted:
            raise NotFoundProblem("Avis introuvable.")
        return Response({"ok": True}, status=status.HTTP_200_OK)


class InternalVerifyPinView(APIView):
    authentication_classes = []
    permission_classes = [IsInternalService]

    def post(self, request, id_commande: str):
        cmd = Commande.objects.filter(id_commande=id_commande).first()
        if not cmd:
            raise NotFoundProblem("Commande introuvable.")
        if not BoutiqueService.verify_pin(cmd=cmd, code_pin=str(request.data.get("codePin", ""))):
            raise UnprocessableProblem("Code PIN de remise invalide.")
        return Response({"valid": True}, status=status.HTTP_200_OK)


class InternalPaymentConfirmedView(APIView):
    authentication_classes = []
    permission_classes = [IsInternalService]

    def post(self, request, id_commande: str):
        cmd = Commande.objects.filter(id_commande=id_commande).first()
        if not cmd:
            raise NotFoundProblem("Commande introuvable.")
        BoutiqueService.confirm_payment(cmd=cmd)
        return Response({"ok": True, "statut": cmd.statut_commande}, status=status.HTTP_200_OK)


class InternalCommandeStatusView(APIView):
    authentication_classes = []
    permission_classes = [IsInternalService]

    def post(self, request, id_commande: str):
        cmd = Commande.objects.filter(id_commande=id_commande).first()
        if not cmd:
            raise NotFoundProblem("Commande introuvable.")
        new_st = str(request.data.get("statut", "")).upper()
        if new_st not in ("EN_LIVRAISON", "LIVREE", "ECHEC_LIVRAISON"):
            raise ConflictProblem("Statut interne invalide.")
        ancien = cmd.statut_commande
        cmd.statut_commande = new_st
        cmd.save(update_fields=["statut_commande"])
        HistoriqueStatutCommande.objects.create(commande=cmd, ancien_statut=ancien, nouveau_statut=new_st)
        return Response({"ok": True, "statut": new_st}, status=status.HTTP_200_OK)
