#!/usr/bin/env bash
# Deploiement CIBLE d'un ou plusieurs microservices, sans toucher aux autres conteneurs.
# Usage : SHA=<commit-pousse-sur-GitHub> ./deploy_service.sh auth [boutique ...]
# Variables : SHA (obligatoire), AWS_REGION (eu-north-1), EB_ENV (okoktinent-prod), REPO (mayega-git/okoktinant-dev)
# Principe : l'instance telecharge l'archive du commit (depot public), remplace SEULEMENT services/<nom>/,
# reconstruit et recree SEULEMENT ce conteneur, migre SEULEMENT ce service, attend son etat "healthy".
set -euo pipefail

: "${SHA:?SHA du commit requis (commit deja pousse sur GitHub)}"
REGION="${AWS_REGION:-eu-north-1}"
EB_ENV="${EB_ENV:-okoktinent-prod}"
REPO="${REPO:-mayega-git/okoktinant-dev}"
VALID="auth boutique paiement livraison notification"

[ "$#" -ge 1 ] || { echo "Usage: SHA=<commit> $0 <service> [service...]" >&2; exit 2; }
[[ "$SHA" =~ ^[0-9a-f]{7,40}$ ]] || { echo "SHA invalide: $SHA" >&2; exit 2; }
for s in "$@"; do
  case " $VALID " in *" $s "*) ;; *) echo "Service inconnu: $s (valides: $VALID)" >&2; exit 2 ;; esac
done

IID=$(aws elasticbeanstalk describe-environment-resources --environment-name "$EB_ENV" --region "$REGION" \
      --query 'EnvironmentResources.Instances[0].Id' --output text)
[ -n "$IID" ] && [ "$IID" != "None" ] || { echo "Aucune instance pour $EB_ENV" >&2; exit 1; }

for SVC in "$@"; do
  echo "=== Deploiement cible : $SVC @ $SHA sur $IID ==="
  # Services qui partagent leur code avec un conteneur annexe : les deux sont reconstruits et recrees ensemble.
  TARGETS="$SVC"
  [ "$SVC" = notification ] && TARGETS="notification notif-worker"
  [ "$SVC" = boutique ] && TARGETS="boutique boutique-scheduler"

  read -r -d '' REMOTE <<EOF || true
set -euo pipefail
cd /var/app/current
TMP=\$(mktemp -d); trap 'rm -rf "\$TMP"' EXIT
curl -fsSL "https://codeload.github.com/$REPO/tar.gz/$SHA" -o "\$TMP/src.tgz"
mkdir "\$TMP/src"
tar -xzf "\$TMP/src.tgz" -C "\$TMP/src" --strip-components=3 --wildcards "*/okoktinent/services/$SVC"
[ -f "\$TMP/src/$SVC/manage.py" ] || { echo "archive incomplete pour $SVC"; exit 1; }
echo "[$SVC] remplacement de services/$SVC uniquement"
rsync -a --delete "\$TMP/src/$SVC/" "services/$SVC/"
echo "[$SVC] build (les autres services ne sont pas touches)"
docker compose build $TARGETS
echo "[$SVC] recreation de : $TARGETS"
docker compose up -d --no-deps --force-recreate $TARGETS
set -a; [ -f .env ] && . ./.env; set +a
for i in \$(seq 1 40); do
  st=\$(docker inspect -f '{{.State.Health.Status}}' "current-$SVC-1" 2>/dev/null || echo starting)
  [ "\$st" = healthy ] && break; sleep 3
done
[ "\$st" = healthy ] || { echo "ECHEC: $SVC non healthy (\$st). Logs: docker logs current-$SVC-1"; docker logs --tail 30 "current-$SVC-1" 2>&1; exit 1; }
echo "[$SVC] migrations"
docker compose exec -T $SVC python manage.py migrate --noinput
echo "[$SVC] OK"
EOF

  CMD_ID=$(aws ssm send-command --region "$REGION" --instance-ids "$IID" --document-name AWS-RunShellScript \
           --comment "deploy-service $SVC $SHA" --timeout-seconds 900 \
           --parameters "$(python3 -c 'import json,sys;print(json.dumps({"commands":[sys.argv[1]]}))' "$REMOTE")" \
           --query Command.CommandId --output text)

  STATUS=InProgress
  for i in $(seq 1 120); do
    STATUS=$(aws ssm get-command-invocation --region "$REGION" --command-id "$CMD_ID" --instance-id "$IID" \
             --query Status --output text 2>/dev/null || echo Pending)
    case "$STATUS" in Success|Failed|Cancelled|TimedOut) break ;; esac
    sleep 5
  done
  aws ssm get-command-invocation --region "$REGION" --command-id "$CMD_ID" --instance-id "$IID" \
    --query '[StandardOutputContent,StandardErrorContent]' --output text | sed -E 's/(PASSWORD|KEY|SECRET)=[^ ]+/\1=***/g'
  [ "$STATUS" = Success ] || { echo "ECHEC du deploiement de $SVC (statut SSM: $STATUS)" >&2; exit 1; }
done
echo "Deploiement cible termine : $*"
