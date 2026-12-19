# Réponse Backend à la Demande d'Évolutions Frontend (`B-01` à `B-18`)

**Projet :** OkokTinent  
**Référence :** [DEMANDE_BACKEND_FRONTEND.md](DEMANDE_BACKEND_FRONTEND.md)  
**Statut global :** **18/18 demandes implémentées** (13 P0 + 5 P1), avec mises à jour associées de Nginx, des migrations PostgreSQL, des tests unitaires et des `README.md` par service.

---

## Tableau de synthèse point par point

| ID | Priorité | Décision | Contrat final implémenté | Rôles / Accès |
|---|---|---|---|---|
| **B-01** | P0 | **Accepté & livré** | `GET /api/v1/produits/{id}` — renvoie `ProduitDetailSerializer` (`id_fournisseur`, `image_url`, `version`, `accompagnements`, `supplements` du menu parent). `404` si `RETIRE`/`SUPPRIME` (ou `BROUILLON` hors propriétaire/admin). | Public (owner/`ADMIN` pour `BROUILLON`) |
| **B-02** | P0 | **Accepté & livré** | `GET /api/v1/produits/{id}/avis?cursor=&limit=20` (+ `summary: {moyenne, nombre_avis}`) et `GET /api/v1/avis?produit=&fournisseur=&statut=&cursor=&limit=20`. `auteur_nom` anonymisé (zéro téléphone/e-mail). | Public sur `/produits/{id}/avis` ; `FOURNISSEUR` (ses produits) / `ADMIN` sur `/avis` |
| **B-03** | P0 | **Accepté & livré** | `PATCH /api/v1/panier/lignes/{id}` avec `{"quantite": N}` (`N >= 1`). **Choix retenu :** `quantite: 0` est refusé en `422` (utiliser `DELETE /api/v1/panier/lignes/{id}`). Retourne le panier complet identique à `GET /panier/lignes`. | Public (`X-Visitor-Token` ou `CLIENT`) |
| **B-04** | P0 | **Accepté & livré** | `GET /api/v1/commandes` et `GET /api/v1/commandes/{id}` étendus au `FOURNISSEUR` pour les commandes contenant ses produits (téléphone client masqué `""` pour protéger les PII). | `CLIENT`, `FOURNISSEUR` (impliqué), `ADMIN` |
| **B-05** | P0 | **Accepté & livré** | `GET /api/v1/produits?mine=true&cursor=&limit=20` (inclut `PUBLIE`, `INDISPONIBLE`, `BROUILLON`, hors `RETIRE`) + `GET /api/v1/produits/{id}` exposant `id_fournisseur` et `version`. | `FOURNISSEUR`, `ADMIN` |
| **B-06** | P0 | **Accepté & livré** | `GET /api/v1/commandes/{id}?telephone=+2376...` et `GET /api/v1/commandes/suivi?reference=OKK-XXXX&telephone=+2376...` (`404` générique anti-énumération si paire absente/incorrecte). | Public (visiteur) ou JWT (`CLIENT` / `ADMIN` / `FOURNISSEUR`) |
| **B-07** | P0 | **Accepté & livré** | `POST /api/v1/commandes` accepte `nomDestinataire` (alias `nomVisiteur`), `telDestinataire` (alias `telVisiteur`), `adresseLivraison`, `repereLivraison` ; prérempli depuis `auth` si client connecté ; renvoyé dans `CommandeSerializer` (`nb_articles` inclus) et recopié vers `Livraison` au passage `PRETE`. | Public / `CLIENT` |
| **B-08** | P0 | **Accepté & livré** | `GET /api/v1/livraisons/active` (`200` course ou `{"data": null}`), `GET /api/v1/livraisons/historique?cursor=&limit=20`, `GET /api/v1/livraisons/tournee?date=YYYY-MM-DD&creneau=`. | `LIVREUR` (ses courses uniquement) |
| **B-09** | P0 | **Accepté & livré** | `LivraisonSerializer` expose `nom_destinataire`, `tel_destinataire`, `adresse_livraison`, `repere_livraison`, `nb_articles` pour le livreur assigné / `ADMIN` / `SUPERVISEUR`. `GET /livraisons/disponibles` masque le téléphone avant acceptation ; `/suivi` continue de tout masquer. | `LIVREUR` (course acceptée), `ADMIN`, `SUPERVISEUR` |
| **B-10** | P0 | **Accepté & livré** | `GET /api/v1/livraisons?statut=&zone=&date=&cursor=&limit=20`, `GET /api/v1/livraisons/{id}`, `GET /api/v1/incidents?statut=&cursor=&limit=20`, `PATCH /api/v1/incidents/{id}` (`decisionAdmin` ∈ `EN_ANALYSE \| REMPLACEMENT \| REMBOURSEMENT \| AVOIR \| CLOTURE \| SANS_SUITE`, `commentaireAdmin`). | `ADMIN`, `SUPERVISEUR` |
| **B-11** | P0 | **Accepté & livré** | `GET /api/v1/commandes/{id}/livraison` (`200` avec `id_livraison: null` tant que non prête, puis suivi) et `GET /api/v1/livraisons/suivi?reference=OKK-XXXX&telephone=+2376...` (mêmes règles de confidentialité GPS que `/{id}/suivi`). | `CLIENT`, `ADMIN` ou `Visiteur` (`telephone` / `reference+telephone`) |
| **B-12** | P0 | **Accepté & livré** | `GET /api/v1/paiements/{id}?telephone=+2376...` (vérifie `tel_payeur` ou `telDestinataire` de la commande ; `404` générique si échec). | `CLIENT` (owner), `ADMIN` ou `Visiteur` (`?telephone=`) |
| **B-13** | P0 | **Accepté & livré** | `GET /api/v1/commandes/{id}/paiement` (Boutique → `/internal/paiements/by-commande/{id}` + vérif livreur assigné) et `GET /api/v1/paiements?statut=&operateur=&cursor=&limit=20`. | `CLIENT` (owner), `LIVREUR` (assigné), `ADMIN` sur `/commandes/{id}/paiement` ; `ADMIN` seul sur `/paiements` |
| **B-14** | P1 | **Accepté & livré** | `GET /api/v1/livreurs/me` et `PATCH /api/v1/livreurs/me` (`{"disponibilite": bool}`). **Règle retenue :** `409 Conflict` si le livreur tente de se déclarer indisponible avec une course active (`ASSIGNEE`, `EN_COURS`, `INCIDENT`). | `LIVREUR` |
| **B-15** | P1 | **Accepté & livré** | `GET /api/v1/users?role=CLIENT&q=&statut=&cursor=&limit=20` et `GET /api/v1/users/{id}` (profil complet sans mot de passe). | `ADMIN` |
| **B-16** | P1 | **Accepté & livré** | `image_url` sur `Produit` (`imageUrl` en `POST`/`PATCH`), `PATCH /api/v1/menus/{id}`, `DELETE /api/v1/menus/{id}` (`409` UC-12 si produits actifs liés), et `GET /api/v1/menus?inclureInactifs=true` (`ADMIN` seul). | `FOURNISSEUR`/`ADMIN` pour produits ; `ADMIN` pour menus/inactifs |
| **B-17** | P1 | **Accepté & livré** | `PATCH /api/v1/zones/{id}` (`nomZone`, `tarifFcfa`, `dureeMaxMin`, `maxArrets`, `active`), `GET /api/v1/zones?inclureInactives=true`, `GET /api/v1/creneaux?inclureInactifs=true` (`403` si non-admin). | `ADMIN` |
| **B-18** | P1 | **Accepté & livré** | `GET /api/v1/admin/tableau-de-bord?date=YYYY-MM-DD` (CA jour/période, statuts, stock bas, livraisons/incidents via Livraison, 10 dernières commandes) et `GET /api/v1/fournisseur/tableau-de-bord`. | `ADMIN` / `FOURNISSEUR` |

---

## Remarque migration base de données
Les évolutions **B-07**, **B-08**, **B-10**, **B-12** et **B-16** ajoutent des champs sur `boutique`, `livraison` et `paiement` (`0002_*.py`). Avant de démarrer vos tests Angular sur la pile Docker, exécutez :

```bash
cd okoktinent
make migrate
```
