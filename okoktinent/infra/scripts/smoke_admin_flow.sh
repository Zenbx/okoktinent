#!/bin/bash
# Parcours admin : login (cle bootstrap) -> creation cle -> GET sur chaque service -> refus sans cle.
# Usage (sur l'instance) : BASE=https://localhost ./smoke_admin_flow.sh /var/app/current/.env
set -u
BASE=${BASE:-https://localhost}
ENVF=${1:-/var/app/current/.env}
get() { grep -E "^$1=" "$ENVF" | head -1 | cut -d= -f2-; }
TEL=$(get SEED_ADMIN_TELEPHONE); PWD_=$(get SEED_ADMIN_PASSWORD); BOOT=$(get BOOTSTRAP_APP_KEY)
fail=0; ok() { echo "OK   $1"; }; ko() { echo "FAIL $1"; fail=1; }
J() { python3 -c "import json,sys;d=json.load(sys.stdin);print($1)" 2>/dev/null; }

R=$(curl -sk -X POST "$BASE/api/v1/auth/login" -H "X-App-Key: $BOOT" -H 'Content-Type: application/json' \
  -d "{\"telephone\":\"$TEL\",\"motDePasse\":\"$PWD_\"}")
TOKEN=$(echo "$R" | J "d.get('accessToken','')")
[ -n "$TOKEN" ] && ok "login admin" || { ko "login admin: $(echo "$R" | head -c 300)"; exit 1; }

R=$(curl -sk -X POST "$BASE/api/v1/admin/app-keys" -H "X-App-Key: $BOOT" -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d '{"nom":"smoke-'$(date +%s)'","description":"smoke test"}')
KEY=$(echo "$R" | J "d.get('cle') or d.get('key') or d.get('cleEnClair','')")
[ -n "$KEY" ] && ok "creation cle applicative" || { ko "creation cle: $(echo "$R" | head -c 300)"; exit 1; }

for p in /api/v1/users/me /api/v1/menus /api/v1/paiements /api/v1/livraisons /api/v1/notifications; do
  c=$(curl -sk -o /dev/null -w '%{http_code}' "$BASE$p" -H "X-App-Key: $KEY" -H "Authorization: Bearer $TOKEN")
  case $c in 2*) ok "$p -> $c";; *) ko "$p -> $c";; esac
done
c=$(curl -sk -o /dev/null -w '%{http_code}' "$BASE/api/v1/menus")
[ "$c" = 401 ] || [ "$c" = 403 ] && ok "sans cle -> $c" || ko "sans cle -> $c"
exit $fail
