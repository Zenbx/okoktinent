# Fonctions communes a backup_db.sh et restore_test.sh (a charger avec `source`).
# shellcheck shell=bash

APP_DIR="${APP_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
ENV_FILE="${ENV_FILE:-$APP_DIR/.env}"
BACKUP_PREFIX="backups/"
# /var/tmp et non /tmp : /tmp est en memoire sur Amazon Linux 2023.
WORK_PARENT="${WORK_PARENT:-/var/tmp}"

log() { echo "[sauvegarde] $*"; }
die() { echo "[sauvegarde] ECHEC : $*" >&2; exit 1; }

# Lit une variable du .env sans executer le fichier.
env_value() {
    local v=""
    if [ -r "$ENV_FILE" ]; then
        v="$(sed -n "s/^$1=//p" "$ENV_FILE" | tail -n 1)"
    fi
    v="${v%$'\r'}"
    case "$v" in
        \'*\') v="${v:1:${#v}-2}" ;;
        \"*\") v="${v:1:${#v}-2}" ;;
    esac
    printf '%s' "$v"
}

# Bucket vide : la sauvegarde est desactivee (sortie propre). .env illisible : c'est une erreur.
load_bucket() {
    [ -r "$ENV_FILE" ] || die "fichier $ENV_FILE illisible."
    BUCKET="$(env_value MEDIA_S3_BUCKET)"
    if [ -z "$BUCKET" ]; then
        log "MEDIA_S3_BUCKET est vide : sauvegarde desactivee."
        exit 0
    fi
}

compose() {
    if docker compose version >/dev/null 2>&1; then
        (cd "$APP_DIR" && docker compose "$@")
    else
        (cd "$APP_DIR" && docker-compose "$@")
    fi
}

# Une sauvegarde est complete si l'archive est saine et si pg_dumpall a ecrit sa ligne de fin.
verify_dump() {
    gzip -t "$1" || die "archive gzip corrompue."
    gzip -dc "$1" | tail -n 20 | grep -q '^-- PostgreSQL database cluster dump complete' \
        || die "dump incomplet (ligne de fin de pg_dumpall absente)."
}

# Cles des sauvegardes, de la plus ancienne a la plus recente.
list_backups() {
    local out
    out="$(aws s3api list-objects-v2 --bucket "$BUCKET" --prefix "$BACKUP_PREFIX" \
        --query 'Contents[].Key' --output text)" || return 1
    printf '%s\n' "$out" | tr '\t' '\n' \
        | grep -E "^${BACKUP_PREFIX}okoktinent-[0-9]{8}T[0-9]{6}Z\.sql\.gz$" | sort || true
}
