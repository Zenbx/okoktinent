# OkokTinent — Plateforme Backend Microservices (`okoktinent/`)

Implémentation backend conforme au dossier d'architecture et MLD **`v4.0`** (`dossier_architecture_infra.pdf` / `.tex`).

> **Périmètre actuel :** socle Docker + PostgreSQL 16 (5 schémas isolés + 4 vues RO `ia_readonly` sans PII) + Redis 7 (broker `AOF`/`noeviction` + cache `allkeys-lru`) + Nginx API Gateway + **5 microservices Django/DRF** (`auth`, `boutique`, `paiement`, `livraison`, `notification`) + suites de tests unitaires/intégration locales.
> Le frontend Angular 17+, le module IA (lecture seule uniquement sur les 4 vues RO) ainsi que le déploiement et les tests sur instance **EC2** sont exclus de cette étape.

## Arborescence

```text
okoktinent/
├── docker-compose.yml               # Postgres 16, Redis Broker/Cache, 5 DRF, Celery worker, Nginx
├── Makefile                         # Cibles keys, up, migrate, views, test-all, down
├── .env.example                     # Gabarit des variables locales (ne jamais commiter .env)
├── infra/
│   ├── nginx/nginx.conf             # Routage /api/v1/*, blocage 403 /internal/*, rate limit, X-Correlation-ID
│   ├── postgres/init.sql            # 5 schémas + 5 rôles exclusifs + rôle ia_readonly + schema_ia_ro
│   ├── postgres/create_ia_views.sql # 4 vues PostgreSQL lecture seule sans PII pour ia_readonly
│   └── scripts/gen_keys.sh          # Génération paire RSA 2048 locale (JWT RS256)
├── shared/okok_common/              # RFC 7807 problem+json, RS256JWTAuthentication, ADR-003 fail-closed/open, curseur, bus Redis, client /internal/*
└── services/
    ├── auth/                        # schema_auth · 11 endpoints REST
    ├── boutique/                    # schema_boutique · 22 endpoints (19 REST + 3 /internal/*)
    ├── paiement/                    # schema_paiement · 7 endpoints (6 REST + 1 /internal/*)
    ├── livraison/                   # schema_livraison · 15 endpoints (12 REST + 3 /internal/*)
    └── notification/                # schema_notification · 4 endpoints REST + worker Celery/Redis
```

## Démarrage et vérification en local (hors EC2)

1. Générer `.env` et la paire RSA 2048 JWT :
   ```bash
   cp .env.example .env
   make keys
   ```
2. Lancer les tests unitaires Python/Django (base SQLite isolée en mémoire/fichier) :
   ```bash
   make test-all
   ```
3. Démarrer la pile Docker complète, exécuter les migrations par schéma puis exposer les 4 vues RO `ia_readonly` :
   ```bash
   make up
   make migrate
   make views
   ```
