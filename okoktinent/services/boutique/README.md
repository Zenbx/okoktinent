# API Microservice `boutique` — Catalogue, Promotions, Panier, Commandes & Avis

- **Base URL via Nginx Gateway** : `/api/v1` (`http://localhost:8080/api/v1`)
- **Format d'erreur standard** : RFC 7807 (`Content-Type: application/problem+json`)
- **Pagination** : `?cursor=<opaque>&limit=20` (max `100`)
- **Sécurité** : les routes `/internal/*` sont strictement bloquées (`403`) par Nginx et réservées aux appels inter-services.

---

## 1. Tableau récapitulatif des endpoints

### Catalogue, Options & Promotions
| Méthode | Chemin | Accès / Rôles | Description | Codes HTTP |
|---|---|---|---|---|
| `GET` | `/api/v1/menus` | Public | Lister les menus actifs (avec accompagnements & suppléments liés) | `200` |
| `POST` | `/api/v1/menus` | `ADMIN` | Créer un menu (`PLAT_CUISINE` requiert ≥ 1 accompagnement) | `201`, `403`, `404`, `409`, `422` |
| `GET` | `/api/v1/menus/options` | Public | Lister tous les accompagnements actifs et suppléments autorisés | `200` |
| `POST` | `/api/v1/menus/options` | `ADMIN` | Créer un `ACCOMPAGNEMENT` ou `SUPPLEMENT` | `201`, `403`, `422` |
| `GET` | `/api/v1/produits` | Public | Lister produits (`?categorie=...&disponible=true`) | `200` |
| `POST` | `/api/v1/produits` | `FOURNISSEUR`, `ADMIN` | Publier un produit rattaché à un menu | `201`, `403`, `404`, `409`, `422` |
| `PATCH` | `/api/v1/produits/{id}` | `FOURNISSEUR` (owner), `ADMIN` | Modifier prix/stock/description (verrou optimiste `version`) | `200`, `403`, `404`, `409`, `422` |
| `DELETE` | `/api/v1/produits/{id}` | `FOURNISSEUR` (owner), `ADMIN` | Retirer produit (`RETIRE`) et purger des paniers | `200`, `403`, `404` |
| `GET` | `/api/v1/promotions` | Public | Lister promotions (`?statut=ACTIVE\|PROGRAMMEE\|ANNULEE`) | `200` |
| `POST` | `/api/v1/promotions` | `ADMIN` | Créer une promo (`produits` OU `menus`) | `201`, `403`, `404`, `422` |
| `DELETE` | `/api/v1/promotions/{id}` | `ADMIN` | Annuler immédiatement une promotion | `200`, `403`, `404` |

### Panier, Commandes & Avis
| Méthode | Chemin | Accès / Rôles | Description | Codes HTTP |
|---|---|---|---|---|
| `GET` | `/api/v1/panier/lignes` | Public (`Visiteur` via `X-Visitor-Token` ou `CLIENT`) | Consulter le panier courant | `200` |
| `POST` | `/api/v1/panier/lignes` | Public (`Visiteur` / `CLIENT`) | Ajouter produit + accompagnement + suppléments | `200`, `409`, `422` |
| `DELETE` | `/api/v1/panier/lignes/{id}` | Public (`Visiteur` / `CLIENT`) | Supprimer une ligne du panier | `200`, `404` |
| `GET` | `/api/v1/commandes` | `CLIENT` (ses commandes), `ADMIN` (toutes) | Historique paginé (`?statut=...`) | `200`, `401` |
| `GET` | `/api/v1/commandes/{id}` | `CLIENT` (propriétaire), `ADMIN` | Détail complet + lignes + suppléments + historique statuts | `200`, `403`, `404` |
| `POST` | `/api/v1/commandes` | Public (`Visiteur` / `CLIENT`) | Passer commande (`Idempotency-Key` UUID requis) | `201`, `403`, `409`, `422` |
| `POST` | `/api/v1/commandes/{id}/annuler` | `CLIENT` (avant prép.), `ADMIN` | Annuler commande avec `motifAnnulation` obligatoire | `200`, `403`, `404`, `409`, `422` |
| `PATCH` | `/api/v1/commandes/{id}/preparation` | `FOURNISSEUR` (impliqué), `ADMIN` | Passer en `EN_PREPARATION` ou `PRETE` (crée la course Livraison) | `200`, `403`, `404`, `409`, `422` |
| `POST` | `/api/v1/produits/{id}/avis` | `CLIENT` (`LIVREE` vérifiée) | Déposer une note (1–5) + commentaire (1 avis par achat) | `201`, `403`, `409`, `422` |
| `DELETE` | `/api/v1/produits/{id}/avis?idAvis=...` | `ADMIN` | Supprimer un avis modéré | `200`, `403`, `404`, `422` |

---

## 2. Contrats détaillés clés

### En-tête visiteur `X-Visitor-Token` (Panier sans connexion)
1. Au premier `GET /api/v1/panier/lignes` ou `POST /api/v1/panier/lignes` sans JWT, la réponse retourne :
```json
{
  "id_panier": "uuid",
  "jeton_visiteur": "uuid-a-persister-dans-localStorage",
  "lignes": []
}
```
2. Le frontend **DOIT** sauvegarder `jeton_visiteur` dans `localStorage` et l'envoyer dans le header `X-Visitor-Token: <uuid>` pour les requêtes panier et commande visiteur suivantes.

### `POST /api/v1/panier/lignes`
```json
{
  "idProduit": "uuid-produit",
  "idAccomp": "uuid-accompagnement-optionnel-pour-feuilles",
  "quantite": 2,
  "supplements": [
    {"id_supplement": "uuid-sucre-brun", "quantite": 1}
  ]
}
```
> Deux ajouts identiques (`idProduit` + `idAccomp` + mêmes `supplements`) fusionnent leur quantité ; des suppléments différents créent une ligne distincte.

### `POST /api/v1/commandes`
**Headers obligatoires :** `Idempotency-Key: <uuid-v4-généré-par-clic>` (+ `Authorization` ou `X-Visitor-Token`)
**Body JSON :**
```json
{
  "modeRemise": "LIVRAISON",
  "idCreneau": "uuid-creneau",
  "idZone": "uuid-zone",
  "nomVisiteur": "Kamga Aline",
  "telVisiteur": "+237699112233",
  "canalVente": "EN_LIGNE"
}
```
* **Calcul serveur autoritaire** : `montant_produits`, `montant_remise` (promos actives), `frais_livraison` (lu depuis `ZoneLivraison` côté Livraison) et `montant_total` sont calculés **exclusivement côté serveur**. Ne jamais se fier au sous-total calculé côté navigateur pour payer.
* **TTL 15 minutes** : la réponse contient `expire_reservation_a`. Si le client ne paie pas avant cette échéance, la commande expire (`EXPIREE`) et libère stock + créneau.

### `PATCH /api/v1/produits/{id}` (Optimistic Locking)
Toujours renvoyer le champ `"version"` reçu lors du dernier `GET` afin de détecter les éditions concurrentes (`409 Conflict`).

### `POST /api/v1/commandes/{id}/annuler` & `PATCH .../preparation`
* **`annuler`** : `{"motifAnnulation": "Changement d'horaire"}`. Un client est bloqué (`409`) dès que la commande passe en `EN_PREPARATION`.
* **`preparation`** : `{"statut": "EN_PREPARATION" | "PRETE"}`. Le passage à `PRETE` déclenche automatiquement la mise en disponibilité de la course dans le microservice `livraison`.

---

## 3. Indications Frontend Angular
1. **Menu & Personnalisation du plat** : lire `accompagnements` et `supplements` directement dans `GET /api/v1/menus` (ou `/menus/options` pour l'admin). Pour `categorie === "PLAT_CUISINE"`, rendre le choix d'un accompagnement **obligatoire** dans le modal produit.
2. **Idempotence commande** : générer un UUID v4 par tentative de validation du checkout et le réutiliser si la requête timeout et doit être rejouée.
3. **Compteur 15 minutes** : dès `201 Created` sur `/commandes`, démarrer un compte à rebours jusqu'à `expire_reservation_a` sur l'écran de paiement.
4. **Canal Vente Directe** : réserver `canalVente: "VENTE_DIRECTE"` uniquement à l'écran caisse Fournisseur/Admin (`403` si envoyé par un client).
