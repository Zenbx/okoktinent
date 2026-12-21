"""Integration avec le microservice IA (cellule IA, contrat OpenAPI okok-ia 1.0.0).

Trois flux, tous sans donnee personnelle (ADR-005) :
1. Boutique -> IA, synchrone : proxy POST /api/v1/ia/recommendations (delai 1,5 s, cache 120 s,
   repli liste vide : une panne de l'IA ne bloque jamais la boutique).
2. IA -> Boutique : GET /api/v1/ia/catalogue, resume du catalogue en snake_case (jeton IA_CATALOGUE_TOKEN).
3. Boutique -> IA, asynchrone : evenements VENTE_PAYEE, ANNULATION, INCIDENT, AVIS_PUBLIE, AVIS_MODERE,
   ecrits dans l'outbox puis envoyes par lots par le scheduler (POST /api/v1/ia/evenements).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import urllib.error
import urllib.request
import uuid
from datetime import timedelta
from typing import Any

from django.conf import settings
from django.db import transaction
from django.db.models import Avg, Count
from django.utils import timezone
from okok_common.events import call_internal_service

from .models import Accompagnement, Avis, Commande, EvenementOutbox, LigneCommande, Menu, Produit, Supplement

logger = logging.getLogger("okok.boutique.ia")

OUTBOX_IA_EVENEMENT = "IA_EVENEMENT"
REPLI_RECO = {"items": [], "strategie": "defaut"}
CONTEXTES = ("product", "cart", "home", "chat")
# Champs du contrat Requete transmis tels quels ; tout autre champ est ignore.
CHAMPS_REQUETE = ("contexte", "idProduit", "panier", "preferences", "allergenes", "creneau", "langue", "limite")
STATUTS_PAYES = ("CONFIRMEE", "EN_PREPARATION", "PRETE", "EN_LIVRAISON", "LIVREE")
_NS_EVT = uuid.UUID("6f1c2a52-6a0e-4c55-9a35-0b6f2f8a1e01")


def ia_events_enabled() -> bool:
    return bool(settings.AI_SERVICE_TOKEN)


# --------------------------------------------------------------------------- HTTP

def _post_json(url: str, body: Any, *, token: str = "", correlation_id: str = "", timeout: float) -> tuple[int, Any]:
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if correlation_id:
        headers["X-Correlation-ID"] = correlation_id
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as err:
        return err.code, {}
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return 0, {}


# --------------------------------------------------------------------------- 1. Recommandations

def _cache():
    return getattr(settings, "OKOK_REDIS_CACHE", None)


def build_ia_request(data: dict[str, Any]) -> dict[str, Any]:
    """Ne garde que les champs du contrat (aucune donnee personnelle ne part vers l'IA)."""
    return {k: data[k] for k in CHAMPS_REQUETE if k in data and data[k] not in (None, "")}


def client_history(id_client: str) -> list[dict[str, Any]]:
    """Historique d'un client par recette (menu) : commandes payees et notes donnees, sans identifiant."""
    achats = (
        LigneCommande.objects.filter(commande__id_client_ref=id_client, commande__statut_commande__in=STATUTS_PAYES)
        .values("produit__menu_id")
        .annotate(nb=Count("commande", distinct=True))
    )
    notes: dict[str, list[int]] = {}
    for menu_id, note in Avis.objects.filter(id_client_ref=id_client).values_list("produit__menu_id", "note"):
        notes.setdefault(str(menu_id), []).append(int(note))
    historique = {str(a["produit__menu_id"]): {"idMenu": str(a["produit__menu_id"]), "nbAchats": a["nb"]} for a in achats}
    for menu_id, liste in notes.items():
        historique.setdefault(menu_id, {"idMenu": menu_id, "nbAchats": 0})["notes"] = liste[:50]
    return list(historique.values())[:200]


def _keep_known_items(reponse: dict[str, Any]) -> dict[str, Any]:
    """Ecarte les suggestions qui ne correspondent a rien de vendable dans notre catalogue."""
    items = reponse.get("items") if isinstance(reponse, dict) else None
    if not isinstance(items, list):
        return dict(REPLI_RECO)
    ids = {"produit": set(), "accompagnement": set(), "supplement": set()}
    for it in items:
        if isinstance(it, dict) and it.get("type") in ids:
            ids[it["type"]].add(str(it.get("idProduit")))

    def _valid(values):
        out = set()
        for v in values:
            try:
                out.add(str(uuid.UUID(v)))
            except (ValueError, TypeError):
                pass
        return out

    connus = {
        "produit": {str(i) for i in Produit.objects.filter(id_produit__in=_valid(ids["produit"]), statut_publication="PUBLIE").values_list("id_produit", flat=True)},
        "accompagnement": {str(i) for i in Accompagnement.objects.filter(id_accompagnement__in=_valid(ids["accompagnement"]), actif=True).values_list("id_accompagnement", flat=True)},
        "supplement": {str(i) for i in Supplement.objects.filter(id_supplement__in=_valid(ids["supplement"])).values_list("id_supplement", flat=True)},
    }
    gardes = [
        {k: it[k] for k in ("idProduit", "type", "score", "motif") if k in it}
        for it in items
        if isinstance(it, dict) and str(it.get("idProduit")) in connus.get(it.get("type"), set())
    ]
    return {"items": gardes, "strategie": reponse.get("strategie", "defaut") if gardes else "defaut"}


def get_recommendations(data: dict[str, Any], *, id_client: str | None = None, correlation_id: str = "") -> dict[str, Any]:
    payload = build_ia_request(data)
    historique = client_history(id_client) if id_client and settings.AI_SERVICE_TOKEN else []
    if historique:
        payload["historique"] = historique

    cache_key = None
    cache = _cache()
    if not historique and cache is not None:  # une reponse personnalisee n'est jamais partagee en cache
        cache_key = "ia:reco:" + hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
        try:
            hit = cache.get(cache_key)
            if hit:
                return json.loads(hit)
        except Exception:
            cache_key = None

    code, body = _post_json(
        f"{settings.OKOK_IA_BASE_URL}/api/v1/ia/recommendations",
        payload,
        token=settings.AI_SERVICE_TOKEN if historique else "",
        correlation_id=correlation_id,
        timeout=settings.IA_TIMEOUT_SEC,
    )
    if code != 200:
        if code:
            logger.warning("IA recommandations : HTTP %s, repli liste vide.", code)
        return dict(REPLI_RECO)
    reponse = _keep_known_items(body)
    if cache_key:
        try:
            cache.setex(cache_key, 120, json.dumps(reponse))
        except Exception:
            pass
    return reponse


# --------------------------------------------------------------------------- 2. Catalogue pour l'IA

def catalogue_snapshot() -> dict[str, Any]:
    """Resume du catalogue en snake_case, sans donnee personnelle (pas de fournisseur nominatif)."""
    produits = [
        {
            "id_produit": str(p.id_produit),
            "id_menu": str(p.menu_id),
            "nom": p.nom,
            "categorie": p.menu.categorie,
            "prix_fcfa": int(p.prix_fcfa),
            "poids_net_g": p.poids_net_g,
            "unite_vente": p.unite_vente,
            "composition": p.composition,
            "allergenes": [a.strip() for a in p.allergenes.split(",") if a.strip()],
            "stock_disponible": p.stock_disponible,
            "stock_reserve": p.stock_reserve,
            "statut_publication": p.statut_publication,
        }
        for p in Produit.objects.select_related("menu").order_by("nom")[:1000]
    ]
    menus = [
        {
            "id_menu": str(m.id_menu),
            "nom": m.nom,
            "categorie": m.categorie,
            "statut": m.statut,
            "accompagnements_autorises": sorted(str(a.accompagnement_id) for a in m.menu_accompagnements.all()),
            "supplements_autorises": sorted(str(s.supplement_id) for s in m.menu_supplements.all()),
        }
        for m in Menu.objects.prefetch_related("menu_accompagnements", "menu_supplements").order_by("nom")
    ]
    notes = {
        str(r["produit_id"]): r
        for r in Avis.objects.filter(statut_moderation="APPROUVE").values("produit_id").annotate(moyenne=Avg("note"), nb=Count("id_avis"))
    }
    for p in produits:
        r = notes.get(p["id_produit"])
        p["note_moyenne"] = round(float(r["moyenne"]), 2) if r else None
        p["nb_avis"] = r["nb"] if r else 0
    return {
        "genere_a": timezone.now().isoformat(),
        "devise": "XAF",
        "produits": produits,
        "menus": menus,
        "accompagnements": [
            {"id_accompagnement": str(a.id_accompagnement), "nom": a.nom, "poids_net_g": a.poids_net_g, "actif": a.actif}
            for a in Accompagnement.objects.order_by("nom")
        ],
        "supplements": [
            {"id_supplement": str(s.id_supplement), "nom": s.nom, "unite": s.unite, "prix_fcfa": int(s.prix_fcfa), "qte_max_par_plat": s.qte_max_par_plat}
            for s in Supplement.objects.order_by("nom")
        ],
    }


def catalogue_token_ok(auth_header: str) -> bool:
    expected = settings.IA_CATALOGUE_TOKEN
    if not expected or not auth_header.startswith("Bearer "):
        return False
    return hmac.compare_digest(auth_header[7:].strip().encode(), expected.encode())


# --------------------------------------------------------------------------- 3. Evenements vers l'IA

def anonymous_order_id(id_commande: Any) -> str:
    """Empreinte stable d'une commande, sans lien calculable avec elle ni avec le client."""
    return hmac.new(settings.SECRET_KEY.encode(), f"ia-commande:{id_commande}".encode(), hashlib.sha256).hexdigest()[:40]


def _event(type_evenement: str, cle: str, **champs: Any) -> dict[str, Any]:
    return {
        "idEvenement": str(uuid.uuid5(_NS_EVT, f"{type_evenement}:{cle}")),
        "typeEvenement": type_evenement,
        "horodatage": timezone.now().isoformat(),
        **champs,
    }


def _queue(event: dict[str, Any]) -> None:
    if not ia_events_enabled():
        return
    EvenementOutbox.objects.create(
        type_evenement=OUTBOX_IA_EVENEMENT, charge_json=event, nb_tentatives=0, prochaine_tentative=timezone.now()
    )


def _lignes(cmd: Commande) -> list[dict[str, Any]]:
    lignes = []
    for lc in cmd.lignes.prefetch_related("supplements").all():
        ligne: dict[str, Any] = {"idProduit": str(lc.produit_id), "quantite": max(1, min(99, lc.quantite))}
        if lc.accompagnement_id:
            ligne["idAccompagnement"] = str(lc.accompagnement_id)
        supps = [{"idSupplement": str(s.supplement_id), "quantite": max(1, min(99, s.quantite))} for s in lc.supplements.all()]
        if supps:
            ligne["supplements"] = supps
        lignes.append(ligne)
    return lignes


# Cle interne : identifiant du creneau, remplace par "creneau" (ex. jeudi-12h) au moment de l'envoi, jamais transmise.
_CLE_CRENEAU = "_idCreneauRef"


def queue_sale(cmd: Commande) -> None:
    evt = _event("VENTE_PAYEE", str(cmd.id_commande), idCommandeAnonyme=anonymous_order_id(cmd.id_commande), canal=cmd.canal_vente if cmd.canal_vente in ("EN_LIGNE", "VENTE_DIRECTE") else "EN_LIGNE", lignes=_lignes(cmd))
    if cmd.id_creneau_ref:
        evt[_CLE_CRENEAU] = str(cmd.id_creneau_ref)
    _queue(evt)


def _creneau_label(id_creneau: str, cache: dict[str, str | None]) -> str | None:
    """Libelle du creneau fourni par Livraison ; None si inconnu ou injoignable (le champ est alors omis)."""
    if id_creneau not in cache:
        code, body = call_internal_service(f"{settings.LIVRAISON_INTERNAL_URL}/creneaux/{id_creneau}", method="GET", timeout_sec=2.0)
        label = body.get("libelleIa") if code == 200 and isinstance(body, dict) else None
        cache[id_creneau] = label if isinstance(label, str) and label else None
        if cache[id_creneau] is None:
            logger.info("IA evenements : creneau %s sans libelle (HTTP %s), champ omis.", id_creneau, code)
    return cache[id_creneau]


def _payload(rows: list[EvenementOutbox]) -> list[dict[str, Any]]:
    """Evenements prets a envoyer : creneau resolu, cles internes retirees."""
    cache: dict[str, str | None] = {}
    out = []
    for r in rows:
        evt = dict(r.charge_json)
        id_creneau = evt.pop(_CLE_CRENEAU, None)
        if id_creneau and "creneau" not in evt:
            label = _creneau_label(str(id_creneau), cache)
            if label:
                evt["creneau"] = label
        out.append(evt)
    return out


def queue_cancellation(cmd: Commande) -> None:
    _queue(_event("ANNULATION", str(cmd.id_commande), idCommandeAnonyme=anonymous_order_id(cmd.id_commande)))


def queue_incident(cmd: Commande) -> None:
    _queue(_event("INCIDENT", str(cmd.id_commande), idCommandeAnonyme=anonymous_order_id(cmd.id_commande)))


def queue_review(avis: Avis) -> None:
    _queue(
        _event(
            "AVIS_PUBLIE",
            str(avis.id_avis),
            idCommandeAnonyme=anonymous_order_id(avis.commande_id),
            idAvis=str(avis.id_avis),
            idProduit=str(avis.produit_id),
            note=int(avis.note),
            achatVerifie=bool(avis.achat_verifie),
        )
    )


def queue_review_removed(id_avis: Any) -> None:
    _queue(_event("AVIS_MODERE", f"{id_avis}:SUPPRIME", idAvis=str(id_avis), statutModeration="SUPPRIME"))


def push_ia_events(limit: int = 500) -> int:
    """Envoie par lot les evenements IA en attente. Renvoie le nombre d'evenements transmis."""
    if not ia_events_enabled():
        return 0
    now = timezone.now()
    with transaction.atomic():
        rows = list(
            EvenementOutbox.objects.select_for_update(skip_locked=True)
            .filter(type_evenement=OUTBOX_IA_EVENEMENT, statut_publication="EN_ATTENTE", prochaine_tentative__lte=now)
            .order_by("date_creation")[:limit]
        )
        if not rows:
            return 0
        code, body = _post_json(
            f"{settings.OKOK_IA_BASE_URL}/api/v1/ia/evenements",
            _payload(rows),
            token=settings.AI_SERVICE_TOKEN,
            timeout=10,
        )
        if code == 200:
            if isinstance(body, dict) and body.get("rejetes"):
                logger.warning("IA evenements : %s rejete(s) sur %s : %s", body.get("rejetes"), len(rows), body.get("erreurs"))
            EvenementOutbox.objects.filter(pk__in=[r.pk for r in rows]).update(statut_publication="PUBLIE", publie_a=timezone.now())
            return len(rows)
        if code == 422:
            # Lot entierement invalide : rejouer ne changera rien.
            logger.error("IA evenements : lot de %s refuse (422) : %s", len(rows), body)
            EvenementOutbox.objects.filter(pk__in=[r.pk for r in rows]).update(statut_publication="ECHEC")
            return 0
        # Panne, delai ou jeton refuse (401) : nouvel essai, delai double, plafond 1 h, abandon apres 10 essais.
        logger.warning("IA evenements : HTTP %s, %s evenement(s) remis a plus tard.", code or "injoignable", len(rows))
        for r in rows:
            r.nb_tentatives += 1
            if r.nb_tentatives >= 10:
                r.statut_publication = "ECHEC"
            else:
                r.prochaine_tentative = now + timedelta(seconds=min(60 * 2 ** (r.nb_tentatives - 1), 3600))
            r.save(update_fields=["nb_tentatives", "statut_publication", "prochaine_tentative"])
        return 0
