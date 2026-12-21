#!/usr/bin/env bash
# Hook de CHANGEMENT DE CONFIGURATION Elastic Beanstalk, etape postdeploy.
# Realigne les mots de passe des roles PostgreSQL (svc_*, ia_readonly) sur le .env, comme le fait le hook
# de deploiement d'application. Idempotent. Ne fait jamais echouer la mise a jour de configuration.
set -uo pipefail

cd /var/app/current || exit 0

if docker compose version >/dev/null 2>&1; then
    DC="docker compose"
elif command -v docker-compose >/dev/null 2>&1; then
    DC="docker-compose"
else
    echo "[confighook] docker compose introuvable : roles non resynchronises." >&2
    exit 0
fi

set -a
[ -f .env ] && . ./.env
set +a

PG_USER="${POSTGRES_USER:-postgres}"
PG_DB="${POSTGRES_DB:-okoktinent}"

ready=0
for _ in $(seq 1 30); do
    if $DC exec -T postgres pg_isready -U "$PG_USER" -d "$PG_DB" >/dev/null 2>&1; then ready=1; break; fi
    sleep 2
done
[ "$ready" = 1 ] || { echo "[confighook] PostgreSQL indisponible : roles non resynchronises." >&2; exit 0; }

for svc in auth boutique paiement livraison notification; do
    var="SVC_$(echo "$svc" | tr '[:lower:]' '[:upper:]')_DB_PASS"
    pass="${!var:-}"
    [ -n "$pass" ] || continue
    $DC exec -T postgres psql -v ON_ERROR_STOP=1 -U "$PG_USER" -d "$PG_DB" \
        -c "ALTER ROLE svc_$svc WITH PASSWORD '$pass';" >/dev/null \
        && echo "[confighook] role svc_$svc aligne." || echo "[confighook] ECHEC role svc_$svc" >&2
done
if [ -n "${IA_READONLY_DB_PASS:-}" ]; then
    $DC exec -T postgres psql -v ON_ERROR_STOP=1 -U "$PG_USER" -d "$PG_DB" \
        -c "ALTER ROLE ia_readonly WITH PASSWORD '$IA_READONLY_DB_PASS';" >/dev/null \
        && echo "[confighook] role ia_readonly aligne." || echo "[confighook] ECHEC role ia_readonly" >&2
fi
exit 0
