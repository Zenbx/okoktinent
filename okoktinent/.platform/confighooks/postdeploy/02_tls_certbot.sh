#!/usr/bin/env bash
# Certificat Let's Encrypt si TLS_MODE=certbot (sans effet sinon). Ne fait jamais echouer le deploiement.
cd /var/app/current || exit 0
bash infra/tls/certbot_tls.sh setup || echo "[certbot-tls] AVERTISSEMENT : certificat non obtenu, site maintenu." >&2
exit 0
