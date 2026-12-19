# Revue Critique & Audit Architectural — OkokTinent `v2.0`

**Périmètre audité :**
- [dossier_architecture_infra.pdf](./dossier_architecture_infra.pdf) (source LaTeX `v2.0`, 831 lignes)
- Sources PlantUML : [plantuml/](./plantuml/) (`00_infra` à `06_ia`)
- Référentiels : [cdc.pdf](./cdc.pdf) (`DOCUMENTATION_cdc_v2.0`) · [okok_analyse.pdf](./okok_analyse.pdf)

> **Verdict de revue : VALIDATION SOUS RÉSERVES (Conditional Go)**
> La structure de la `v2.0` est solide et pragmatique (fusion `Boutique`, PostgreSQL mono-instance multi-schémas, séparation claire des réseaux Docker, intégration propre du `Microservice IA`). Toutefois, **4 défauts critiques / bloquants** (cohérence commande–créneau–paiement, contrainte unique `Notification`, politique *fail-open/fail-closed* Redis sur JWT, et sécurité des routes internes `/internal/*`) ainsi que **l'absence de stratégie de sauvegarde/RPO-RTO et d'ADRs formels** doivent être corrigés **avant le gel d'architecture et le démarrage de l'implémentation**.

---

## 1. Synthèse des Exigences Auditées (Couverture `cdc.pdf` & `okok_analyse.pdf`)

| Dimension | Couvert en `v2.0` ? | Observation d'audit |
|---|---|---|
| Périmètre fonctionnel MVP (`EF-01`..`EF-09`, `EF-11`, `EF-12`) | **Partiel** | Promotions (`EF-12`) et créneaux horaires (`EF-11`) sont bien intégrés ; manquent encore les endpoints de lecture `GET /commandes` / `GET /commandes/{id}` (`EF-07`) et le lien vers la vérification PIN côté `Boutique`. |
| Performance `< 2 s` (`cdc.pdf` §8.1) | **Partiel** | Non déclinée en budget de latence par saut réseau (ex. p95 Nginx + Auth/Redis + Boutique + Livraison + IA). |
| Disponibilité pilote mar/jeu 12 h–14 h (`cdc.pdf` §8.3) | **Lacunaire** | Aucun SLA chiffré, aucun RPO/RTO et aucune procédure de sauvegarde/restauration dans la `v2.0`. |
| Sécurité `OWASP ASVS Niveau 1` (`cdc.pdf` §8.2) | **Partiel** | Bon socle réseau/TLS/JWT/sans-PII IA, mais plusieurs lacunes de niveau 1 (routes `/internal/*`, anti-rejeu webhook, blocage anti-bruteforce par compte, PIN brute-force, secrets). |
| Traçabilité & Concurrence (`ENF-02`, `ENF-03`, `ENF-04`) | **Partiel** | Bonne abstraction métier dans `Livraison` ; défaut de compensation inter-services entre `Boutique`, `Livraison` et `Paiement`. |

---

## 2. Constats Détaillés Classés par Sévérité (avec Preuves)

### 2.1 Critiques (Bloquants avant implémentation)

| ID | Constat | Preuve exacte | Impact | Action corrective requise (conception) |
|---|---|---|---|---|
| **C-01** | **Absence de compensation et d'expiration TTL sur réservation stock/créneau** | `boutique_03_seq.puml` (L.43–49) | Si `reserverPlaceCreneau` échoue après la création de commande, ou si le client abandonne sans payer, du stock et des places de créneaux restent bloqués indéfiniment (perte de ventes sur les créneaux courts 12 h–14 h). | Spécifier explicitement (1) l'ordre transactionnel avec **compensation** en cas d'échec de réservation créneau, et (2) une **durée d'expiration de réservation** (ex. 15 min pour paiement en ligne non confirmé) libérant automatiquement stock et place de créneau. |
| **C-02** | **Risque de paiement encaissé sans commande confirmée** | `paiement_03_seq.puml` (L.32–36) | Si `confirmerPaiementCommande` vers `Boutique` échoue (timeout/redémarrage) après réception du webhook opérateur réussi, le client est **débité mais la commande reste `EN_ATTENTE_PAIEMENT`**. | Introduire un mécanisme de **persistance locale d'événement sortant (*Outbox*)** ou une file de reprise garantie dans `Paiement` + une tâche périodique de réconciliation entre `Paiement` et `Boutique`. |
| **C-03** | **Contrainte `UNIQUE` erronée sur `Notification.idEvenementSource`** | `notif_02_mcd.puml` (L.27) | Un même événement métier (ex. `livraison.annulee` dans `UC-18`) doit notifier **plusieurs destinataires** (client **et** livreur) et potentiellement sur plusieurs canaux (SMS **et** in-app). L'unicité sur `idEvenementSource` seul bloquera la 2ᵉ notification ! | Remplacer par une contrainte d'unicité composite : **`(idEvenementSource, canal, contactDestinataire)`**. |
| **C-04** | **Routes internes non isolées explicitement de la passerelle publique Nginx** | `dossier_architecture_infra.tex` (L.248–250) | Les endpoints publics et les endpoints inter-services (`confirmerPaiementCommande`, `obtenirCatalogueAnonymise`, `verifierCodeRemiseClient`) partagent le port `8000` sans règle explicite d'interdiction d'accès externe sur `/internal/*` au niveau de Nginx. | Ajouter en §2.2.1 et §2.2.2 la règle stricte : Nginx **rejette (`403`/`404`) toute requête externe ciblant `/internal/*`**, et définir un mécanisme d'authentification inter-services signé (mTLS ou jeton de service à courte durée). |

### 2.2 Élevés (À corriger avant gel documentaire)

| ID | Constat | Preuve exacte | Impact | Action corrective requise |
|---|---|---|---|---|
| **H-01** | **Politique *fail-open* vs *fail-closed* absente pour la révocation JWT dans Redis** | `dossier_architecture_infra.tex` (L.231, L.254) | Chaque requête authentifiée dépend alors de Redis pour vérifier la liste noire. En cas de panne Redis, l'architecture ne précise pas si le trafic est bloqué (`503`, perte de disponibilité totale) ou autorisé (risque qu'un compte suspendu reste actif jusqu'à 15 min). | Trancher et documenter dans un ADR : pour le pilote, adopter un mode **dégradé maîtrisé** (ex. *fail-open* sur lectures publiques/catalogue, *fail-closed* sur opérations sensibles admin/paiement/annulation) ou réduire la durée de vie de l'Access Token (5–10 min). |
| **H-02** | **Incohérences d'endpoints REST dans `Boutique`** | `dossier_architecture_infra.tex` (L.447–455) | (a) `GET / POST /commandes/{id}/annuler` : **violation HTTP** (`GET` ne doit jamais modifier l'état pour annuler). (b) **`GET /commandes` et `GET /commandes/{id}` sont absents** malgré `EF-07`. (c) `POST /commandes/{id}/verify-pin` (utilisé par `Livraison`) n'est pas documenté. | Corriger en `POST /commandes/{id}/annuler`, ajouter `GET /commandes` (paginé) et `GET /commandes/{id}`, et ajouter un sous-tableau **Endpoints internes (`/internal/...`)** sous chaque microservice concerné. |
| **H-03** | **Disparition de la stratégie de sauvegarde, restauration et RPO/RTO** | `dossier_architecture_infra.tex` (Ch. 2, L.261–295) | La stratégie de sauvegarde/restauration (`pg_dump`), pourtant présente dans la `v1.0` et exigée comme livrable par `cdc.pdf` §10.2, a disparu de la `v2.0`. Aucun **RPO/RTO** n'est défini. | Réintroduire une section **Résilience, Sauvegardes et Reprise d'activité** avec objectifs mesurables (ex. **RPO ≤ 15 min** pendant les créneaux pilotes / **24 h** hors créneau, **RTO ≤ 30 min**) et test de restauration obligatoire avant la recette du 5 janv. 2027. |
| **H-04** | **Dimensionnement RAM/Disque optimiste sur 4 Go sans marge build/rollback** | `dossier_architecture_infra.tex` (L.267–294) | L'addition (1,64 Go min / 3,46 Go pic) est mathématiquement exacte, mais **3,46 Go pic sur 4 Go RAM** ne laisse que ~540 Mo de marge : un build Docker sur le serveur ou un pic de connexions peut déclencher l'**OOM Killer Linux** et abattre PostgreSQL. Le disque ignore aussi le cache de build et la rétention de 2 versions d'images pour rollback (+2 à 4 Go). | Documenter explicitement : **4 Go RAM uniquement si builds externalisés en CI + 2 Go de swap** ; **8 Go RAM / 4 vCPU / 60 Go SSD** comme recommandation pilote sûre. |
| **H-05** | **Lacunes de modélisation dans les MCD `Boutique` et `Auth`** | `boutique_02_mcd.puml` (L.78–88, L.108–140, L.166) ; `auth_02_mcd.puml` (L.19–33) | (a) `OffrePromotionnelle` n'a pas de relation vers `Menu` alors que `UC-23` cible *« produits ou menus »*. (b) `LigneCommande` n'a pas `montantRemiseLigne`, rendant la remise par ligne non traçable si la promo change. (c) `Avis` a `achatVerifie` sans `idCommandeRef` (risque de faux avis/doublons). (d) `CompteUtilisateur` n'a pas de champs de verrouillage temporaire (`tentativesEchecConnexion`, `bloqueJusqua`) pour `UC-05` 5c (blocage 15 min après 3 erreurs). | Enrichir les MCD concernés avant migration `v1.0` et documenter les contraintes métier d'unicité (`ENF-03` sur `Livraison`, anti-chevauchement sur `CreneauHoraire`). |

### 2.3 Moyens & Faibles (Améliorations qualité et conformité)

| ID | Constat | Preuve exacte | Recommandation |
|---|---|---|---|
| **M-01** | **Webhooks paiement sans anti-rejeu** | `dossier_architecture_infra.tex` (L.532–534) | Ajouter `timestamp` signé (fenêtre de tolérance 5 min) + identifiant d'événement opérateur unique (`provider_event_id`) en plus de `X-Signature-HMAC`. |
| **M-02** | **Risque de force brute sur le code de remise (`PIN`, `UC-26`) et le suivi visiteur (`UC-16`)** | `dossier_architecture_infra.tex` (L.624–626) | Imposer une limite de tentatives sur `/terminer` (ex. max 5 essais PIN puis blocage + alerte Admin) et un *rate limit* strict sur `/livraisons/{id}/suivi` pour empêcher l'énumération `reference + telephone`. |
| **M-03** | **Politique de secrets et hygiène des logs non spécifiée** | `dossier_architecture_infra.tex` (Ch. 2.2.1) | Documenter : interdiction de commiter `.env`, rotation des clés RSA JWT, et masquage systématique des PII/OTP/jetons dans les logs Nginx et applicatifs (avec `X-Correlation-ID` seul). |
| **M-04** | **Couverture partielle du `timeout 1,5 s` IA sur réseau Cameroun** | `ia_03_seq.puml` ; `dossier_architecture_infra.tex` (L.195) | Un appel HTTPS vers une API LLM hébergée en Europe/US consomme déjà 250–600 ms de latence réseau avant inférence. Le repli local sera sollicité souvent : prévoir une métrique dédiée (`tauxRepliLocal`) et vérifier que le client n'est jamais bloqué. |
| **M-05** | **Section 3 du diagramme `auth_03_seq.puml` incomplète** | `auth_03_seq.puml` (L.38–45) | L'intitulé mentionne *« Vérification de rôle et révocation »* mais le scénario n'illustre que la déconnexion, sans appel `verifierAutorisationRole` ni chemin d'erreur `401`/`403` (compte suspendu). |
| **L-01** | **Absence de politique de pagination et d'erreurs RFC 7807 globale** | `dossier_architecture_infra.tex` (Ch. 3–8) | `cursor`/`limit` n'est mentionné que sur `/produits` et `/notifications`. Uniformiser pagination par curseur et format `application/problem+json` (RFC 7807) en convention transverse dès le début du Chapitre 3. |
| **L-02** | **Unicité manquante sur `PrevisionDemande` et `idLivraison` / zone de tournée** | `ia_02_mcd.puml` ; `livraison_02_mcd.puml` (L.47–62) | Ajouter une règle d'unicité `(idProduitRef, dateCible, creneauLibelle)` sur `PrevisionDemande` et la règle métier imposant que la zone d'une `Livraison` corresponde à celle de sa `TourneeLivraison`. |
| **L-03** | **6 avertissements `Overfull \hbox` mineurs dans le log LaTeX** | Compilation `dossier_architecture_infra.tex` (L.248–256, L.508) | Quelques mots longs dépassent de 0,6 à 31 pt dans les cellules étroites du tableau des ports (`HTTP/1.1` / `X-Correlation-ID`). Un léger ajustement de césure rendra la mise en page 100 % propre. |

---

## 3. Matrice des Exigences Non Fonctionnelles (NFR Checklist)

| Catégorie | Cible recommandée (Pilote ENSPY) | État dans `v2.0` | Écart à combler |
|---|---|---|---|
| **Performance** | API lecture `< 300 ms` p95 · Checkout `< 1,5 s` p95 · Page `< 2 s` (`cdc.pdf` §8.1) | Seul le seuil global `< 2 s` est cité | Définir les budgets par service + timeout stricts inter-services (`0,5–1,5 s`). |
| **Scalabilité** | Pilote : 100–300 utilisateurs simultanés en pic (mar/jeu 12 h–14 h), ~20–50 req/s | Non chiffré | Documenter les hypothèses de charge pour valider Gunicorn (2 workers × 5 services) et PostgreSQL (60 connexions). |
| **Disponibilité** | **99,5 %** sur les créneaux pilotes (mar/jeu 12 h–14 h), tolérance maintenance hors créneau | Qualitatif seulement (`cdc.pdf` §8.3) | Fixer fenêtre de maintenance hors mardi/jeudi 12 h–14 h et procédure de bascule rapide. |
| **Fiabilité (RPO / RTO)** | **RPO ≤ 15 min** (en créneau) / 24 h (hors créneau) · **RTO ≤ 30 min** | **Absent** | Ajouter WAL archiving ou `pg_dump` rapproché + test de restauration documenté. |
| **Sécurité** | **OWASP ASVS Niveau 1** (`cdc.pdf` §8.2) | Partiellement justifié | Fermer C-04, H-01, M-01, M-02, M-03 avant recette du 5 janv. 2027. |
| **Observabilité** | Logs JSON corrélés (`X-Correlation-ID`), métriques 5xx/latence/repli IA, sondes `/health/*` | Sondes et Correlation ID prévus (v1.0), absents de la section 2 de la v2.0 | Réintégrer l'exigence de logs structurés centralisés et alertes (ex. indisponibilité PostgreSQL/SMS/taux 5xx). |
| **Coût** | **0 $** (VM ENSPY) ou **12–25 $/mois** (VPS 8 Go RAM / 60 Go SSD) | 8–15 $/mois cité pour 4–8 Go | Réviser à **12–25 $/mois** pour couvrir **8 Go RAM** et stockage sauvegardes externes hors hôte. |

---

## 4. Analyse des Modes de Panne (*Failure Modes*)

| Composant en panne | Type de panne | Impact utilisateur | Stratégie d'atténuation & dégradation gracieuse |
|---|---|---|---|
| **Hôte Docker unique** | Panne matérielle / coupure réseau VPS | **Panne totale (SPOF)** | Sauvegardes chiffrées externes hors hôte + procédure de redéploiement automatisée sur VM de secours (`RTO ≤ 30 min`) + maintien possible de la vente directe manuelle (`cdc.pdf` §2.1). |
| **Nginx Gateway** | Arrêt conteneur / cert TLS expiré | **Panne totale** | Politique de redémarrage automatique Docker + renouvellement TLS automatisé + alerte d'expiration 15 jours avant. |
| **PostgreSQL 16 (instance unique)** | Arrêt moteur / disque plein / OOM | **Panne totale (SPOF)** | Limite de connexions par rôle `svc_*`, alerte disque à 75 %, rotation logs Docker, `pg_dump` testé + séparation sur disque dédié si possible. |
| **Redis 7** | Crash / mémoire pleine (`maxmemory`) | SMS en attente, cache GPS/IA absent, risque sur révocation JWT | Activer persistance **AOF**, définir politique d'éviction sur caches (`allkeys-lru` uniquement sur une base Redis séparée du broker Celery — **ne jamais évincer les tâches Celery !**), et stratégie *fail-open/closed* explicite (H-01). |
| **MTN MoMo / Orange Money** | Timeout / 5xx / webhook perdu | Paiements en ligne suspendus | Circuit breaker + bascule automatique vers **Sandbox** (en recette) ou **paiement à la livraison** + réconciliation périodique des transactions `EN_ATTENTE`. |
| **Passerelle SMS** | Panne / latence / crédit épuisé | OTP retardé, alertes non reçues | File de reprise exponentielle (déjà prévue) + notification **in-app** systématique + alerte exploitation si `ECHEC_DEFINITIF`. |
| **Service Cartographie** | Indisponibilité / quota atteint | ETA et carte indisponibles | Afficher la dernière position GPS connue avec horodatage et le statut textuel seul (`UC-16` 5e). |
| **LLM externe / Microservice IA** | Latence > 1,5 s / panne | Pas de suggestion IA personnalisée | **Aucun impact sur le parcours commande** : repli local automatique vers top ventes / accompagnements compatibles. |

> **Détail critique sur Redis (Mode de panne souvent oublié) :**
> `v2.0` utilise une **unique instance Redis** pour la **file asynchrone Celery** (qui ne doit *jamais* perdre un message) **ET** pour des **caches éphémères** (GPS, catalogue IA) qui acceptent l'éviction. Si `maxmemory` est atteint avec une politique `allkeys-lru`, Redis supprimera silencieusement des messages de notification/OTP ! **Mitigation :** utiliser `noeviction` sur la base/instance broker, avec des TTL courts stricts sur toutes les clés de cache et de révocation JWT (ou deux bases logiques / conteneurs Redis ultra-légers ~20 Mo chacun).

---

## 5. Stratégie de Scalabilité (Pilote → Croissance → Post-Pilote)

| Palier | Volume cible | Évolution architecturale sans refonte |
|---|---|---|
| **Palier 1 : Pilote ENSPY (1×)** | 1 zone, 2×2 h/semaine, ~100–300 utilisateurs actifs | Architecture `v2.0` actuelle sur **1 VPS (4 vCPU, 8 Go RAM, 60 Go SSD)** + sauvegardes externes + CI/CD externe pour les builds. |
| **Palier 2 : Campus élargi (10×)** | Plusieurs facultés/quartiers, ouverture quotidienne | Séparer PostgreSQL et Redis sur un **2ᵉ nœud/service managé** avec réplica de lecture pour `Boutique` ; passer `Boutique` à 2–3 instances derrière Nginx ; isoler Redis Broker et Redis Cache. |
| **Palier 3 : Multi-villes (`v2.0`, 100×)** | Plusieurs villes, marketplace multi-vendeurs, mobile natif | Extraire chaque schéma SQL (`schema_*`) en **instance PostgreSQL dédiée** par simple export + changement de chaîne de connexion (bénéfice direct du cloisonnement par schémas !), orchestrateur managé (ECS/Kubernetes) et CDN devant Angular/médias. |

---

## 6. Décisions d'Architecture Formelles (ADRs)

### ADR-001 : Instance PostgreSQL 16 unique avec isolation par schémas et rôles SQL
- **Statut :** Accepté (sous réserve C-03, H-03, H-05)
- **Contexte :** Le pilote dispose de ressources limitées (budget étudiant / VM ENSPY, 4 h/semaine d'ouverture) mais exige une séparation logique stricte entre microservices.
- **Décision :** Utiliser **1 instance PostgreSQL 16** hébergeant **6 schémas cloisonnés** (`schema_auth`, `schema_boutique`, `schema_paiement`, `schema_livraison`, `schema_notification`, `schema_ia`) et **6 rôles SQL exclusifs** sans droits croisés ni clés étrangères inter-schémas.
- **Alternatives considérées :** 6 instances managées (~100–180 $/mois, surdimensionné) ; 1 schéma unique partagé (couplage fort, perte des frontières microservices).
- **Conséquences :**
  - *Positif :* ~75 % d'économie RAM, sauvegardes centralisées, extraction future par schéma triviale.
  - *Négatif :* SPOF moteur unique ; nécessite un plafond de connexions par rôle et une surveillance disque/OOM stricte.
  - *Neutre :* Migrations indépendantes maintenues par microservice.

### ADR-002 : Fusion `Catalogue` + `Commande` dans le microservice `Boutique`
- **Statut :** Accepté
- **Contexte :** `Commande` isolé ne regroupe que 4 cas d'utilisation majeurs, tous fortement couplés aux données temps réel (`ENF-04`, prix, promotions, paniers `UC-10`) de `Catalogue`.
- **Décision :** Fusionner `Catalogue` et `Commande` dans **`Boutique`** tout en conservant des packages internes distincts (`gestionMenus`, `gestionProduitsStocks`, `gestionPromotions`, `gestionAvis`, `gestionPanier`, `gestionCommandes`).
- **Alternatives considérées :** Séparation stricte en 7 microservices (surcoût RAM/latence et sagas distribuées de réservation stock).
- **Conséquences :**
  - *Positif :* Transactions ACID locales sur panier/commande/stock, gain direct sur le SLA `< 2 s`, 1 conteneur de moins.
  - *Négatif :* Déploiement couplé du catalogue (lecture) et des commandes (écriture).

### ADR-003 : Authentification JWT RS256 et politique de dégradation Redis
- **Statut :** Proposé (à valider pour fermer H-01)
- **Contexte :** Réduire les appels synchrones vers `Auth` tout en permettant la révocation lors d'une déconnexion (`UC-03`) ou suspension (`UC-05`, `UC-07`).
- **Décision :** `Auth` signe des jetons d'accès **RS256** de courte durée (**10–15 min**) ; vérification locale par clé publique dans chaque service + contrôle liste noire Redis avec politique explicite : ***fail-closed*** sur actions critiques (`Paiement`, `Admin`, `Livraison/annuler`, `Auth/staff`), ***fail-open*** temporaire sur lectures non sensibles si Redis est indisponible.
- **Alternatives considérées :** Introspection synchrone systématique vers `Auth` (SPOF + latence) ; JWT pur sans révocation (compte suspendu actif jusqu'à expiration).
- **Conséquences :** Meilleur compromis disponibilité/sécurité sous `OWASP ASVS L1` ; nécessite la rotation documentée des clés RSA.

### ADR-004 : Cohérence inter-services par événements persistés (*Outbox*), expiration TTL et réconciliation
- **Statut :** Proposé (à valider pour fermer C-01 et C-02)
- **Contexte :** L'absence de transactions distribuées entre `Boutique`, `Livraison` et `Paiement` expose à des réservations fantômes et à des paiements non reflétés sur la commande.
- **Décision :** Appliquer trois invariants : (1) compensation synchrone si la réservation de créneau échoue ; (2) expiration automatique des réservations non payées (TTL 15 min) ; (3) persistance fiable de tout événement critique (`paiement.reussi`, `commande.payee`, `livraison.annulee`) avant publication Redis + tâche périodique de réconciliation.
- **Alternatives considérées :** Two-Phase Commit / 2PC (inadapté au HTTP/REST) ; Kafka (complexité opérationnelle disproportionnée pour 40 h/étudiant).
- **Conséquences :** Résilience élevée aux pannes partielles sans introduire de lourd bus distribué.

### ADR-005 : Isolation et anonymisation stricte du `Microservice IA`
- **Statut :** Accepté
- **Contexte :** Le `Microservice IA` est géré par une équipe dédiée et s'appuie sur un modèle LLM externe hors contrôle opérationnel d'OkokTinent.
- **Décision :** Contrat sans PII (aucun nom, téléphone, adresse), consommation via cache catalogue Redis (`TTL 120 s`) + événements métier anonymisés, *timeout* strict (`1,5 s`) et moteur de repli local systématique.
- **Alternatives considérées :** Appel direct synchrone depuis le tunnel de commande (risque de panne bloquante et latence > 2 s) ; envoi de profils complets au LLM (risque confidentialité/ASVS).
- **Conséquences :** Zéro impact sur le chiffre d'affaires en cas de panne LLM ; surveillance recommandée du taux de repli local.

---

## 7. Plan d'Actions Priorisé Avant Implémentation

1. **[Bloquant — Immédiat]** Corriger les 4 points critiques : `C-01` (expiration TTL + compensation stock/créneau), `C-02` (Outbox/réconciliation paiement), `C-03` (unicité composite `notif_02_mcd.puml`), `C-04` (blocage `/internal/*` dans Nginx + auth inter-services).
2. **[Élevé — Avant gel J2]** Trancher `H-01` (politique Redis JWT), corriger `H-02` (`POST /commandes/{id}/annuler`, ajouter `GET /commandes` & `GET /commandes/{id}` + tableau `/internal/*`), réintégrer `H-03` (sauvegarde/restauration + RPO/RTO), ajuster `H-04` (recommandation 8 Go RAM / CI externe + séparation politique d'éviction Redis), et compléter `H-05` (promos par menu, verrouillage compte `Auth`, `idCommandeRef` sur `Avis`).
3. **[Moyen — Avant recette 5 janv. 2027]** Fermer `M-01`..`M-05` (anti-rejeu webhook, limites PIN/suivi visiteur, politique secrets/masquage PII logs, suivi taux de repli IA, complétude `auth_03_seq.puml`).
