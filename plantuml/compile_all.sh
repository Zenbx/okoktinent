#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUT_DIR="$(dirname "$SCRIPT_DIR")/diagrams"
JAR_PATH="${PLANTUML_JAR:-/home/mayega/.gemini/antigravity-cli/brain/b3f40aa0-6087-4c21-a522-e6e051c87b5e/scratch/plantuml.jar}"

mkdir -p "$OUT_DIR"

if command -v plantuml >/dev/null 2>&1; then
    find "$SCRIPT_DIR" -name "*.puml" -print0 | xargs -0 plantuml -tpng -o "$OUT_DIR"
elif [ -f "$JAR_PATH" ]; then
    find "$SCRIPT_DIR" -name "*.puml" -print0 | xargs -0 java -Djava.awt.headless=true -jar "$JAR_PATH" -tpng -o "$OUT_DIR"
else
    echo "Erreur : plantuml ou plantuml.jar introuvable." >&2
    exit 1
fi

echo "Compilation terminée : $(ls -1 "$OUT_DIR"/*.png | wc -l) diagrammes générés dans $OUT_DIR"
