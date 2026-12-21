# Intégration Backend ↔ Microservice IA

**Destinataires :** cellule IA et équipe Frontend.
**Référence :** contrat OpenAPI `okok-ia` 1.0.0 (`GET https://okok-ia-kjab.onrender.com/api/v1/ia/schema`), architecture v3.1 (ADR-001, ADR-005).
**Code :** `services/boutique/shop/ia.py`.

Le backend ne gère que les **recommandations**. L'assistant de discussion (`okok-rag`) se branche directement entre la cellule IA et le frontend.

Aucune donnée personnelle ne passe dans un sens ou dans l'autre : ni nom, ni téléphone, ni adresse, ni identifiant de client ou de commande.

## 1. Vue d'ensemble

| Flux | Sens | Route | Protection |
|---|---|---|---|
| Suggestions | Frontend → Backend → IA | `POST /api/v1/ia/recommendations` (backend) → `POST {OKOK_IA_BASE_URL}/api/v1/ia/recommendations` | `X-App-Key` côté frontend |
| Catalogue | IA → Backend | `GET /api/v1/ia/catalogue` | `X-App-Key` + `Authorization: Bearer <IA_CATALOGUE_TOKEN>` |
| Événements | Backend → IA | `POST {OKOK_IA_BASE_URL}/api/v1/ia/evenements` | `Authorization: Bearer <AI_SERVICE_TOKEN>` |

## 2. Suggestions : `POST /api/v1/ia/recommendations` (pour le frontend)
Le corps est celui du contrat `Requete` : `contexte` (`home`, `product`, `cart`, `chat`), `idProduit`, `panier`, `preferences`, `allergenes`, `creneau`, `langue`, `limite`. Tout autre champ est ignoré et n'est jamais transmis à l'IA.

* **Réponse :** toujours `200 {"items": [...], "strategie": "..."}`. Si l'IA est lente (plus de 1,5 s), en panne ou endormie, la liste est vide et `strategie` vaut `"defaut"`. Le frontend **masque alors le bloc** de suggestions.
* **Filtrage :** le backend ne garde que les suggestions qui existent dans notre catalogue, et qui sont publiées et vendables.
* **Cache :** une réponse non personnalisée est gardée 120 s dans Redis.
* **Client connecté :** le backend joint `historique` (par menu : nombre d'achats payés et notes données, **sans identifiant**) et présente `AI_SERVICE_TOKEN`. Cette réponse n'est jamais mise en cache.
* **Requête invalide :** `422` au format RFC 7807, par exemple `contexte` inconnu, ou `idProduit` absent avec `contexte=product`.

> Render, offre gratuite : après une période d'inactivité, le premier appel prend 30 à 60 s. Il dépasse donc le délai de 1,5 s, et la liste est vide le temps que le service se réveille.

## 3. Catalogue : `GET /api/v1/ia/catalogue` (pour la cellule IA)
Résumé complet en snake_case (champs de la base `schema_boutique`). Aucun fournisseur nominatif.

```json
{
  "genere_a": "2026-12-21T10:00:00+01:00",
  "devise": "XAF",
  "produits": [{
    "id_produit": "uuid", "id_menu": "uuid", "nom": "Okok naturel (portion)", "categorie": "OKOK",
    "prix_fcfa": 1500, "poids_net_g": 450, "unite_vente": "PLAT", "composition": "",
    "allergenes": ["arachide"], "stock_disponible": 50, "stock_reserve": 2,
    "statut_publication": "PUBLIE", "note_moyenne": 4.5, "nb_avis": 12
  }],
  "menus": [{"id_menu": "uuid", "nom": "Okok naturel", "categorie": "OKOK", "statut": "ACTIF",
             "accompagnements_autorises": ["uuid"], "supplements_autorises": ["uuid"]}],
  "accompagnements": [{"id_accompagnement": "uuid", "nom": "Bâton de manioc", "poids_net_g": 250, "actif": true}],
  "supplements": [{"id_supplement": "uuid", "nom": "Sachet de sucre blanc", "unite": "sachet", "prix_fcfa": 100, "qte_max_par_plat": 3}]
}
```
* Le stock vendable vaut `stock_disponible`. `stock_reserve` est donné à titre d'information : ce sont les quantités bloquées par des commandes en attente de paiement.
* **Erreur :** `401` si le jeton est absent ou faux. Si `IA_CATALOGUE_TOKEN` n'est pas configuré côté serveur, la route reste fermée.
* **Adresse :** `GET https://<IP_OKOKTINENT>/api/v1/ia/catalogue`, port 443. La route interne `/internal/catalogue/resume` citée dans l'architecture n'est pas exposée hors du serveur.
* **Certificat :** auto-signé tant qu'il n'y a pas de nom de domaine. Le client de l'IA doit l'accepter **pour cet hôte uniquement** (vérification désactivée pour cette seule destination, ou certificat épinglé), jamais pour ses autres appels.
* **Accès :** la cellule IA demande à l'administrateur une clé d'application (`X-App-Key`) à son nom. Il la crée avec `POST /api/v1/admin/app-keys`.
* **Points à valider avec la cellule IA :** ce format, et la fréquence de lecture conseillée (le cache de 120 s côté IA convient).

## 4. Événements : `POST /api/v1/ia/evenements` (envoyés par le backend)
Conformes au schéma `Evenement`. Ils sont écrits dans l'outbox de Boutique, puis envoyés **par lots** (500 au plus) par le conteneur `boutique-scheduler`, toutes les 30 s.

| Événement | Déclencheur | Champs |
|---|---|---|
| `VENTE_PAYEE` | paiement confirmé | `idCommandeAnonyme`, `canal`, `lignes` (`idProduit`, `idAccompagnement`, `supplements`, `quantite`), `creneau` |
| `ANNULATION` | annulation d'une commande déjà payée | `idCommandeAnonyme` |
| `INCIDENT` | échec de livraison signalé par Livraison | `idCommandeAnonyme` (toute la commande) |
| `AVIS_PUBLIE` | avis déposé (achat livré vérifié) | `idCommandeAnonyme`, `idAvis`, `idProduit`, `note`, `achatVerifie` (le commentaire n'est jamais envoyé) |
| `AVIS_MODERE` | avis supprimé | `idAvis`, `statutModeration: "SUPPRIME"` |

* **`idCommandeAnonyme` :** empreinte HMAC-SHA256 de l'identifiant de commande, avec une clé secrète du serveur. Elle est stable, mais ne permet pas de remonter à la commande ni au client.
* **`idEvenement` :** UUID v5 déterministe (type + objet). Un renvoi garde le même identifiant, et l'IA l'ignore comme doublon.
* **`creneau` (ventes) :** format validé avec la cellule IA : jour en minuscules, tiret, heure de début sur 2 chiffres, puis `h` (`jeudi-12h`, `mardi-09h`). Les minutes sont ignorées (12h30 donne `12h`). Le libellé est fourni par Livraison au moment de l'envoi. Si le créneau est introuvable ou si Livraison ne répond pas, la vente part sans `creneau` plutôt que d'être bloquée.
* **Relance :** si l'IA est injoignable, en erreur 5xx ou refuse le jeton (401), le lot est retenté avec un délai qui double à chaque essai (60 s, puis jusqu'à 1 h maximum). Après 10 essais, le lot passe en `ECHEC`. Un lot refusé en entier (422) passe en `ECHEC` sans nouvel essai.
* **Sans `AI_SERVICE_TOKEN` configuré, aucun événement n'est produit.**

## 5. Configuration (variables d'environnement Elastic Beanstalk)
| Variable | Qui la fournit | Rôle |
|---|---|---|
| `OKOK_IA_BASE_URL` | cellule IA | URL du moteur. Défaut : `https://okok-ia-kjab.onrender.com` |
| `AI_SERVICE_TOKEN` | cellule IA (c'est la valeur de **leur** `AI_SERVICE_TOKEN`) | Jeton que le backend présente à l'IA |
| `IA_CATALOGUE_TOKEN` | backend (valeur aléatoire, par ex. `openssl rand -hex 32`), transmise à la cellule IA (leur `AI_RECO_BOUTIQUE_JETON`) | Jeton que l'IA présente pour lire le catalogue |

Les jetons ne doivent contenir **aucun espace**, et ne doivent jamais se trouver dans un dépôt.

## 6. Reste à faire (v1.1)
* `GET /api/v1/ia/forecasts` (Admin, Fournisseur) : à router quand la cellule IA l'aura déployé.
