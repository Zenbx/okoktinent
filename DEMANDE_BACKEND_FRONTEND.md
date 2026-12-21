# Demande d’évolutions API — équipe Frontend

**Projet :** OkokTinent  
**Destinataire :** équipe Backend  
**Émetteur :** équipe Frontend  
**Date :** 19 décembre 2026  
**Base inspectée :** `master` / tag `v0.1.0-backend` (commit `00a4014`)  
**Objet :** endpoints et champs manquants qui bloquent la réalisation des écrans Angular

Ce document liste uniquement les écarts constatés dans le code actuel (`okoktinent/services/*/urls.py`, `views.py`, `serializers.py`) par rapport au cahier d’analyse, au cahier des charges, au guide `okoktinent/FRONTEND_GUIDE.md` et aux maquettes. Il ne remet pas en cause les contrats déjà livrés.

Les priorités :

- **P0** : un écran prévu ne peut pas fonctionner, même avec un contournement raisonnable.
- **P1** : l’écran peut être esquissé, mais une exigence (EF, UC ou maquette) reste incomplète.

Merci de conserver le format d’erreur RFC 7807, la pagination par curseur (`data` + `pagination.next_cursor` + `pagination.has_more`) et le préfixe public `/api/v1`.

---

## Synthèse

| ID | Priorité | Service | Besoin |
|---|---|---|---|
| B-01 | P0 | Boutique | Fiche produit publique `GET /produits/{id}` |
| B-02 | P0 | Boutique | Lecture des avis |
| B-03 | P0 | Boutique | Modification de quantité d’une ligne de panier |
| B-04 | P0 | Boutique | Liste des commandes du fournisseur |
| B-05 | P0 | Boutique | Filtre « mes produits » pour le fournisseur |
| B-06 | P0 | Boutique | Consultation d’une commande par un visiteur |
| B-07 | P0 | Boutique | Champs destinataire et adresse sur la commande |
| B-08 | P0 | Livraison | Course active, historique et tournée du livreur |
| B-09 | P0 | Livraison | Coordonnées du client exposées au livreur assigné |
| B-10 | P0 | Livraison | Listes admin des livraisons et des incidents |
| B-11 | P0 | Livraison | Retrouver une livraison à partir d’une commande ou d’une référence |
| B-12 | P0 | Paiement | Suivi du paiement par un visiteur |
| B-13 | P0 | Paiement | Retrouver le paiement d’une commande (espèces, livreur, admin) |
| B-14 | P1 | Livraison | Disponibilité du livreur |
| B-15 | P1 | Auth | Liste et fiche des comptes clients |
| B-16 | P1 | Boutique | Photo produit, édition et suppression de menu |
| B-17 | P1 | Livraison | Édition des zones et visibilité des créneaux inactifs |
| B-18 | P1 | Boutique | Indicateurs du tableau de bord admin |

---

## P0 — Bloquants

### B-01 — Fiche produit publique

**Constat.** `GET /api/v1/produits` est paginé. `GET /api/v1/produits/{id}` existe seulement en `PATCH` / `DELETE`, réservé à `FOURNISSEUR` et `ADMIN`. Un visiteur ne peut pas ouvrir une fiche par identifiant, ni recharger la page d’un produit absent de la première page du catalogue.

**Demande.**

```http
GET /api/v1/produits/{id}
```

- Accès public.
- Réponse : le même objet que `ProduitSerializer`, plus les accompagnements et suppléments du menu parent (ou un lien clair vers `GET /menus`).
- `404` si le produit est `RETIRE` ou inconnu.
- Un produit `INDISPONIBLE` reste lisible, avec son statut, pour afficher « Indisponible » et désactiver l’ajout au panier.

**Écrans bloqués.** Fiche plat client, ajout au panier depuis un lien direct.

---

### B-02 — Lecture des avis

**Constat.** `POST /api/v1/produits/{id}/avis` et `DELETE /api/v1/produits/{id}/avis?idAvis=` existent. Aucun `GET` ne permet de lire les avis. La table `avis` est pourtant alimentée.

**Demande.**

```http
GET /api/v1/produits/{id}/avis?cursor=&limit=20
GET /api/v1/avis?produit=&fournisseur=&statut=&cursor=&limit=20
```

- `GET /produits/{id}/avis` : public, avis publiés uniquement, avec note, commentaire, date, et moyenne + nombre d’avis.
- `GET /avis` :
  - `FOURNISSEUR` : avis sur ses produits seulement ;
  - `ADMIN` : tous les avis, y compris ceux à modérer, pour pouvoir ensuite appeler le `DELETE` existant.
- Ne pas exposer le téléphone ni l’e-mail du client. Un prénom ou un libellé anonymisé suffit.

**Écrans bloqués.** Fiche produit, F03 Avis clients, modération admin « Avis & litiges », EF-10.

---

### B-03 — Quantité d’une ligne de panier

**Constat.** `POST /api/v1/panier/lignes` ajoute ou incrémente. `DELETE /api/v1/panier/lignes/{id}` supprime la ligne. Il n’existe aucun moyen de fixer une quantité, ni de la diminuer. Les boutons `+` / `−` du panier (UC-14) ne peuvent pas être branchés proprement : diminuer obligerait à supprimer puis recréer la ligne avec le même accompagnement et les mêmes suppléments.

**Demande.**

```http
PATCH /api/v1/panier/lignes/{id}
```

Corps :

```json
{ "quantite": 2 }
```

- Accès visiteur (`X-Visitor-Token`) ou client, comme le reste du panier.
- `quantite` entier `>= 1`, plafonné au stock disponible (`409` si dépassement).
- `quantite: 0` peut soit être refusé (`422`), soit supprimer la ligne : merci d’indiquer le choix retenu.
- Réponse : le panier complet, au même format que `GET /panier/lignes`.

**Écrans bloqués.** Panier client / visiteur.

---

### B-04 — Commandes à préparer par le fournisseur

**Constat.** `GET /api/v1/commandes` filtre sur `id_client_ref`, sauf pour `ADMIN`. Un `FOURNISSEUR` ne voit donc pas les commandes qui contiennent ses produits. `PATCH /api/v1/commandes/{id}/preparation` existe, mais le fournisseur n’a aucun moyen de découvrir les identifiants des commandes à passer en `EN_PREPARATION` puis `PRETE`.

Le guide frontend prévoit explicitement l’écran `/fournisseur/commandes`.

**Demande.**

```http
GET /api/v1/commandes?statut=CONFIRMEE&cursor=&limit=20
GET /api/v1/commandes/{id}
```

- Pour le rôle `FOURNISSEUR`, `GET /commandes` renvoie les commandes dont au moins une ligne porte un de ses produits.
- `GET /commandes/{id}` autorise le fournisseur concerné, en plus du client propriétaire et de l’admin.
- Inclure le statut, les lignes, quantités, accompagnements, suppléments, créneau, mode de remise et référence.
- Le téléphone client n’est nécessaire que si la préparation l’exige ; sinon le masquer.

**Écrans bloqués.** Commandes du jour fournisseur, passage en préparation / prête.

---

### B-05 — Catalogue « mes produits » du fournisseur

**Constat.** `GET /api/v1/produits` renvoie tout le catalogue public. Le champ `fournisseur` est l’UUID de la table `fournisseur`, pas l’`id_utilisateur` du compte connecté. Le fournisseur ne peut pas isoler ses produits pour F01, ni recharger un produit qu’il vient de créer s’il n’est plus sur la page courante. `GET /produits/{id}` est aujourd’hui interdit en lecture, y compris pour le propriétaire.

**Demande.**

```http
GET /api/v1/produits?mine=true&cursor=&limit=20
GET /api/v1/produits/{id}
```

- `mine=true` : authentifié `FOURNISSEUR`, produits dont il est propriétaire, y compris `INDISPONIBLE` et `BROUILLON` s’ils existent, hors `RETIRE`.
- `GET /produits/{id}` : public pour un produit publié ou indisponible ; le propriétaire et l’admin peuvent aussi lire un brouillon.
- Exposer `id_fournisseur` et, pour le propriétaire, de quoi éditer avec le champ `version` déjà exigé par le `PATCH`.

**Écrans bloqués.** F01 Mes produits, F02 après enregistrement, édition de stock.

---

### B-06 — Commande consultable par un visiteur

**Constat.** Un visiteur peut créer une commande (`POST /commandes` + `X-Visitor-Token`). Ensuite, `GET /commandes/{id}` exige une authentification. Après un rafraîchissement, le visiteur perd le détail, le montant et l’échéance `expire_reservation_a` nécessaires au paiement. L’analyse prévoit aussi le suivi sans compte, via référence et téléphone.

**Demande.**

```http
GET /api/v1/commandes/{id}?telephone=+2376...
GET /api/v1/commandes/suivi?reference=OKK-XXXX&telephone=+2376...
```

- Si l’appelant est le client propriétaire ou un admin : accès par JWT, comme aujourd’hui.
- Si l’appelant est un visiteur : exiger le téléphone utilisé à la commande, et ne rien renvoyer si la paire ne correspond pas (`404` générique).
- La recherche par référence sert l’écran d’accueil « suivre ma commande ».
- Réponse : détail de commande, sans données d’un autre client.

**Écrans bloqués.** Confirmation, paiement visiteur, reprise après rechargement, suivi sans compte.

---

### B-07 — Destinataire, téléphone et adresse de livraison

**Constat.** La commande enregistre `nom_visiteur` et `tel_visiteur`, mais `CommandeSerializer` ne les renvoie pas. Aucun champ d’adresse de livraison n’existe sur `commande`. `POST /commandes` n’accepte pas d’adresse. L’analyse (UC-15) demande nom, téléphone, adresse et créneau. Les maquettes livreur affichent une adresse et un bouton d’appel.

Pour un client connecté, le nom et le téléphone du profil ne sont pas recopiés dans la réponse de commande.

**Demande.**

1. Accepter à la création :

```json
{
  "nomDestinataire": "Aïcha N.",
  "telDestinataire": "+237690123456",
  "adresseLivraison": "Mvan, carrefour Abbia, face pharmacie",
  "repereLivraison": "Portail vert"
}
```

   Les alias actuels `nomVisiteur` / `telVisiteur` peuvent rester acceptés.

2. Persister ces champs sur la commande, y compris pour un client connecté (préremplis depuis le profil, modifiables).
3. Les renvoyer dans `CommandeSerializer`.
4. Les recopier vers la livraison au passage `PRETE` (`nom_destinataire` et `tel_destinataire` existent déjà côté livraison ; il manque l’adresse).

**Écrans bloqués.** Checkout, confirmation, détail de commande, course livreur, suivi admin.

---

### B-08 — Course active, historique et tournée du livreur

**Constat.** Le livreur peut lister les courses disponibles et en accepter une. Il n’existe ensuite :

- aucun `GET` de sa course `ASSIGNEE` / `EN_COURS` / `INCIDENT` ;
- aucun historique de ses courses terminées ou annulées ;
- aucune liste de tournée.

Après un rechargement de L02, l’application ne peut plus retrouver la course en cours. L’onglet Historique et l’écran L05 restent vides. L’UI ne peut pas non plus savoir qu’une course est déjà active pour bloquer une nouvelle acceptation (ENF-03), alors que le serveur refuse bien la seconde acceptation.

**Demande.**

```http
GET /api/v1/livraisons/active
GET /api/v1/livraisons/historique?cursor=&limit=20
GET /api/v1/livraisons/tournee?date=YYYY-MM-DD
```

- Rôle `LIVREUR`, limité à ses propres courses.
- `active` : `200` avec la course, ou `204` / `{ "data": null }` s’il n’en a pas.
- `historique` : courses `LIVREE`, `ANNULEE`, `INCIDENT` terminées, plus récentes d’abord.
- `tournee` : courses du livreur pour la date et le créneau demandés, dans l’ordre de passage si un ordre existe.
- Chaque élément doit permettre d’ouvrir L02 : identifiant, référence, statut, zone, créneau, nombre d’articles si disponible, frais.

**Écrans bloqués.** L02, L05, Historique, reprise de session livreur.

---

### B-09 — Coordonnées client sur la course assignée

**Constat.** Le modèle `Livraison` contient `nom_destinataire` et `tel_destinataire`. `LivraisonSerializer` ne les expose pas. Le livreur ne peut ni afficher le nom du client, ni lancer l’appel prévu sur L02. L’adresse n’est pas stockée (voir B-07).

**Demande.** Sur les réponses destinées au livreur assigné, à l’admin et au superviseur, ajouter :

- `nom_destinataire`
- `tel_destinataire`
- `adresse_livraison`
- `repere_livraison`
- `nb_articles` (ou le détail des lignes, si Boutique peut le fournir)

Ne pas renvoyer le téléphone sur `GET /livraisons/disponibles` avant acceptation. Le suivi public client (`/suivi`) continue de masquer ces données.

**Écrans bloqués.** L02 Course en cours, bouton d’appel.

---

### B-10 — Suivi admin des livraisons et des incidents

**Constat.** Les seules lectures de livraison sont `GET /livraisons/disponibles` (livreur) et `GET /livraisons/{id}/suivi` (à condition de déjà connaître l’UUID). Un incident peut être créé (`POST .../incidents`), jamais listé. L’admin ne peut pas alimenter A05, ni traiter un incident dont il ignore l’identifiant. Il n’y a pas non plus d’endpoint pour enregistrer `decision_admin`.

**Demande.**

```http
GET /api/v1/livraisons?statut=&zone=&date=&cursor=&limit=20
GET /api/v1/livraisons/{id}
GET /api/v1/incidents?statut=&cursor=&limit=20
PATCH /api/v1/incidents/{id}
```

- Rôles `ADMIN` et `SUPERVISEUR`.
- La liste des livraisons inclut statut, référence, zone, créneau, livreur, dernière position si la course est active.
- `PATCH` incident : `decisionAdmin` parmi les valeurs déjà prévues par le modèle (`EN_ANALYSE` et les décisions retenues), plus un commentaire optionnel.
- Le `POST .../annuler` admin existe déjà ; il a seulement besoin que la liste fournisse l’`id_livraison`.

**Écrans bloqués.** A05 Suivi des livraisons et incidents, traitement des litiges.

---

### B-11 — Retrouver la livraison d’une commande

**Constat.** Le suivi client appelle `GET /api/v1/livraisons/{id}/suivi`. La création de commande renvoie `id_commande`, pas `id_livraison`. La livraison n’est créée qu’au passage `PRETE`. Aucune route ne fait le lien `id_commande` → `id_livraison`, ni `reference` → livraison. Le client connecté, le visiteur et l’admin ne peuvent pas ouvrir la carte à partir de la commande.

**Demande.**

```http
GET /api/v1/commandes/{id}/livraison
GET /api/v1/livraisons/suivi?reference=OKK-XXXX&telephone=+2376...
```

- Tant que la commande n’est pas confiée : `200` avec `statut_commande` et `id_livraison: null`, pour afficher « la position sera visible dès la prise en charge ».
- Dès qu’une livraison existe : renvoyer `id_livraison` et le même corps que `/suivi`.
- La recherche par référence + téléphone couvre le visiteur et le lien SMS, sans exiger l’UUID dans l’URL.
- Mêmes règles de confidentialité que le `/suivi` actuel : position masquée hors `ASSIGNEE` / `EN_COURS`.

**Écrans bloqués.** C07 Suivi, lien « Suivre ma commande », suivi admin depuis une commande.

---

### B-12 — Statut de paiement pour un visiteur

**Constat.** `POST /api/v1/paiements` est public. `GET /api/v1/paiements/{id}` exige `IsAuthenticated` et compare `id_client_ref` à l’utilisateur. Un visiteur obtient `id_paiement` à l’initiation, puis ne peut plus lire le statut. Le guide frontend demande pourtant un polling toutes les 3 à 5 secondes jusqu’à `PAYE` ou `ECHOUE`. Sans ce `GET`, l’écran d’attente Mobile Money ne peut pas se terminer pour une commande sans compte.

**Demande.**

```http
GET /api/v1/paiements/{id}?telephone=+2376...
```

- Client propriétaire ou admin : JWT, comme aujourd’hui.
- Visiteur : téléphone du payeur ou de la commande, sinon `404` générique.
- Réponse inchangée : `statut_paiement`, `motif_echec`, `reference_transaction`, `id_commande_ref`.

**Écrans bloqués.** Paiement MoMo / Orange Money / sandbox sans compte.

---

### B-13 — Paiement rattaché à une commande

**Constat.** Le livreur doit appeler `POST /api/v1/paiements/{id}/encaisser-especes` lorsque le client paie à la livraison. Aucune route ne donne l’`id_paiement` à partir de la commande ou de la livraison. Le livreur ne crée pas le paiement, donc il ne connaît pas cet identifiant. L’admin ne peut pas non plus ouvrir un remboursement depuis une commande sans cet identifiant. Il n’existe pas de liste des paiements.

**Demande.**

```http
GET /api/v1/commandes/{id}/paiement
GET /api/v1/paiements?statut=&cursor=&limit=20
```

- `GET /commandes/{id}/paiement` : client propriétaire, admin, et livreur assigné à la livraison de cette commande. Réponse : `id_paiement`, `mode_paiement`, `operateur`, `statut_paiement`, `montant_fcfa`.
- `GET /paiements` : `ADMIN` seulement, pour le suivi et les remboursements manuels (`POST /paiements/{id}/rembourser` existe déjà).

**Écrans bloqués.** Remise avec paiement espèces, A06 si la vente directe passe par un paiement, remboursements admin.

---

## P1 — Nécessaires pour coller à l’analyse et aux maquettes

### B-14 — Disponibilité du livreur

**Constat.** Le champ `livreur.disponibilite` existe et conditionne `GET /livraisons/disponibles` ainsi que l’acceptation. Aucune route ne permet de le lire ou de le modifier. La maquette L01 affiche un interrupteur « Disponible ».

**Demande.**

```http
GET /api/v1/livreurs/me
PATCH /api/v1/livreurs/me
```

Corps du `PATCH` : `{ "disponibilite": false }`.  
Réponse : disponibilité, zone principale, véhicule, plaque.  
Un livreur avec une course active ne doit pas pouvoir se déclarer indisponible, ou alors la règle retenue doit être documentée.

---

### B-15 — Comptes clients côté admin

**Constat.** `GET /api/v1/users/staff` ne renvoie que `LIVREUR` et `FOURNISSEUR`. EF-04 demande aussi la consultation, la suspension et la réactivation des clients. `POST /users/{id}/statut` peut déjà cibler un UUID, mais l’admin n’a aucun moyen de trouver l’UUID d’un client.

**Demande.**

```http
GET /api/v1/users?role=CLIENT&q=&cursor=&limit=20
GET /api/v1/users/{id}
```

- Rôle `ADMIN`.
- Recherche par nom ou téléphone.
- Réponse : profil sans mot de passe, avec `statut_compte`.
- La suspension / réactivation reste `POST /users/{id}/statut`.

---

### B-16 — Photo produit, modification et suppression de menu

**Constat.**

- Le CDC et l’analyse demandent une photo sur la fiche produit. Seul `Menu.image_url` existe. `Produit` n’a pas d’image. Aucun endpoint d’upload n’est exposé.
- `POST /menus` et `POST /menus/options` existent. Il n’y a ni `PATCH` ni `DELETE` de menu, alors que UC-12 décrit la suppression d’un menu, refusée tant que des produits issus de ce menu ne sont pas retirés.
- `GET /menus` ne renvoie que les menus `ACTIF`. L’admin ne voit pas un menu retiré.

**Demande.**

1. Ajouter `image_url` (ou un upload `multipart` documenté) sur le produit, en lecture catalogue et en écriture fournisseur / admin.
2. `PATCH /api/v1/menus/{id}` et `DELETE /api/v1/menus/{id}` réservés à `ADMIN`, avec le refus UC-12 si des produits non retirés existent encore.
3. `GET /api/v1/menus?inclureInactifs=true` pour l’admin.

---

### B-17 — Zones modifiables et créneaux inactifs visibles par l’admin

**Constat.** `POST /zones` et `GET /zones` existent. `GET /zones` ne renvoie que les zones actives, et aucune route ne modifie le tarif, la durée ou l’état d’une zone. La maquette A03 sert précisément à régler zones, tarifs et créneaux. De même, `GET /creneaux` ne renvoie que les créneaux `ACTIF` : un créneau désactivé par `PATCH` disparaît et ne peut plus être réactivé depuis l’interface.

**Demande.**

```http
PATCH /api/v1/zones/{id}
GET /api/v1/zones?inclureInactives=true
GET /api/v1/creneaux?inclureInactifs=true
```

- `PATCH` zone, rôle `ADMIN` : `nomZone`, `tarifFcfa`, `dureeMaxMin`, `maxArrets`, `active`.
- Les listes complètes sont réservées à l’admin. Le checkout public continue de ne voir que les zones et créneaux actifs.

---

### B-18 — Indicateurs du tableau de bord

**Constat.** A01 affiche chiffre d’affaires, nombre de commandes, stocks bas et commandes récentes. Aucun endpoint d’agrégat n’existe. Reconstituer ces chiffres en paginant toutes les commandes est incomplet dès que le volume dépasse quelques pages, et trop coûteux pour l’écran d’accueil admin.

**Demande.**

```http
GET /api/v1/admin/tableau-de-bord?date=YYYY-MM-DD
```

Réponse minimale :

- chiffre d’affaires du jour et de la période ;
- nombre de commandes par statut ;
- produits sous le seuil de stock ;
- livraisons en cours et incidents ouverts ;
- 10 dernières commandes.

Rôle `ADMIN`. Un équivalent plus court pour le fournisseur (`GET /fournisseur/tableau-de-bord`) serait utile, sans être bloquant si B-04 et B-05 sont livrés.

---

## Points déjà couverts, à ne pas refaire

Ces éléments sont présents et seront utilisés tels quels :

- inscription, OTP, login, refresh, logout, profil, changement de mot de passe ;
- création et suspension des comptes livreur / fournisseur ;
- liste publique des menus, produits, promotions, zones et créneaux ;
- création de produit, modification avec `version`, retrait de produit ;
- panier visiteur via `X-Visitor-Token` ;
- création de commande avec `Idempotency-Key` ;
- initiation de paiement, webhooks, remboursement admin ;
- acceptation de course, position GPS, suivi par UUID, remise PIN, incident, annulation ;
- notifications in-app et templates admin.

---

## Ordre de livraison souhaité

Pour débloquer le parcours client, puis les espaces métier :

1. B-01, B-03, B-06, B-07, B-12 — catalogue, panier, commande et paiement visiteur  
2. B-11, B-13 — suivi et paiement à la livraison  
3. B-04, B-05, B-02 — fournisseur et avis  
4. B-08, B-09, B-10, B-14 — livreur et supervision des livraisons  
5. B-15 à B-18 — administration complète  

Merci de répondre point par point : accepté, reporté, ou déjà prévu autrement, avec le contrat final (méthode, chemin, corps, réponse, rôles). Dès qu’un lot est disponible sur `develop`, l’équipe frontend pourra brancher les écrans correspondants.
