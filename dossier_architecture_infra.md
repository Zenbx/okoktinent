# Dossier d'Architecture Technique, d'Infrastructure et de Conception — OkokTinent

---

## Fiche Documentaire

| Élément | Valeur |
|---|---|
| **Type de document** | Dossier descriptif d'architecture d'infrastructure et de conception technique |
| **Projet** | OkokTinent — Boutique en ligne de l'okok (ENSPY · 5GI · Commerce électronique) |
| **Version et date** | `v1.0` · 18 décembre 2026 |
| **État** | **En revue (à valider avant implémentation)** |
| **Documents de référence** | [cdc.pdf](./cdc.pdf) (`DOCUMENTATION_cdc_v2.0`) · [okok_analyse.pdf](./okok_analyse.pdf) |
| **Sources PlantUML compilées** | Répertoire [diagrams/](./diagrams/) |

---

## Chapitre 1 — Contexte, Décisions Structurantes et Justifications

### 1.1 Objectif du document

Le présent document formalise l'architecture logicielle, l'architecture d'infrastructure et la dynamique technique du système **OkokTinent** en amont de toute phase d'implémentation. Il consolide les exigences du cahier des charges ([cdc.pdf](./cdc.pdf)) et du dossier d'analyse ([okok_analyse.pdf](./okok_analyse.pdf)) en intégrant les arbitrages arrêtés pour le pilote :

1. **Socle technologique de base verrouillé :** conteneurisation **Docker**, passerelle **Nginx** et frontend **Angular**.
2. **Rationalisation des microservices :** fusion des domaines *Catalogue* et *Commande* au sein d'un microservice unique **`Boutique`**, afin d'éviter le gaspillage de ressources et la complexité distribuée autour d'un module *Commande* trop mince.
3. **Instance de base de données unique :** déploiement d'une **seule instance PostgreSQL** découpée en **schémas et rôles SQL strictement isolés** par microservice.
4. **Bus asynchrone et cache :** intégration de **Redis** pour la file de tâches asynchrones, le cache temps réel et la révocation courte des jetons.
5. **Intégration du Microservice IA :** pris en charge par une équipe dédiée, modélisé explicitement dans l'infrastructure et les séquences comme **consommateur** et **fournisseur** de données métier.

### 1.2 Justification Élément par Élément de la Pile Technique

| Composant / Décision | Statut | Justification technique et économique (Pilote ENSPY · Latence < 2 s · 40 h/étudiant) |
|---|---|---|
| **Docker & Docker Compose** | **Verrouillé** | Garantit la parité stricte entre les postes des 20–31 développeurs et le serveur pilote, isole les services sur des réseaux virtuels cloisonnés (`edge_net`, `backend_net`, `data_net`) et simplifie les sauvegardes et redémarrages. |
| **Nginx (API Gateway & Reverse Proxy)** | **Verrouillé** | Point d'entrée réseau unique du système : terminaison TLS 1.3 (`OWASP ASVS Niveau 1`), distribution performante des fichiers statiques Angular, routage par préfixe `/api/v1/*`, limitation de débit (*rate limiting*) sur l'authentification et les OTP SMS, et injection de l'en-tête de traçabilité `X-Correlation-ID`. |
| **Angular 17+ (Frontend SPA)** | **Verrouillé** | Framework imposé au projet. L'organisation par composants *standalone* avec chargement paresseux (*lazy loading*) par profil (`Visiteur/Client`, `Fournisseur`, `Livreur`, `Administrateur/Superviseur`) et support bilingue `FR/EN` (`ENF-07`) assure une ergonomie mobile-first fluide (`ENF-06`) sans multiplier les applications frontales. |
| **Instance PostgreSQL 16 Unique (Multi-Schémas)** | **Justifié (arbitrage)** | Déployer 6 ou 7 serveurs PostgreSQL distincts multiplierait inutilement l'empreinte mémoire et le coût d'administration pour un pilote de 4 heures/semaine. **Une instance unique** hébergeant **6 schémas cloisonnés** (`schema_auth`, `schema_boutique`, `schema_paiement`, `schema_livraison`, `schema_notification`, `schema_ia`) avec **6 rôles SQL sans droits croisés** préserve 100 % de l'isolation logique microservices (zéro jointure ou clé étrangère inter-schémas) tout en réduisant la RAM base de données d'environ 75 %. |
| **Fusion `Catalogue + Commande` → Service `Boutique`** | **Justifié par les UC** | Le domaine `Commande` isolé ne porte que 4 cas d'utilisation détaillés, dont 100 % dépendent directement des prix, disponibilités, accompagnements, paniers (`UC-10`) et décrémentations de stock (`ENF-04`) du `Catalogue`. Les regrouper dans **`Boutique`** permet des transactions **ACID locales** lors de la validation du panier, supprime les réservations distribuées complexes et économise un conteneur applicatif ainsi qu'un saut réseau sur le chemin critique (`< 2 s`). |
| **Redis 7 (Cache & Broker)** | **Justifié** | Répond à trois besoins précis non couverts efficacement par PostgreSQL seul : (1) file de messages asynchrone (avec worker Celery) afin que l'envoi de SMS (`UC-01`, `UC-06`, `UC-18`) et la consommation d'événements par l'`IA` ne bloquent jamais la réponse utilisateur ; (2) liste noire courte (`TTL 15 min`) pour révocation immédiate des jetons JWT (`UC-03`, `UC-05`, `UC-07`) ; (3) cache éphémère des positions GPS (`30 s`, `UC-16`) et des résumés catalogue pour l'`IA`. |
| **Django REST Framework (Backend services cœur)** | **Justifié** | Homogénéise le développement des 5 services cœur sur un framework unique maîtrisable en 40 h/étudiant : ORM avec migrations SQL versionnées natives, protection intégrée contre les failles courantes (`OWASP ASVS L1`), hachage `Argon2id` (`ENF-01`), génération de documentation OpenAPI 3.1 (`drf-spectacular`) et gestion fine des verrous PostgreSQL (`select_for_update` pour `ENF-03`). |
| **Microservice IA (Équipe dédiée)** | **Périmètre externe maîtrisé** | Modèle porté par une équipe distincte, exposé en REST et connecté au bus Redis. Il opère en **consommateur** de données catalogue/événements anonymisés et en **fournisseur** de recommandations/réponses, isolé par un *timeout* court (`1,5 s`) et un coupe-circuit (*circuit breaker*) afin qu'aucune indisponibilité du modèle IA ne bloque le parcours de commande. |

---

## Chapitre 2 — Architecture d'Infrastructure et Déploiement

### 2.1 Schéma d'Architecture d'Infrastructure (PlantUML Compilé)

![Architecture d'Infrastructure Cible — OkokTinent](diagrams/01_architecture_infrastructure.png)

*Source PlantUML : [01_architecture_infrastructure.puml](./diagrams/01_architecture_infrastructure.puml)*

### 2.2 Segmentation Réseau Docker et Matrice des Flux

L'hôte Docker isole les conteneurs selon trois réseaux virtuels afin de respecter le principe du moindre privilège ([cdc.pdf](./cdc.pdf) §8.2, `OWASP ASVS L1`) :

| Réseau Docker | Conteneurs membres | Rôle de sécurité |
|---|---|---|
| **`edge_net` (DMZ)** | `Nginx` (ports publics `80/443` uniquement) ↔ Interfaces HTTP des microservices | Seul `Nginx` est exposé à Internet. Aucun microservice, ni PostgreSQL, ni Redis n'est joignable directement depuis l'extérieur. |
| **`backend_net`** | `Auth`, `Boutique`, `Paiement`, `Livraison`, `Notification`, `Microservice IA` | Communications inter-services internes (HTTP/REST avec jetons ou clés internes et `X-Correlation-ID`) et appels sortants contrôlés vers les systèmes externes (MoMo/OM, SMS, Cartographie, LLM). |
| **`data_net`** | Services applicatifs ↔ `PostgreSQL 16` + `Redis 7` | Réseau interne non routé vers l'extérieur. Chaque service ne s'authentifie sur PostgreSQL qu'avec son rôle SQL dédié limité à son propre schéma. |

### 2.3 Dimensionnement Pilote et Exploitation

Grâce à l'instance PostgreSQL unique et à la fusion `Catalogue + Commande`, l'empreinte de l'ensemble de la plateforme pilote reste modérée :

- **Serveur cible recommandé (VPS ou VM universitaire ENSPY) :** 2 à 4 vCPU, **4 à 8 Go de RAM**, 40 à 80 Go de stockage SSD (~8–15 $/mois en VPS, ou 0 $ sur infrastructure ENSPY).
- **Observabilité & Supervision :** chaque microservice expose les sondes `/health/live` (processus actif) et `/health/ready` (connexion à son schéma PostgreSQL + Redis), et journalise chaque requête avec l'identifiant distribué `X-Correlation-ID`.
- **Sauvegardes :** `pg_dump` automatisé par schéma et global quotidiennement, avec rétention chiffrée hors conteneur avant et après les créneaux pilotes du mardi et du jeudi (12 h–14 h).

### 2.4 Protocole d'Échange HTTPS/TLS, CORS Centralisé & Clé d'Application (`ADR-006`, `ADR-007`)

#### ADR-006 — Protocole HTTPS & Établissement des Certificats TLS (`TLS_MODE`)
Le trafic public entre le frontend Angular (quelle que soit son IP) et la passerelle Nginx est chiffré en **TLS 1.2 / 1.3** (`port 443`, HSTS `max-age=31536000; includeSubDomains`) selon le mode configuré (`TLS_MODE`) :
* **`selfsigned` (Pilote / EB Single Instance sans domaine)** : `infra/nginx/entrypoint.sh` génère un certificat RSA 2048 (`/etc/nginx/certs/okok.crt` / `okok.key`) si absent, redirige HTTP `:80` → HTTPS `:443` (tout en servant `/healthz` en `200` direct pour la sonde Elastic Beanstalk et `/.well-known/acme-challenge/` pour une transition Let's Encrypt), et ouvre TCP `443` dans `AWSEBSecurityGroup` (`.ebextensions/03_https_security_group.config`).
* **`certbot` (EC2 autonome avec domaine)** : certificats Let's Encrypt montés dans `/etc/nginx/certs`, renouvelés automatiquement via le défi HTTP-01.
* **`alb` (Production AWS avec domaine personnalisé)** : terminaison TLS gérée par AWS Application Load Balancer + certificat **AWS Certificate Manager (ACM)** renouvelé automatiquement, propagation `X-Forwarded-Proto: https` vers Nginx `:80` (sans boucle 301).
* **Django (`shared/okok_common/settings_helper.py`)** : quand `HTTPS_ENABLED=true`, tous les services appliquent `SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")`, HSTS et cookies `SESSION_COOKIE_SECURE` / `CSRF_COOKIE_SECURE`.

#### CORS Centralisé Nginx (Accès Frontend Multi-IP / Multi-Origine)
La passerelle Nginx gère centralement les requêtes preflight `OPTIONS` (`204 No Content`) et injecte les en-têtes CORS (`Access-Control-Allow-Origin` contrôlé par `CORS_ALLOW_ORIGIN`, défaut `*` en phase d'intégration, `Access-Control-Allow-Headers: Authorization, Content-Type, X-App-Key, Idempotency-Key, X-Correlation-ID, X-Visitor-Token`) de façon uniforme sur l'ensemble des 5 microservices. Aucun cookie cross-site n'étant utilisé (authentification pure par en-têtes), le frontend peut communiquer depuis n'importe quelle adresse IP ou origine autorisée.

#### ADR-007 — Clé d'Application (`X-App-Key`), Bootstrap Admin Seed & Modèle de Menace
* **Contrat HTTP** : toute requête vers `/api/v1/*` doit transporter l'en-tête **`X-App-Key: ok_app_...`** (validé par Nginx via `auth_request /_verify_app_key` → `auth:/internal/app-keys/verify`, mis en cache Redis 60 s puis vérifié dans `schema_auth.application_client` via HMAC-SHA256 + `APP_KEY_PEPPER`). Absence/révocation → `401 Unauthorized` en RFC 7807 `application/problem+json`.
* **Routes exemptées** : `/healthz`, `/health/*`, `/docs*`, `/openapi.json`, `/api/v1/webhooks/*` (signature HMAC opérateur) et `/api/v1/admin/app-keys*` (protégés par JWT `ADMIN`). Avec `APP_KEY_REQUIRED_ON_LOGIN=true`, `/api/v1/auth/login` exige `X-App-Key` (bootstrap initial via `BOOTSTRAP_APP_KEY`, puis création d'une clé dédiée et révocation de `bootstrap`).
* **Compte Administrateur Seed** : `manage.py seed_admin` et `manage.py seed_bootstrap_app_key` s'exécutent de façon idempotente au `postdeploy`. Les secrets générés la première fois sont journalisés une unique fois lors du premier déploiement.
* **Modèle de menace (SPA navigateur vs BFF/SSR)** : dans une application Angular exécutée dans le navigateur, toute `X-App-Key` embarquée dans le bundle JS peut être inspectée via les outils développeur ; elle sert donc à identifier/révoquer l'application cliente, appliquer du filtrage anti-abus et segmenter les accès, mais **ne remplace jamais** le JWT RS256 utilisateur, le RBAC ni le rate limiting Nginx. En architecture SSR/BFF, la clé reste strictement secrète côté serveur Angular.

---

## Chapitre 3 — Regroupement des Cas d'Utilisation par Microservice

### 3.1 Inventaire Consolidé et Répartition par Service

L'analyse croisée de [cdc.pdf](./cdc.pdf) et de [okok_analyse.pdf](./okok_analyse.pdf) permet d'attribuer sans ambiguïté chaque cas d'utilisation à un microservice propriétaire unique :

> **Points de cohérence à corriger dans la version finale de l'Analyse (`okok_analyse.pdf` §2.5) :**
> - La numérotation comporte des doublons (`UC-14` utilisé pour *Supprimer du panier* et *Passer une commande* ; `UC-20` utilisé pour *Donner un avis* et *Supprimer un avis* ; `Cas 22 / UC-21` duplique *Supprimer du panier*).
> - Le scénario de `UC-15` (*Annuler une commande*, p. 42) est resté vide.
> - Les cas `UC-26` (*Saisir le code de remise / terminer livraison*, cité p. 43), `UC-27` (*Signaler un incident*, cité p. 44), `Effectuer un paiement` (`EF-08`), `Consulter le catalogue` (`EF-05`) et `Renouveler le stock` (`ENF-04`) doivent être rédigés dans la section finale.

| Microservice | Cas d'utilisation rattachés (Version 1.0 Pilote) | Cas d'utilisation reportés (v1.1 / v2.0) | Acteurs |
|---|---|---|---|
| **1. `Auth`** | `UC-01` S'inscrire (OTP SMS) · `UC-02` Se connecter · `UC-03` Se déconnecter · `UC-04` Éditer son profil · `UC-05` Supprimer son compte · `UC-06` Créer un compte livreur/fournisseur · `UC-07` Suspendre/supprimer un compte · `UC-08` Mettre à jour un compte · Réactivation de compte & changement de mot de passe provisoire | Gestion préférences avancées (v1.1) · Compte fidélité (v2.0) | Visiteur, Client, Fournisseur, Livreur, Admin |
| **2. `Boutique`** *(Catalogue + Commande)* | **Catalogue :** `UC-09` Créer produit · `UC-10` Supprimer produit (avec retrait des paniers) · `UC-11` Créer menu · `UC-12` Supprimer menu · Consulter catalogue/fiches (`EF-05`) · Éditer produit & renouveler stock (`ENF-04`)<br>**Commande :** `UC-13` Ajouter au panier · `UC-14` Supprimer/modifier panier · `UC-15` Passer une commande · `UC-16` Annuler une commande · Consulter historique (`EF-07`) · Passer commande en préparation / prête | `UC-20` Donner un avis (v1.1) · `UC-21` Modérer un avis (v1.1) · `UC-23` Créer/annuler offre promo (v1.1) · Ventes directes sur place (v1.1) · Marketplace multi-vendeurs (v2.0) | Visiteur, Client, Fournisseur, Préparateur, Admin |
| **3. `Paiement`** | Initier & confirmer paiement en ligne (`MTN MoMo`, `Orange Money`, `Sandbox`) (`EF-08`) · Enregistrer paiement à la livraison · Déclencher/tracer un remboursement (`UC-18`) | Remboursements partiels dédiés (v1.1) · Reversements vendeurs (v2.0) | Visiteur, Client, Livreur, Admin, Opérateurs MoMo/OM |
| **4. `Livraison`** | `UC-17` Suivre une livraison (GPS 30 s) · `UC-18` Accepter une livraison (`ENF-03`) · `UC-19` Annuler une livraison (Admin) · `UC-22` Définir les créneaux horaires · `UC-26` Démarrer & terminer livraison (code remise, scellé, temp >= 60 °C) · `UC-27` Signaler/traiter un incident · Annulation par livreur avec motif | Regroupement en tournées par secteur ENSPY (`cdc.pdf` §2.1, v1.1) · Livraison multi-villes (v2.0) | Client, Visiteur, Livreur, Admin, Service Cartographie |
| **5. `Notification`** | Envoi asynchrone OTP SMS & identifiants provisoires · Alertes stock critique (`ENF-04`) · Notifications statut commande/livraison & file de reprise sur échec (`UC-18` 10a) | Notifications Push Web/Mobile (v1.1) · Notifications WhatsApp automatisées (v2.0) | Tous acteurs, Passerelle SMS |
| **6. `Microservice IA`** *(Équipe dédiée)* | Recommander des recettes / accompagnements au client · Répondre aux questions catalogue (ingrédients, allergènes) · Agréger les événements métier anonymisés (ventes, annulations, incidents) | Prévision de demande mardi/jeudi & personnalisation avancée (v1.1 / v2.0) | Visiteur, Client, Fournisseur, Admin, LLM externe |

### 3.2 Contrat d'Échange du Microservice IA (Consommateur et Fournisseur de Données)

| Rôle du Microservice IA | Flux de données | Protocole & Canal | Données échangées (Sans PII) |
|---|---|---|---|
| **Consommateur de données** *(synchrone / cache)* | `IA` ← `Boutique` | `GET /internal/catalogue/resume` + cache `Redis` (`TTL 120 s`) | Identifiants produits, catégories d'okok, prix en FCFA, disponibilité, accompagnements, allergènes. |
| **Consommateur de données** *(asynchrone)* | `IA` ← `Redis` ← (`Boutique`, `Livraison`) | Événements Pub/Sub ou Stream Redis (`commande.payee`, `livraison.annulee`, `livraison.terminee`) | Articles commandés, quantités, créneau horaire, zone de livraison, motifs d'annulation/incident — **aucun nom, téléphone ni adresse personnelle**. |
| **Fournisseur de données** *(synchrone)* | `Angular / Boutique` ← `IA` | `POST /api/v1/ia/recommendations` (via Nginx, timeout `1,5 s`) | Suggestions structurées (identifiants de plats/accompagnements recommandés, score de pertinence, réponse textuelle FR/EN). |
| **Fournisseur de données** *(analytique, v1.1)* | `Admin / Fournisseur` ← `IA` | `GET /api/v1/ia/forecasts` | Prévisions de volume de portions par recette pour les créneaux suivants. |

---

## Chapitre 4 — Diagrammes de Séquence Techniques

### 4.1 Séquence Technique 1 — Inscription OTP, Connexion JWT RS256 et Révocation Redis (`UC-01`, `UC-02`, `UC-03`)

Ce diagramme décrit la cinématique d'authentification :
- Nginx applique une limite de débit (`10 req/min/IP`) avant d'atteindre `Auth`.
- `Auth` hache le mot de passe en `Argon2id` (`ENF-01`), persiste le compte à l'état `NON_ACTIVE` dans `schema_auth` et dépose la tâche d'envoi SMS dans **Redis** afin de renvoyer `201 Created` immédiatement au client (`< 2 s`) pendant que le worker `Notification` appelle la passerelle SMS.
- Après validation de l'OTP (max 3 essais), `Auth` délivre un **Access JWT (RS256, 15 min)** vérifiable localement par les autres services et un **Refresh Token (30 min d'inactivité)**.
- Lors d'une déconnexion (`UC-03`) ou suspension (`UC-05`, `UC-07`), l'identifiant du jeton (`jti`) est inscrit en liste révoquée dans **Redis** (`EX 900s`).

![Séquence Technique 1 — Auth, OTP, JWT RS256 et Redis](diagrams/02_seq_auth_jwt_redis.png)

*Source PlantUML : [02_seq_auth_jwt_redis.puml](./diagrams/02_seq_auth_jwt_redis.puml)*

---

### 4.2 Séquence Technique 2 — Boutique, Microservice IA (Fournisseur/Consommateur) et Paiement (`UC-13`, `UC-15`, `EF-08`)

Ce diagramme met en évidence trois propriétés architecturales majeures :
1. **Rôle bidirectionnel du Microservice IA :** en phase de sélection, l'`IA` **consomme** les données catalogue de `Boutique` (via cache `Redis` ou endpoint interne sans PII) et **fournit** des suggestions au client sous contrainte de *timeout* (`1,5 s`). Après confirmation du paiement, `Boutique` publie `commande.payee` sur `Redis`, que l'`IA` **consomme** de façon asynchrone.
2. **Transaction ACID locale dans `Boutique` :** la vérification du stock, le contrôle anti-modification de prix (`UC-15` 5d), le recalcul autoritaire du total en FCFA et la réservation du stock s'exécutent dans une seule transaction sur `schema_boutique` (bénéfice direct de la fusion `Catalogue + Commande`).
3. **Paiement idempotent :** l'en-tête `Idempotency-Key` et le webhook signé HMAC garantissent qu'un paiement échoué ou dupliqué ne valide jamais la commande (`EF-08`).

![Séquence Technique 2 — Boutique, IA et Paiement](diagrams/03_seq_commande_paiement_ia.png)

*Source PlantUML : [03_seq_commande_paiement_ia.puml](./diagrams/03_seq_commande_paiement_ia.puml)*

---

### 4.3 Séquence Technique 3 — Attribution Exclusive Livreur (`ENF-03`), Suivi GPS 30 s et Remise (`UC-16`, `UC-17`, `UC-26`)

Ce diagramme garantit le respect des exigences opérationnelles de livraison :
- **Exclusivité stricte (`ENF-03`) :** lorsque deux livreurs acceptent simultanément la même course, le verrou SQL `SELECT ... FOR UPDATE NOWAIT` combiné à l'index unique partiel `uq_livreur_une_course_active` sur `schema_livraison` attribue la course au premier et renvoie `409 Conflict` au second.
- **Suivi temps réel léger :** la position GPS rafraîchie toutes les 30 s (`UC-16`) est lue depuis `Redis` (`gps:livraison:{id}`) afin d'éviter de surcharger PostgreSQL en lectures répétées, et la clé Redis est supprimée dès la remise validée (`UC-16` étape 8).
- **Preuve physique :** la clôture exige le code PIN client (`UC-26`), l'état d'intégrité du scellé et la température à l'arrivée (`cdc.pdf` §4.5).

![Séquence Technique 3 — Attribution Exclusive ENF-03, GPS et Remise](diagrams/04_seq_livraison_enf03_gps.png)

*Source PlantUML : [04_seq_livraison_enf03_gps.puml](./diagrams/04_seq_livraison_enf03_gps.puml)*

---

### 4.4 Séquence Technique 4 — Annulation Admin, Remboursement, Retry Notification et Consommation IA (`UC-18`)

Ce diagramme couvre la gestion des anomalies d'exécution :
- Libération atomique du livreur et du créneau réservé dans `Livraison`, synchronisation du statut et du stock dans `Boutique`.
- Demande de remboursement auprès de l'opérateur via `Paiement` avec passage automatique en état **`REMBOURSEMENT_MANUEL`** en cas d'indisponibilité de la passerelle (`UC-18` 8a).
- Publication de l'événement `livraison.annulee` dans `Redis`, consommé en parallèle par `Notification` (avec file de reprise exponentielle en cas d'échec SMS, `UC-18` 10a) et par le **`Microservice IA`** pour ajuster ses métriques d'incidents par zone et créneau.

![Séquence Technique 4 — Annulation, Remboursement, Retry et IA](diagrams/05_seq_annulation_remboursement_ia.png)

*Source PlantUML : [05_seq_annulation_remboursement_ia.puml](./diagrams/05_seq_annulation_remboursement_ia.puml)*

---

## Chapitre 5 — Diagramme d'Activité Bout-en-Bout (Chaîne Numérique et Chaîne Physique)

Le diagramme d'activité ci-dessous relie les cinq couloirs de responsabilité (`Client / Visiteur`, `Boutique & Paiement`, `Fournisseur / Préparateur`, `Livreur Mototaxi` et `Administrateur`) en intégrant les contrôles qualité alimentaires du cahier des charges ([cdc.pdf](./cdc.pdf) §4.5 et §7) : portion de **250 g nets**, barquette étanche inviolable, séparation des sachets de sucre, contrôle de température **>= 60 °C**, transport en caisson isotherme et isolement strict des repas non conformes en cas d'incident.

![Diagramme d'Activité Bout-en-Bout — OkokTinent](diagrams/06_act_commande_chaine_chaud.png)

*Source PlantUML : [06_act_commande_chaine_chaud.puml](./diagrams/06_act_commande_chaine_chaud.puml)*

---

## Chapitre 6 — Synthèse du Modèle de Données Versionné & Points de Validation

### 6.1 Organisation des Schémas sur l'Instance PostgreSQL Unique

| Schéma PostgreSQL | Rôle SQL exclusif | Tables principales `v1.0.0` (MVP) | Extensions incrémentales `v1.1.0` / `v2.0.0` |
|---|---|---|---|
| **`schema_auth`** | `svc_auth` | `UserAccount` (multi-rôles), `OtpVerification`, `RefreshToken`, `ActivityAuditLog` | Préférences notif (`v1.1`) · Fidélité (`v2.0`) |
| **`schema_boutique`** | `svc_boutique` | `Fournisseur`, `Menu`, `Produit`, `Accompagnement`, `Supplement`, `Panier`, `LignePanier`, `Commande` (`client_id` nullable), `LigneCommande`, `LigneCommandeSupplement`, `CommandeHistorique` | `Avis`, `OffrePromotionnelle`, `VenteDirecte` (`v1.1`) · Multi-vendeurs (`v2.0`) |
| **`schema_paiement`** | `svc_paiement` | `Paiement` (`idempotency_key`, `devise='XAF'`), `JournalTransaction` | `Remboursement` (`v1.1`) · `Payout` vendeur (`v2.0`) |
| **`schema_livraison`** | `svc_livraison` | `ZoneLivraison`, `CreneauHoraire`, `Livreur`, `Livraison` (index unique `ENF-03`, `temp >= 60 °C`), `PositionLivreur`, `IncidentLivraison` | `TourneeLivraison` (`v1.1`) · `Ville` (`v2.0`) |
| **`schema_notification`** | `svc_notification` | `NotificationTemplate` (FR/EN), `Notification` (`event_id` unique, nb tentatives) | Templates Push / WhatsApp (`v1.1` / `v2.0`) |
| **`schema_ia`** | `svc_ia` | Cache et journaux techniques anonymisés gérés selon contrat avec l'équipe IA | Modèles de prévision de charge (`v1.1` / `v2.0`) |

### 6.2 Points de Relecture à Valider Avant Implémentation

1. **Validation de la topologie à 6 composants applicatifs (`5 services cœur + Microservice IA`)** sur **1 instance PostgreSQL multi-schémas** et **1 instance Redis**.
2. **Validation du contrat d'échange du Microservice IA** avec l'équipe IA (format JSON des recommandations, topics/événements Redis consommés, garantie d'absence de PII et *timeout* `1,5 s`).
3. **Correction des anomalies mineures du cahier d'analyse** (`UC-14`/`UC-20` en doublon, scénario `UC-15` vide, ajout `UC-26`/`UC-27`) lors de la consolidation du document final.
