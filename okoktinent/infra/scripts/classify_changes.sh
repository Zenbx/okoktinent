#!/usr/bin/env bash
# Usage: classify_changes.sh <base-commit> <head-commit>
# Affiche UNE ligne : "full", "none", ou la liste des microservices a deployer (ex: "auth boutique").
#  - full : infra, shared, compose, hooks EB ou fichier inconnu modifies -> deploiement Elastic Beanstalk complet
#  - none : seulement documentation / Jenkinsfile / Makefile / scripts de test -> rien a deployer
#  - liste: seuls des dossiers services/<nom>/ ont change -> deploiement cible de ces services
set -euo pipefail

BASE="${1:?commit de base requis}"
HEAD="${2:?commit cible requis}"
SERVICES="auth boutique paiement livraison notification"

full=0
declare -A touched=()

while IFS= read -r f; do
  [ -z "$f" ] && continue
  case "$f" in
    okoktinent/services/*/*)
      svc="${f#okoktinent/services/}"; svc="${svc%%/*}"
      case " $SERVICES " in
        *" $svc "*) touched[$svc]=1 ;;
        *) full=1 ;;
      esac ;;
    okoktinent/Jenkinsfile|okoktinent/Makefile|okoktinent/README.md|okoktinent/FRONTEND_GUIDE.md|okoktinent/infra/scripts/*) ;;
    okoktinent/*) full=1 ;;
    *) ;;
  esac
done < <(git diff --name-only "$BASE" "$HEAD")

if [ "$full" = 1 ]; then echo full; exit 0; fi
if [ "${#touched[@]}" -eq 0 ]; then echo none; exit 0; fi
out=""
for s in $SERVICES; do [ -n "${touched[$s]:-}" ] && out="$out $s"; done
echo "${out# }"
