#!/usr/bin/env bash
# R53 : installe (ou met a jour) le timer systemd de la sauvegarde quotidienne. Rejouable a chaque
# deploiement. Les unites restent en place lors d'un changement de configuration EB et lisent le .env
# courant a chaque execution : aucun confighook n'est necessaire.
set -euo pipefail

UNIT_DIR="${UNIT_DIR:-/etc/systemd/system}"

cat > "$UNIT_DIR/okok-backup.service" <<'UNIT'
[Unit]
Description=OkokTinent : sauvegarde de PostgreSQL vers S3
After=docker.service network-online.target
Wants=network-online.target

[Service]
Type=oneshot
ExecStart=/usr/bin/env bash /var/app/current/infra/backup/backup_db.sh
TimeoutStartSec=1h
UNIT

cat > "$UNIT_DIR/okok-backup.timer" <<'UNIT'
[Unit]
Description=OkokTinent : sauvegarde quotidienne de PostgreSQL

[Timer]
OnCalendar=*-*-* 01:30:00 UTC
RandomizedDelaySec=15m
Persistent=true

[Install]
WantedBy=timers.target
UNIT

chmod 644 "$UNIT_DIR/okok-backup.service" "$UNIT_DIR/okok-backup.timer"
systemctl daemon-reload
systemctl enable --now okok-backup.timer
systemctl restart okok-backup.timer
echo "[postdeploy] Sauvegarde quotidienne installee (okok-backup.timer)."
