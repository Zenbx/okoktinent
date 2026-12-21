.PHONY: help keys up down logs migrate views seed-demo test-all lint package-eb smoke-test openapi-check deploy-service

help:
	@echo "OkokTinent v4.1 — Cibles locales & Elastic Beanstalk"
	@echo "  make keys         Générer la paire RSA 2048 locale (JWT RS256)"
	@echo "  make up           Démarrer toute la pile locale (Docker Compose)"
	@echo "  make migrate      Exécuter les migrations des 5 microservices"
	@echo "  make views        Créer les 4 vues RO sans PII pour ia_readonly"
	@echo "  make seed-demo    Comptes de test (1 par rôle) + zones, créneaux et catalogue de démo"
	@echo "  make test-all     Exécuter les tests locaux des 5 microservices"
	@echo "  make package-eb   Créer okoktinent-eb-bundle.zip pour AWS Elastic Beanstalk"
	@echo "  make smoke-test   Tester une URL déployée (URL=http://localhost:8080)"
	@echo "  make down         Arrêter les conteneurs locaux"

keys:
	./infra/scripts/gen_keys.sh

up: keys
	docker compose up -d --build

down:
	docker compose down

logs:
	docker compose logs -f --tail=100

migrate:
	docker compose exec auth python manage.py migrate
	docker compose exec boutique python manage.py migrate
	docker compose exec paiement python manage.py migrate
	docker compose exec livraison python manage.py migrate
	docker compose exec notification python manage.py migrate

# Ordre impose : le fournisseur de test (auth) doit exister avant le catalogue (boutique).
# Les mots de passe des comptes de test ne s'affichent qu'a la creation.
seed-demo:  # ordre : zones d'abord (sinon le livreur cree une zone par defaut), puis comptes, puis catalogue
	docker compose exec -T livraison python manage.py seed_demo
	docker compose exec -T auth python manage.py seed_test_accounts
	docker compose exec -T boutique python manage.py seed_demo

views:
	docker compose exec -T postgres psql -U $${POSTGRES_USER:-postgres} -d $${POSTGRES_DB:-okoktinent} < infra/postgres/create_ia_views.sql

test-all:
	for s in auth boutique paiement livraison notification; do \
		echo "=== Testing $$s ==="; \
		(cd services/$$s && PYTHONPATH=../../shared:. USE_SQLITE_FOR_TESTS=1 DJANGO_ENV=test python3 manage.py test --noinput) || exit 1; \
	done

openapi-check:
	./infra/scripts/check_openapi_contract.sh

# Deploiement cible d'un microservice deja pousse sur GitHub : make deploy-service SVC=paiement SHA=<commit>
deploy-service:
	SHA=$(SHA) ./infra/scripts/deploy_service.sh $(SVC)

package-eb:
	./infra/scripts/package_eb.sh

smoke-test:
	./infra/scripts/smoke_test.sh $(or $(URL),http://localhost:8080)
