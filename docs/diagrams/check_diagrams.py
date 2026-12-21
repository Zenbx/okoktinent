"""Controle de coherence : chaque endpoint de endpoints.json a ses deux sources .puml et ses deux PNG, sans code interne.

Usage : python docs/diagrams/check_diagrams.py [service ...]
Code de sortie 0 si tout est present, 1 sinon.
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FORBIDDEN = re.compile(r"\b(UC|B|EF|ENF)-\d")
KINDS = ("seq", "act")


def slug(method: str, path: str) -> str:
    parts = [p.strip("{}") for p in path.split("/") if p and p not in ("api", "v1")]
    return f"{method.lower()}_" + "_".join(parts).replace("-", "_")


def main(argv: list[str]) -> int:
    data = json.loads((HERE / "endpoints.json").read_text(encoding="utf-8"))
    services = argv or list(data)
    missing, bad = [], []
    total = 0
    for s in services:
        for op in data[s]:
            total += 1
            base = f"{op['id']}_{slug(op['method'], op['path'])}"
            for kind in KINDS:
                src = next((ROOT / "plantuml").rglob(f"{base}_{kind}.puml"), ROOT / "plantuml" / f"{base}_{kind}.puml")
                png = ROOT / "diagrams" / f"{base}_{kind}.png"
                if not src.exists():
                    missing.append(str(src.relative_to(ROOT)))
                    continue
                if not png.exists():
                    missing.append(str(png.relative_to(ROOT)))
                text = src.read_text(encoding="utf-8")
                if FORBIDDEN.search(text):
                    bad.append(f"{src.name}: code interne (UC-, B-, EF-, ENF-)")
                if "@startuml" not in text or "@enduml" not in text:
                    bad.append(f"{src.name}: balises @startuml/@enduml absentes")
    print(f"{total} endpoints controles, {len(missing)} fichier(s) manquant(s), {len(bad)} anomalie(s)")
    for m in missing[:30]:
        print("  manquant:", m)
    for b in bad[:30]:
        print("  anomalie:", b)
    return 1 if missing or bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
