#!/usr/bin/env bash
# Elastic Beanstalk AL2023 postdeploy hook : exécute les migrations Django et crée les 4 vues IA RO.
set -euo pipefail

cd /var/app/current

if docker compose version >/dev/null 2>&1; then
    DC="docker compose"
elif command -v docker-compose >/dev/null 2>&1; then
    DC="docker-compose"
else
    echo "ERREUR: docker compose introuvable sur l'instance." >&2
    exit 1
fi

# Charger .env pour connaître POSTGRES_USER / POSTGRES_DB
set -a
[ -f .env ] && . ./.env
set +a

PG_USER="${POSTGRES_USER:-postgres}"
PG_DB="${POSTGRES_DB:-okoktinent}"

echo "[postdeploy] Attente de la disponibilité de PostgreSQL..."
for i in $(seq 1 30); do
    if $DC exec -T postgres pg_isready -U "$PG_USER" -d "$PG_DB" >/dev/null 2>&1; then
        break
    fi
    sleep 2
done

echo "[postdeploy] Reconciliation des mots de passe svc_* (volume pgdata persistant)..."
for svc in auth boutique paiement livraison notification; do
    PASS_VAR="SVC_$(echo "$svc" | tr '[:lower:]' '[:upper:]')_DB_PASS"
    SVC_PASS="${!PASS_VAR:-}"
    if [ -n "$SVC_PASS" ]; then
        $DC exec -T postgres psql -v ON_ERROR_STOP=1 -U "$PG_USER" -d "$PG_DB" \
            -c "ALTER ROLE svc_$svc WITH PASSWORD '$SVC_PASS';" >/dev/null
    fi
done
if [ -n "${IA_READONLY_DB_PASS:-}" ]; then
    $DC exec -T postgres psql -v ON_ERROR_STOP=1 -U "$PG_USER" -d "$PG_DB" \
        -c "ALTER ROLE ia_readonly WITH PASSWORD '$IA_READONLY_DB_PASS';" >/dev/null
fi

for svc in auth boutique paiement livraison notification; do
    echo "[postdeploy] Migrations pour $svc..."
    $DC exec -T "$svc" python manage.py migrate --noinput
done

echo "[postdeploy] Seed compte administrateur & clé bootstrap..."
$DC exec -T auth python manage.py seed_admin
$DC exec -T auth python manage.py seed_bootstrap_app_key

echo "[postdeploy] Création / mise à jour des 4 vues IA RO (sans PII)..."
$DC exec -T postgres psql -v ON_ERROR_STOP=1 -U "$PG_USER" -d "$PG_DB" < infra/postgres/create_ia_views.sql

echo "[postdeploy] Déploiement OkokTinent terminé avec succès."
