# Cahier de Développement Backend — OkokTinent (`v4.1`)

Ce document accompagne [dossier_architecture_infra.pdf](./dossier_architecture_infra.pdf) et décrit l'implémentation réelle livrée dans le dossier racine [okoktinent/](./okoktinent/).

## 1. Périmètre implémenté vs exclusions assumées
- **Implémenté (`okoktinent/`) :**
  - Infrastructure locale Docker (`docker-compose.yml`, Nginx API Gateway avec 429 Problem+JSON, PostgreSQL 16 + `init.sql` + `create_ia_views.sql`, double Redis `redis-broker` AOF/`noeviction` + `redis-cache` `allkeys-lru`).
  - Bibliothèque transverse `shared/okok_common/` (RFC 7807 + parseurs stricts, JWT RS256 + `ADR-003` *fail-closed/open* + révocation utilisateur immédiate, RBAC, `X-Correlation-ID`, masquage PII logs `M-03`, pagination curseur, bus Redis, client `/internal/*`).
  - **5 microservices Django 5 / DRF** (`auth`, `boutique`, `paiement`, `livraison`, `notification`) alignés sur les MLD `v4.1` avec migrations (`0001_initial.py` + `0002_compteutilisateur_adresse.py`), consommateurs/tâches (`consume_events`, `expire_orders`, Celery `--beat`) et suites de tests complètes (`tests.py`).
  - **Documentation API & Guide Frontend Angular** : un `README.md` détaillé par microservice (`services/<service>/README.md`) + [okoktinent/FRONTEND_GUIDE.md](./okoktinent/FRONTEND_GUIDE.md).
- **Exclus volontairement :**
  - **Code Frontend Angular** (non codé dans ce lot ; toute l'interface contractuelle et TypeScript est fournie à l'équipe frontend).
  - **Module IA** (aucun code applicatif ni consommation HTTP/Redis : uniquement les 4 vues PostgreSQL RO sans PII `vue_ia_catalogue`, `vue_ia_ventes_anonymes`, `vue_ia_avis_produits`, `vue_ia_creneaux_zones` sous le rôle `ia_readonly`).
  - **Exécution des tests en environnement complet et déploiement sur instance EC2** (à exécuter par l'équipe dédiée).

## 2. État des vérifications locales effectuées
- `py_compile` sur les **88 fichiers Python** de `okoktinent/` : **0 erreur de syntaxe**.
- `docker compose config --quiet` dans `okoktinent/` : **valide (code 0)**.
- `pdflatex` double passe sur [dossier_architecture_infra.tex](./dossier_architecture_infra.tex) et [guide_collaboration_github.tex](./guide_collaboration_github.tex) : compilation propre.
- *Remarque :* l'exécution directe de `make test-all` sur l'hôte nécessite l'installation de `Django`, `djangorestframework`, `PyJWT`, `cryptography`, `argon2-cffi` et `celery` dans un `.venv` local ou le lancement via `docker compose`.
