#!/usr/bin/env bash
# R53 : restaure la derniere sauvegarde S3 dans un conteneur PostgreSQL jetable (sans reseau) et compte
# les tables. La base reelle n'est ni lue ni modifiee. Usage : sudo ./infra/backup/restore_test.sh
set -euo pipefail
umask 077

# shellcheck source=lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
load_bucket

IMAGE="${RESTORE_IMAGE:-postgres:16-alpine}"
CONTAINER="${RESTORE_CONTAINER:-okok-restore-test-$$}"
# Superutilisateur au nom different de celui de la production : le dump peut recreer ses propres roles.
ADMIN=restore_admin

KEYS="$(list_backups)" || die "liste des sauvegardes impossible."
KEY="$(printf '%s\n' "$KEYS" | tail -n 1)"
[ -n "$KEY" ] || die "aucune sauvegarde sous s3://$BUCKET/$BACKUP_PREFIX"

WORK="$(mktemp -d "$WORK_PARENT/okok-restore.XXXXXX")"
started=0
cleanup() {
    rm -rf "$WORK"
    if [ "$started" = 1 ]; then docker rm -f -v "$CONTAINER" >/dev/null 2>&1 || true; fi
}
trap cleanup EXIT

log "telechargement de $KEY..."
aws s3 cp "s3://$BUCKET/$KEY" "$WORK/dump.sql.gz" --only-show-errors || die "telechargement echoue."
verify_dump "$WORK/dump.sql.gz"

docker run -d --name "$CONTAINER" --network none -e POSTGRES_USER="$ADMIN" \
    -e POSTGRES_HOST_AUTH_METHOD=trust "$IMAGE" >/dev/null || die "conteneur jetable impossible a demarrer."
started=1
# -h 127.0.0.1 : le serveur temporaire de l'initialisation n'ecoute pas en TCP.
ready=0
for _ in $(seq 1 60); do
    if docker exec "$CONTAINER" pg_isready -h 127.0.0.1 -U "$ADMIN" >/dev/null 2>&1; then ready=1; break; fi
    sleep 1
done
[ "$ready" = 1 ] || die "PostgreSQL jetable non disponible."

log "restauration..."
gzip -dc "$WORK/dump.sql.gz" \
    | docker exec -i "$CONTAINER" psql -q -v ON_ERROR_STOP=1 -U "$ADMIN" -d postgres >/dev/null \
    || die "la restauration a produit une erreur."

query() { docker exec "$CONTAINER" psql -At -v ON_ERROR_STOP=1 -U "$ADMIN" -d "$1" -c "$2"; }
DATABASES="$(query postgres "SELECT datname FROM pg_database WHERE NOT datistemplate AND datname <> '$ADMIN' ORDER BY 1")"
total=0
for db in $DATABASES; do
    n="$(query "$db" "SELECT count(*) FROM pg_tables WHERE schemaname NOT IN ('pg_catalog','information_schema')")"
    log "base $db : $n table(s)"
    query "$db" "SELECT '  ' || schemaname || ' : ' || count(*) FROM pg_tables WHERE schemaname NOT IN ('pg_catalog','information_schema') GROUP BY schemaname ORDER BY schemaname"
    total=$((total + n))
done
[ "$total" -gt 0 ] || die "aucune table restauree."
log "test de restauration reussi : $total table(s) depuis $KEY"
