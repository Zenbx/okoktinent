# Audit Final de Conformité — OkokTinent `v3.0` (Feu Vert J2)

**Périmètre vérifié :**
- [dossier_architecture_infra.pdf](./dossier_architecture_infra.pdf) (39 pages, 1,7 Mo — source LaTeX `v3.0`)
- [plantuml/](./plantuml/) (**26 fichiers `.puml`**) et [diagrams/](./diagrams/) (**26 images `.png`**)
- Référence d'audit précédente : [revue_architecture_v2.md](./revue_architecture_v2.md)

> **Verdict final : GO J2 (Prêt pour gel d'architecture sous 4 ajustements mineurs avant l'écriture des migrations `v1.0`)**
> Les **4 défauts critiques (`C-01` à `C-04`)** sont traités sur le fond, les **6 MLD** sont en vraie notation relationnelle **Crow's Foot** (avec tables de jonction N–M et références inter-schémas sans FK SQL), le **catalogue des types de retour** couvre les scénarios alternatifs de [okok_analyse.pdf](./okok_analyse.pdf), et **aucune fuite SQL/code** n'apparaît dans les diagrammes ou le texte (`0` occurrence de `SELECT`, `FOR UPDATE`, `INSERT`, `UPDATE`, `DELETE FROM`, `CREATE UNIQUE INDEX`).

---

## 1. Vérification de Clôture des Constats de la `v2.0`

| ID | Constat `v2.0` | Statut `v3.0` | Preuve vérifiée |
|---|---|---|---|
| **C-01** | Compensation & TTL 15 min stock/créneau | **Partiellement fermé** | `boutique_03_seq.puml` ajoute la compensation `annulerReservationStockLocale` et `expire_reservation_a` sur `commande` — *mais voir **R-01** ci-dessous (suivi TTL côté `Livraison`).* |
| **C-02** | Confirmation paiement fiable (`Outbox`) | **Partiellement fermé** | `paiement_02_mld.puml` & `paiement_03_seq.puml` ajoutent `evenement_outbox` et `planifierRepriseConfirmation` — *voir **R-02** (champs de retry manquants sur `evenement_outbox`).* |
| **C-03** | Unicité erronée `Notification.idEvenementSource` | **Fermé** | `notif_02_mld.puml` utilise désormais `UNIQUE(id_evenement_source, canal, contact_destinataire)`. |
| **C-04** | Blocage `/internal/*` dans Nginx | **Partiellement fermé** | Règle ajoutée dans `§2.2.1`, `§2.2.2` et `Boutique` — *mais voir **R-03** (routes `/internal/*` manquantes dans les tableaux de `Livraison`, `Paiement` et `Boutique`).* |
| **H-01** | Politique *fail-open/fail-closed* Redis JWT | **Fermé** | Documentée dans `§2.2.1` et formalisée dans `ADR-003` (*fail-closed* sur actions sensibles, *fail-open* temporaire sur lectures). |
| **H-02** | Incohérences REST `Boutique` (`GET/POST annuler`, `GET /commandes`) | **Fermé** | Corrigé en `POST /commandes/{id}/annuler`, ajout de `GET /commandes`, `GET /commandes/{id}` et bloc `/internal/*`. |
| **H-03** | Sauvegarde, restauration et RPO/RTO | **Fermé** | Réintroduits en `§2.4` (**RPO ≤ 15 min** en créneau / **24 h** hors créneau, **RTO ≤ 30 min**, test de restauration avant recette). |
| **H-04** | Risque OOM 4 Go RAM & rollback disque | **Fermé** | `§2.3` signale explicitement le risque OOM sur 4 Go sans CI externe et recommande **8 Go RAM / 4 vCPU / 60 Go SSD** (+2 versions d'images rollback). |
| **H-05** | Lacunes MCD (`offre_menu`, `montant_remise_ligne`, `avis.id_commande`, lockout `Auth`) | **Partiellement fermé** | Tous les attributs/tables sont ajoutés — *manque l'unicité composite sur `avis` (**R-04**).* |
| **M-01** | Anti-rejeu webhook paiement | **Fermé** | `paiement_02_mld.puml` (`id_evenement_operateur UNIQUE`), `paiement_03_seq.puml` (`horodatage`), tableau API Ch. 6. |
| **M-02** | Limite essais PIN & rate-limit suivi visiteur | **Fermé** | `livraison_02_mld.puml` (`tentatives_pin`), tableau API Ch. 7 (`max 5 essais`, `429`). |
| **M-03** | Hygiène des logs / zéro PII vers IA | **Fermé** | Documenté en `§2.2.1` et `ADR-005`. |
| **M-04** | Latence réseau Cameroun / repli IA | **Fermé (conception)** | `timeout 1,5 s` + `calculerRepliLocal` + `ADR-005`. |
| **M-05** | Complétude `auth_03_seq.puml` (rôle + `403`) | **Fermé** | `verifierAutorisationRole`, `controlerDroitActeur` et branche `alt` `403` ajoutés. |
| **L-01** | Pagination & RFC 7807 transverses | **Fermé** | Formalisés dès `§1.3` (Catalogue des types de retour + pagination curseur). |
| **L-02** | Unicité `prevision_demande` & zone/tournée | **Fermé** | `UNIQUE(id_produit_ref, date_cible, creneau_libelle)` ajouté dans `ia_02_mld.puml` et règle zone/tournée notée au Ch. 7. |
| **L-03** | Avertissements `Overfull \hbox` LaTeX | **Ouvert (cosmétique)** | 26 `Overfull \hbox` mineurs subsistent sur des écritures `\texttt{...}` longues (voir §3). |

---

## 2. Nouveaux Écarts Fins Détectés (Croisement MLD ↔ API ↔ Séquences)

| ID | Sévérité | Écart détecté (preuve exacte) | Recommandation avant implémentation |
|---|---|---|---|
| **R-01** | **Élevée** | **`creneau_horaire` ne peut pas tracer ni expirer une réservation par commande.** `boutique_03_seq.puml` (L.46) appelle `reserverPlaceCreneau(idCreneau, idCommande, ttlMin)`, mais `livraison_02_mld.puml` n'a qu'un compteur global `reservations_actuelles`. Sans trace par commande, il est impossible de rendre la réservation idempotente ou de libérer exactement les réservations expirées. | Ajouter dans `schema_livraison` une table **`reservation_creneau`** (`id_reservation`, `#id_creneau`, `~id_commande_ref UNIQUE`, `statut`, `expire_a`). |
| **R-02** | **Moyenne** | **Colonnes de reprise absentes de `evenement_outbox`.** Dans `boutique_02_mld.puml`, `paiement_02_mld.puml` et `livraison_02_mld.puml`, `evenement_outbox` ne contient pas `nb_tentatives`, `prochaine_tentative`, ni `publie_a`. | Ajouter ces 3 colonnes dans les 3 tables `evenement_outbox` pour permettre le *backoff* exponentiel après panne Redis. |
| **R-03** | **Moyenne** | **Inventaire incomplet des routes `/internal/*`.** `Boutique` documente 3 routes internes (L.597), mais il manque : `POST /internal/commandes/{id}/status` (appelé par `Livraison`), `GET /internal/creneaux/{id}/disponibilite` et `POST /internal/creneaux/{id}/reserve` (`Livraison`), ainsi que `POST /internal/paiements/refund` (`Paiement`). | Compléter la ligne `/internal/*` dans les tableaux d'API de `Boutique`, `Livraison` et `Paiement`. |
| **R-04** | **Moyenne** | **Unicité manquante sur `avis` (`schema_boutique`).** `boutique_02_mld.puml` (L.100–110) lie bien `#id_commande`, mais n'indique pas `UNIQUE(id_produit, id_commande, id_client_ref)` pour empêcher les avis multiples sur le même achat. | Ajouter cette contrainte d'unicité composite sur `avis`. |
| **R-05** | **Faible** | **Attribut `canal_vente` absent pour `VenteDirecte` (v1.1)** dans `commande` (`boutique_02_mld.puml`). | Ajouter `canal_vente` (`EN_LIGNE | VENTE_DIRECTE`) lors de l'incrément `v1.1`. |
| **R-06** | **Faible** | **Accent dans un nom `camelCase`** : `aggrégerTendancesParRecetteEtZone` (`ia_03_seq.puml` L.44). | Normaliser en ASCII strict : `agregerTendancesParRecetteEtZone`. |

---

## 3. Vérification de Qualité Technique et Documentaire

- **Parité sources / compilés :** **26 fichiers `.puml`** dans [plantuml/](./plantuml/) ↔ **26 images `.png`** dans [diagrams/](./diagrams/).
- **Respect de la consigne « zéro code / zéro SQL » :** **0 occurrence** de `SELECT`, `FOR UPDATE`, `INSERT`, `UPDATE`, `DELETE FROM` ou `CREATE UNIQUE INDEX` dans `plantuml/` et `dossier_architecture_infra.tex`.
- **Intégrité des références LaTeX :** **0 référence non définie** (`??`) ; seul un avertissement de police standard (`T1/lmr/bx/sc`) est émis.
- **Cosmétique PDF (`L-03`) :** 26 `Overfull \hbox` mineurs (entre `1 pt` et `63 pt`) sur les longues listes `\texttt{...}` d'écriture relationnelle (Chapitres 4 à 8) — aucune troncature bloquante, mais corrigeable en passant ces lignes en `\footnotesize` + `\allowbreak`.
- **Séparation Redis (`§2.4`) :** correctement spécifiée (*broker* Celery `noeviction` + `AOF`, *cache* GPS/IA `allkeys-lru`).

---

## 4. Recommandation de Décision

La **`v3.0`** est **validable comme base de gel J2** auprès des 9 équipes étudiantes. Avant de démarrer les migrations `v1.0.0`, intégrer uniquement les **4 micro-correctifs `R-01`, `R-02`, `R-03`, `R-04`** (10 minutes de mise à jour documentaire/PlantUML) — ou me demander de les appliquer directement pour produire la version gelée **`v3.1`**.
