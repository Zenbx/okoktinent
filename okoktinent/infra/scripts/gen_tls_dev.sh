#!/usr/bin/env bash
# Génère un certificat TLS auto-signé localement hors conteneur pour le développement HTTPS.
set -euo pipefail

CERT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../nginx" && pwd)/certs"
mkdir -p "$CERT_DIR"

if [ -f "$CERT_DIR/okok.crt" ] && [ -f "$CERT_DIR/okok.key" ]; then
    echo "Certificat TLS déjà présent dans $CERT_DIR (aucune régénération)."
    exit 0
fi

openssl req -x509 -newkey rsa:2048 -nodes -days 365 \
    -keyout "$CERT_DIR/okok.key" \
    -out "$CERT_DIR/okok.crt" \
    -subj "/CN=okoktinent"

chmod 600 "$CERT_DIR/okok.key"
chmod 644 "$CERT_DIR/okok.crt"
echo "Certificat TLS auto-signé généré dans $CERT_DIR"
