#!/usr/bin/env bash
# Compile les sources PlantUML (plantuml/**/*.puml) en PNG dans diagrams/ (chemin lu par dossier_architecture_infra.tex).
# Usage : PLANTUML_JAR=/chemin/vers/plantuml.jar ./docs/diagrams/build.sh
set -euo pipefail
cd "$(dirname "$0")"
: "${PLANTUML_JAR:?Definir PLANTUML_JAR avec le chemin de plantuml.jar}"
OUT="$(cd ../.. && pwd)/diagrams"
mkdir -p "$OUT"
mapfile -t files < <(find ../../plantuml -name "*.puml" | sort)
[ ${#files[@]} -gt 0 ] || { echo "Aucune source .puml dans plantuml/"; exit 1; }
java -Djava.awt.headless=true -jar "$PLANTUML_JAR" -tpng -charset UTF-8 -o "$OUT" "${files[@]}"
echo "${#files[@]} source(s) compilee(s) vers diagrams/"
