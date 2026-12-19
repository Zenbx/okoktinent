"""REST & /internal/* views for Boutique microservice."""
from __future__ import annotations

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from okok_common.events import call_internal_service, publish_domain_event
from okok_common.exceptions import (
    ConflictProblem,
    ForbiddenProblem,
    NotFoundProblem,
    UnprocessableProblem,
    require_decimal,
    require_int,
    require_uuid,
)
from okok_common.pagination import paginate_queryset_response
from okok_common.permissions import IsInternalService, require_roles
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    Accompagnement,
    Avis,
    Commande,
    EvenementOutbox,
    Fournisseur,
    HistoriqueStatutCommande,
    LignePanier,
    Menu,
    MenuAccompagnement,
    MenuSupplement,
    OffreMenu,
    OffreProduit,
    OffrePromotionnelle,
    Produit,
    Supplement,
)
from .serializers import (
    AccompagnementSerializer,
    AvisSerializer,
    CommandeSerializer,
    LignePanierSerializer,
    MenuSerializer,
    ProduitSerializer,
    PromotionSerializer,
    SupplementSerializer,
)
from .services import BoutiqueService, normalize_supplements, resolve_or_create_panier


def _identity_from_request(request):
    uid = str(request.user.id) if getattr(request.user, "is_authenticated", False) else None
    visitor = request.headers.get("X-Visitor-Token")
    return uid, visitor


class MenusView(APIView):
    def get_permissions(self):
        return [require_roles("ADMIN")()] if self.request.method == "POST" else [AllowAny()]

    def get(self, request):
        qs = Menu.objects.filter(statut="ACTIF").prefetch_related("accompagnements__accompagnement", "supplements__supplement")
        return paginate_queryset_response(qs, request, MenuSerializer)

    @transaction.atomic
    def post(self, request):
        nom = str(request.data.get("nom", "")).strip()
        if not nom:
            raise UnprocessableProblem("Nom du menu requis.")
        if Menu.objects.filter(nom__iexact=nom).exists():
            raise ConflictProblem("Un menu portant ce nom existe déjà.")
        categorie = str(request.data.get("categorie", "PLAT_CUISINE")).upper()
        if categorie not in ("FEUILLES_CONDITIONNEES", "PLAT_CUISINE", "OKOK"):
            raise UnprocessableProblem("Catégorie invalide (FEUILLES_CONDITIONNEES, PLAT_CUISINE ou OKOK).")

        accomp_ids = request.data.get("accompagnements", []) or []
        supp_ids = request.data.get("supplements", []) or []
        if categorie == "PLAT_CUISINE" and not accomp_ids:
            raise UnprocessableProblem("Un menu plat cuisiné requiert au moins un accompagnement (UC-11 5d).")

        menu = Menu.objects.create(
            nom=nom,
            categorie=categorie,
            description=request.data.get("description", ""),
            image_url=request.data.get("imageUrl", ""),
        )
        for aid in accomp_ids:
            a_uuid = require_uuid(aid, "accompagnements")
            acc = Accompagnement.objects.filter(id_accompagnement=a_uuid, actif=True).first()
            if not acc:
                raise NotFoundProblem(f"Accompagnement {a_uuid} introuvable.")
            MenuAccompagnement.objects.get_or_create(menu=menu, accompagnement=acc)
        for sid in supp_ids:
            s_uuid = require_uuid(sid, "supplements")
            supp = Supplement.objects.filter(id_supplement=s_uuid).first()
            if not supp:
                raise NotFoundProblem(f"Supplément {s_uuid} introuvable.")
            MenuSupplement.objects.get_or_create(menu=menu, supplement=supp)
        return Response(MenuSerializer(menu).data, status=status.HTTP_201_CREATED)


class MenuOptionsView(APIView):
    def get_permissions(self):
        return [require_roles("ADMIN")()] if self.request.method == "POST" else [AllowAny()]

    def get(self, _request):
        return Response(
            {
                "accompagnements": AccompagnementSerializer(Accompagnement.objects.filter(actif=True), many=True).data,
                "supplements": SupplementSerializer(Supplement.objects.all(), many=True).data,
            },
            status=status.HTTP_200_OK,
        )

    def post(self, request):
        kind = str(request.data.get("type", "")).upper()
        nom = str(request.data.get("nom", "")).strip()
        if not nom:
            raise UnprocessableProblem("Nom requis.")
        if kind == "ACCOMPAGNEMENT":
            poids = require_int(request.data.get("poidsNetG", 150), "poidsNetG", min_val=1)
            obj = Accompagnement.objects.create(nom=nom, poids_net_g=poids)
            return Response(AccompagnementSerializer(obj).data, status=status.HTTP_201_CREATED)
        if kind == "SUPPLEMENT":
            prix = require_decimal(request.data.get("prixFcfa"), "prixFcfa", allow_zero=False)
            qte_max = require_int(request.data.get("qteMaxParPlat", 3), "qteMaxParPlat", min_val=1)
            obj = Supplement.objects.create(
                nom=nom,
                unite=str(request.data.get("unite", "portion")),
                prix_fcfa=prix,
                qte_max_par_plat=qte_max,
            )
            return Response(SupplementSerializer(obj).data, status=status.HTTP_201_CREATED)
        raise UnprocessableProblem("Champ 'type' requis (ACCOMPAGNEMENT ou SUPPLEMENT).")


class ProduitsListCreateView(APIView):
    def get_permissions(self):
        return [require_roles("FOURNISSEUR", "ADMIN")()] if self.request.method == "POST" else [AllowAny()]

    def get(self, request):
        qs = Produit.objects.select_related("menu").exclude(statut_publication__in=("SUPPRIME", "RETIRE"))
        cat = request.query_params.get("categorie")
        if cat:
            qs = qs.filter(menu__categorie__iexact=cat)
        if request.query_params.get("disponible", "").lower() == "true":
            qs = qs.filter(stock_disponible__gt=0, statut_publication="PUBLIE")
        return paginate_queryset_response(qs, request, ProduitSerializer)

    def post(self, request):
        menu_id = require_uuid(request.data.get("idMenu"), "idMenu")
        menu = Menu.objects.filter(id_menu=menu_id, statut="ACTIF").first()
        if not menu:
            raise NotFoundProblem("Menu parent introuvable.")

        fournisseur, _ = Fournisseur.objects.get_or_create(
            id_utilisateur_ref=request.user.id,
            defaults={"nom_etablissement": "Fournisseur OkokTinent", "telephone": "+237600000000"},
        )
        prix = require_decimal(request.data.get("prixFcfa"), "prixFcfa", allow_zero=False)
        poids = require_int(request.data.get("poidsNetG"), "poidsNetG", min_val=1)
        stock = require_int(request.data.get("stockDisponible", 0), "stockDisponible", min_val=0)
        seuil = require_int(request.data.get("stockSeuilCritique", 5), "stockSeuilCritique", min_val=0)
        nom = str(request.data.get("nom") or menu.nom).strip()
        if not nom:
            raise UnprocessableProblem("Nom du produit requis.")
        if Produit.objects.filter(fournisseur=fournisseur, nom__iexact=nom).exclude(statut_publication__in=("SUPPRIME", "RETIRE")).exists():
            raise ConflictProblem("Vous possédez déjà un produit actif avec ce nom (UC-09 5e).")

        statut_pub = "PUBLIE" if stock > 0 else "INDISPONIBLE"
        prod = Produit.objects.create(
            menu=menu,
            fournisseur=fournisseur,
            nom=nom,
            prix_fcfa=prix,
            poids_net_g=poids,
            unite_vente=str(request.data.get("uniteVente", "PLAT")),
            composition=str(request.data.get("composition", "")),
            allergenes=str(request.data.get("allergenes", "")),
            stock_disponible=stock,
            stock_seuil_critique=seuil,
            statut_publication=statut_pub,
        )
        return Response(ProduitSerializer(prod).data, status=status.HTTP_201_CREATED)


class ProduitDetailView(APIView):
    permission_classes = [require_roles("FOURNISSEUR", "ADMIN")]

    def _get_owned_product(self, id_produit: str, request, *, lock: bool = False) -> Produit:
        qs = Produit.objects.select_related("fournisseur", "menu").filter(id_produit=id_produit).exclude(statut_publication__in=("SUPPRIME", "RETIRE"))
        if lock:
            qs = qs.select_for_update()
        prod = qs.first()
        if not prod:
            raise NotFoundProblem("Produit introuvable.")
        if request.user.role.upper() != "ADMIN" and str(prod.fournisseur.id_utilisateur_ref) != str(request.user.id):
            raise ForbiddenProblem("Ce produit appartient à un autre fournisseur.")
        return prod

    @transaction.atomic
    def patch(self, request, id_produit: str):
        prod = self._get_owned_product(str(id_produit), request, lock=True)
        client_version = request.data.get("version")
        if client_version is not None:
            parsed_ver = require_int(client_version, "version", min_val=1)
            if parsed_ver != prod.version:
                raise ConflictProblem("Modification concurrente détectée sur le produit.")

        if "prixFcfa" in request.data:
            prod.prix_fcfa = require_decimal(request.data["prixFcfa"], "prixFcfa", allow_zero=False)
        if "poidsNetG" in request.data:
            prod.poids_net_g = require_int(request.data["poidsNetG"], "poidsNetG", min_val=1)
        if "stockDisponible" in request.data:
            prod.stock_disponible = require_int(request.data["stockDisponible"], "stockDisponible", min_val=0)
            if prod.stock_disponible == 0:
                prod.statut_publication = "INDISPONIBLE"
        if "stockSeuilCritique" in request.data:
            prod.stock_seuil_critique = require_int(request.data["stockSeuilCritique"], "stockSeuilCritique", min_val=0)
        if "nom" in request.data:
            prod.nom = str(request.data["nom"]).strip() or prod.nom
        if "composition" in request.data:
            prod.composition = str(request.data["composition"])
        if "allergenes" in request.data:
            prod.allergenes = str(request.data["allergenes"])
        if "uniteVente" in request.data:
            prod.unite_vente = str(request.data["uniteVente"])
        if "statutPublication" in request.data:
            st = str(request.data["statutPublication"]).upper()
            if st not in ("BROUILLON", "PUBLIE", "INDISPONIBLE", "RETIRE", "SUPPRIME"):
                raise UnprocessableProblem("statutPublication invalide.")
            prod.statut_publication = st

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
        prod = self._get_owned_product(str(id_produit), request, lock=True)
        LignePanier.objects.filter(produit=prod).delete()
        prod.statut_publication = "RETIRE"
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
        prod_ids = request.data.get("produits", []) or []
        menu_ids = request.data.get("menus", []) or []
        if (prod_ids and menu_ids) or (not prod_ids and not menu_ids):
            raise UnprocessableProblem("Une promotion cible des produits OU des menus (EF-12).")

        nom = str(request.data.get("nom", "")).strip()
        if not nom:
            raise UnprocessableProblem("Nom de l'offre promotionnelle requis.")
        type_red = str(request.data.get("typeReduction", "")).upper()
        if type_red not in ("POURCENTAGE", "MONTANT_FIXE"):
            raise UnprocessableProblem("typeReduction invalide (POURCENTAGE ou MONTANT_FIXE).")
        valeur = require_decimal(request.data.get("valeur"), "valeur", allow_zero=False)
        if type_red == "POURCENTAGE" and valeur > 100:
            raise UnprocessableProblem("Le pourcentage de réduction doit être <= 100.")

        dt_debut = parse_datetime(str(request.data.get("dateDebut", "")))
        dt_fin = parse_datetime(str(request.data.get("dateFin", "")))
        if not dt_debut or not dt_fin or dt_fin <= dt_debut:
            raise UnprocessableProblem("Plage dateDebut/dateFin invalide (dateFin > dateDebut requis).")
        if timezone.is_naive(dt_debut):
            dt_debut = timezone.make_aware(dt_debut)
        if timezone.is_naive(dt_fin):
            dt_fin = timezone.make_aware(dt_fin)

        statut_initial = "PROGRAMMEE" if dt_debut > timezone.now() else "ACTIVE"
        offre = OffrePromotionnelle.objects.create(
            nom=nom,
            type_reduction=type_red,
            valeur=valeur,
            date_debut=dt_debut,
            date_fin=dt_fin,
            statut=statut_initial,
        )
        for pid in prod_ids:
            p_uuid = require_uuid(pid, "produits")
            p = Produit.objects.filter(id_produit=p_uuid).exclude(statut_publication__in=("SUPPRIME", "RETIRE")).first()
            if not p:
                raise NotFoundProblem(f"Produit {p_uuid} introuvable ou retiré.")
            OffreProduit.objects.create(offre=offre, produit=p)
        for mid in menu_ids:
            m_uuid = require_uuid(mid, "menus")
            m = Menu.objects.filter(id_menu=m_uuid, statut="ACTIF").first()
            if not m:
                raise NotFoundProblem(f"Menu {m_uuid} introuvable.")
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
        lignes = panier.lignes.select_related("produit", "accompagnement").all()
        return Response({
            "id_panier": str(panier.id_panier),
            "jeton_visiteur": str(panier.jeton_visiteur),
            "lignes": LignePanierSerializer(lignes, many=True).data,
        })

    @transaction.atomic
    def post(self, request):
        uid, visitor = _identity_from_request(request)
        panier_base = resolve_or_create_panier(uid, visitor)
        panier = Panier.objects.select_for_update().get(id_panier=panier_base.id_panier)
        prod_uuid = require_uuid(request.data.get("idProduit"), "idProduit")
        qte = require_int(request.data.get("quantite", 1), "quantite", min_val=1)
        prod = Produit.objects.select_related("menu").filter(id_produit=prod_uuid, statut_publication="PUBLIE").first()
        if not prod or prod.stock_disponible < qte:
            raise ConflictProblem("Produit indisponible ou stock insuffisant.")

        acc_obj = None
        if raw_acc := request.data.get("idAccomp"):
            acc_uuid = require_uuid(raw_acc, "idAccomp")
            link = MenuAccompagnement.objects.select_related("accompagnement").filter(
                menu=prod.menu, accompagnement_id=acc_uuid, accompagnement__actif=True
            ).first()
            if not link:
                raise UnprocessableProblem("Accompagnement invalide pour ce menu.")
            acc_obj = link.accompagnement

        menu_supps = {
            str(ms.supplement_id): ms.supplement
            for ms in MenuSupplement.objects.select_related("supplement").filter(menu=prod.menu)
        }
        norm_supps = normalize_supplements(request.data.get("supplements", []), menu_supps)

        lp = None
        for candidate in LignePanier.objects.filter(panier=panier, produit=prod, accompagnement=acc_obj):
            if (candidate.supplements_json or []) == norm_supps:
                lp = candidate
                break

        if lp:
            if lp.quantite + qte > prod.stock_disponible:
                raise ConflictProblem("Quantité cumulée supérieure au stock disponible.")
            lp.quantite += qte
            lp.save(update_fields=["quantite"])
        else:
            LignePanier.objects.create(
                panier=panier,
                produit=prod,
                accompagnement=acc_obj,
                quantite=qte,
                supplements_json=norm_supps,
            )

        lignes = panier.lignes.select_related("produit", "accompagnement").all()
        return Response({
            "id_panier": str(panier.id_panier),
            "jeton_visiteur": str(panier.jeton_visiteur),
            "lignes": LignePanierSerializer(lignes, many=True).data,
        })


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
        qs = Commande.objects.prefetch_related("lignes__supplements", "historiques").all()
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
        canal = str(request.data.get("canalVente", "EN_LIGNE")).upper()
        role = getattr(request.user, "role", "").upper() if getattr(request.user, "is_authenticated", False) else ""
        if canal == "VENTE_DIRECTE" and role not in ("FOURNISSEUR", "ADMIN"):
            raise ForbiddenProblem("Seul un fournisseur ou administrateur peut enregistrer une VENTE_DIRECTE.")

        frais = require_int(request.data.get("fraisLivraisonFcfa", 0), "fraisLivraisonFcfa", min_val=0)
        cmd = BoutiqueService.create_order(
            user_id=uid,
            jeton_visiteur=visitor,
            idemp_key=str(idemp_key),
            mode_remise=str(request.data.get("modeRemise", "LIVRAISON")),
            id_creneau_ref=str(request.data.get("idCreneau", "")),
            id_zone_ref=request.data.get("idZone"),
            nom_visiteur=str(request.data.get("nomVisiteur", "")),
            tel_visiteur=str(request.data.get("telVisiteur", "")),
            frais_livraison_fcfa=frais,
            canal_vente=canal,
            correlation_id=getattr(request, "correlation_id", ""),
        )
        return Response(CommandeSerializer(cmd).data, status=status.HTTP_201_CREATED)


class CommandeDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, id_commande: str):
        cmd = Commande.objects.prefetch_related("lignes__supplements", "historiques").filter(id_commande=id_commande).first()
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
        role = request.user.role.upper()
        if role != "ADMIN" and str(cmd.id_client_ref) != str(request.user.id):
            raise ForbiddenProblem("Accès refusé.")
        updated = BoutiqueService.cancel_order(
            id_commande=str(id_commande),
            motif=str(request.data.get("motifAnnulation", "")),
            actor_id=request.user.id,
            actor_role=role,
            correlation_id=getattr(request, "correlation_id", ""),
        )
        return Response(CommandeSerializer(updated).data, status=status.HTTP_200_OK)


class CommandePreparationView(APIView):
    permission_classes = [require_roles("FOURNISSEUR", "ADMIN")]

    @transaction.atomic
    def patch(self, request, id_commande: str):
        cmd = Commande.objects.select_for_update().filter(id_commande=id_commande).first()
        if not cmd:
            raise NotFoundProblem("Commande introuvable.")
        if request.user.role.upper() == "FOURNISSEUR":
            owns_item = cmd.lignes.filter(produit__fournisseur__id_utilisateur_ref=request.user.id).exists()
            if not owns_item:
                raise ForbiddenProblem("Cette commande ne contient aucun de vos produits.")

        new_st = str(request.data.get("statut", "")).upper()
        if new_st not in ("EN_PREPARATION", "PRETE"):
            raise UnprocessableProblem("Statut de préparation invalide.")
        ancien = cmd.statut_commande
        valid_transitions = {
            "CONFIRMEE": {"EN_PREPARATION", "PRETE"},
            "EN_PREPARATION": {"PRETE"},
        }
        if new_st not in valid_transitions.get(ancien, set()):
            raise ConflictProblem(f"Transition impossible de {ancien} vers {new_st}.")

        cmd.statut_commande = new_st
        cmd.save(update_fields=["statut_commande"])
        HistoriqueStatutCommande.objects.create(commande=cmd, ancien_statut=ancien, nouveau_statut=new_st, auteur_ref=request.user.id)

        if new_st == "PRETE" and cmd.mode_remise == "LIVRAISON":
            liv_code, _ = call_internal_service(
                f"{settings.LIVRAISON_INTERNAL_URL}/livraisons",
                method="POST",
                payload={
                    "idCommande": str(cmd.id_commande),
                    "referenceCommande": cmd.reference,
                    "idClientRef": str(cmd.id_client_ref) if cmd.id_client_ref else None,
                    "idCreneauRef": str(cmd.id_creneau_ref),
                    "idZoneRef": str(cmd.id_zone_ref),
                    "fraisLivraison": str(cmd.frais_livraison),
                    "nomDestinataire": cmd.nom_visiteur or "Client",
                    "telDestinataire": cmd.tel_visiteur or "",
                },
                correlation_id=getattr(request, "correlation_id", ""),
            )
            if liv_code not in (200, 201):
                EvenementOutbox.objects.create(
                    type_evenement="LIVRAISON_A_CREER",
                    charge_json={"id_commande": str(cmd.id_commande)},
                    nb_tentatives=1,
                    prochaine_tentative=timezone.now() + timezone.timedelta(seconds=60),
                )
        return Response(CommandeSerializer(cmd).data, status=status.HTTP_200_OK)


class ProduitAvisView(APIView):
    def get_permissions(self):
        return [require_roles("ADMIN")()] if self.request.method == "DELETE" else [require_roles("CLIENT")()]

    def post(self, request, id_produit: str):
        note = require_int(request.data.get("note"), "note", min_val=1, max_val=5)
        id_cmd = require_uuid(request.data.get("idCommande"), "idCommande")
        cmd = Commande.objects.filter(
            id_commande=id_cmd,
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
                commentaire=str(request.data.get("commentaire", "")),
            )
        except IntegrityError as exc:
            raise ConflictProblem("Vous avez déjà déposé un avis pour ce produit sur cette commande.") from exc
        return Response(AvisSerializer(avis).data, status=status.HTTP_201_CREATED)

    def delete(self, request, id_produit: str):
        id_avis = require_uuid(request.data.get("idAvis") or request.query_params.get("idAvis"), "idAvis")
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
        cmd, _ = BoutiqueService.confirm_payment(
            id_commande=str(id_commande),
            ref_tx=str(request.data.get("refTx", "")),
        )
        return Response({"ok": True, "statut": cmd.statut_commande}, status=status.HTTP_200_OK)


class InternalCommandeStatusView(APIView):
    authentication_classes = []
    permission_classes = [IsInternalService]

    @transaction.atomic
    def post(self, request, id_commande: str):
        cmd = Commande.objects.select_for_update().filter(id_commande=id_commande).first()
        if not cmd:
            raise NotFoundProblem("Commande introuvable.")
        new_st = str(request.data.get("statut", "")).upper()
        if new_st not in ("EN_LIVRAISON", "LIVREE", "ECHEC_LIVRAISON"):
            raise ConflictProblem("Statut interne invalide.")
        ancien = cmd.statut_commande
        if ancien in ("EN_ATTENTE_PAIEMENT", "ANNULEE", "EXPIREE", "LIVREE"):
            raise ConflictProblem(f"Transition interne refusée depuis {ancien}.")
        cmd.statut_commande = new_st
        cmd.save(update_fields=["statut_commande"])
        HistoriqueStatutCommande.objects.create(commande=cmd, ancien_statut=ancien, nouveau_statut=new_st)
        return Response({"ok": True, "statut": new_st}, status=status.HTTP_200_OK)


class InternalCommandePaymentInfoView(APIView):
    authentication_classes = []
    permission_classes = [IsInternalService]

    def get(self, _request, id_commande: str):
        cmd = Commande.objects.filter(id_commande=id_commande).first()
        if not cmd:
            raise NotFoundProblem("Commande introuvable.")
        return Response(
            {
                "idCommande": str(cmd.id_commande),
                "idClientRef": str(cmd.id_client_ref) if cmd.id_client_ref else None,
                "montantTotal": str(cmd.montant_total),
                "statutCommande": cmd.statut_commande,
                "expireReservationA": cmd.expire_reservation_a.isoformat(),
            },
            status=status.HTTP_200_OK,
        )


class InternalClientActiveOrdersView(APIView):
    authentication_classes = []
    permission_classes = [IsInternalService]

    def get(self, _request, id_client: str):
        has_active = Commande.objects.filter(
            id_client_ref=id_client,
            statut_commande__in=("EN_ATTENTE_PAIEMENT", "CONFIRMEE", "EN_PREPARATION", "PRETE", "EN_LIVRAISON"),
        ).exists()
        return Response({"hasActiveOrders": has_active}, status=status.HTTP_200_OK)


class InternalFournisseurProvisionView(APIView):
    authentication_classes = []
    permission_classes = [IsInternalService]

    def post(self, request):
        uid = require_uuid(request.data.get("idUtilisateur"), "idUtilisateur")
        f, created = Fournisseur.objects.update_or_create(
            id_utilisateur_ref=uid,
            defaults={
                "nom_etablissement": str(request.data.get("nomEtablissement", "Fournisseur OkokTinent")),
                "telephone": str(request.data.get("telephone", "+237600000000")),
                "adresse": str(request.data.get("adresse", "")),
                "nom_responsable": str(request.data.get("nomResponsable", "")),
                "statut": "ACTIF",
            },
        )
        return Response({"id_fournisseur": str(f.id_fournisseur)}, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)
