#!/usr/bin/env bash
# Génère une paire RSA 2048 locale pour JWT RS256 (Auth signe avec privée, tous les services valident avec publique).
set -euo pipefail

OUT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/keys"
mkdir -p "$OUT_DIR"

if [ ! -f "$OUT_DIR/jwt_private.pem" ]; then
    openssl genrsa -out "$OUT_DIR/jwt_private.pem" 2048 2>/dev/null || \
      python3 -c "
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import serialization
key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
open('$OUT_DIR/jwt_private.pem','wb').write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
open('$OUT_DIR/jwt_public.pem','wb').write(key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
"
    if [ ! -f "$OUT_DIR/jwt_public.pem" ] && command -v openssl >/dev/null 2>&1; then
        openssl rsa -in "$OUT_DIR/jwt_private.pem" -pubout -out "$OUT_DIR/jwt_public.pem" 2>/dev/null
    fi
    chmod 600 "$OUT_DIR/jwt_private.pem"
    chmod 644 "$OUT_DIR/jwt_public.pem"
    echo "Clés RS256 générées dans $OUT_DIR"
else
    echo "Clés déjà présentes dans $OUT_DIR"
fi
