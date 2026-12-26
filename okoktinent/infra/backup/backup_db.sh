#!/usr/bin/env bash
# R53 : sauvegarde quotidienne de PostgreSQL (toutes les bases et les roles) vers S3, chiffree au repos.
# Lancee par le timer systemd okok-backup (voir .platform/hooks/postdeploy/02_install_backup.sh).
# Manuel : sudo systemctl start okok-backup.service
set -euo pipefail
umask 077

# shellcheck source=lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
load_bucket

RETENTION_DAYS="$(env_value BACKUP_RETENTION_DAYS)"
RETENTION_DAYS="${RETENTION_DAYS:-30}"
[[ "$RETENTION_DAYS" =~ ^[1-9][0-9]{0,3}$ ]] || die "BACKUP_RETENTION_DAYS doit etre un entier positif."

exec 9>"${LOCK_FILE:-/run/lock/okok-backup.lock}"
flock -n 9 || die "une sauvegarde est deja en cours."

WORK="$(mktemp -d "$WORK_PARENT/okok-backup.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT

NAME="okoktinent-$(date -u +%Y%m%dT%H%M%SZ).sql.gz"
FILE="$WORK/$NAME"
KEY="$BACKUP_PREFIX$NAME"

log "pg_dumpall..."
compose exec -T postgres sh -c 'exec pg_dumpall -U "$POSTGRES_USER"' | gzip > "$FILE" \
    || die "pg_dumpall a echoue."
verify_dump "$FILE"
SIZE="$(stat -c %s "$FILE")"

log "envoi vers s3://$BUCKET/$KEY ($SIZE octets)..."
aws s3 cp "$FILE" "s3://$BUCKET/$KEY" --sse AES256 --only-show-errors || die "envoi vers S3 echoue."
REMOTE_SIZE="$(aws s3api head-object --bucket "$BUCKET" --key "$KEY" --query ContentLength --output text)" \
    || die "objet introuvable apres l'envoi."
[ "$REMOTE_SIZE" = "$SIZE" ] || die "taille distante ($REMOTE_SIZE) differente de la taille locale ($SIZE)."
log "sauvegarde reussie : $KEY"

# Retention : uniquement les objets de backups/ portant le nom produit par ce script.
CUTOFF="$(date -u -d "$RETENTION_DAYS days ago" +%Y%m%dT%H%M%SZ)"
KEYS="$(list_backups)" || die "sauvegarde envoyee, mais liste impossible : retention non appliquee."
failed=0
while IFS= read -r old; do
    [ -n "$old" ] || continue
    stamp="${old#"${BACKUP_PREFIX}"okoktinent-}"
    stamp="${stamp%.sql.gz}"
    if [[ "$stamp" < "$CUTOFF" ]]; then
        log "retention : suppression de $old"
        aws s3 rm "s3://$BUCKET/$old" --only-show-errors || failed=1
    fi
done <<< "$KEYS"
[ "$failed" = 0 ] || die "sauvegarde envoyee, mais suppression d'anciennes sauvegardes echouee."
