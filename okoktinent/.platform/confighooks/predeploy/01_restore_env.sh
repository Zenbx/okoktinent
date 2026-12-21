#!/usr/bin/env bash
# Hook de CHANGEMENT DE CONFIGURATION Elastic Beanstalk (AL2023 Docker), etape predeploy.
#
# Pourquoi : quand on modifie les variables d'environnement dans la console EB, EB regenere le .env a
# partir de ces seules variables (etape "Generate environment file"), puis redemarre les conteneurs.
# Les hooks .platform/hooks/ ne tournent pas pour un changement de configuration : les secrets generes
# par nous (mots de passe PostgreSQL, APP_KEY_PEPPER, cle bootstrap...) disparaissaient du .env et les
# services repondaient 500. Ce hook les restaure AVANT le redemarrage.
#
# Priorite finale : copie durable < .env genere par EB < variables de la console EB (get-config).
# Ne fait jamais echouer la mise a jour de configuration : au pire il journalise et laisse le .env.
set -uo pipefail

export OKOK_PERSIST_DIR="${OKOK_PERSIST_DIR:-/opt/okoktinent-secrets}"
export OKOK_APP_DIRS="${OKOK_APP_DIRS:-/var/app/staging /var/app/current}"
export OKOK_GET_CONFIG="${OKOK_GET_CONFIG:-/opt/elasticbeanstalk/bin/get-config environment}"

python3 - <<'PY' || echo "[confighook] AVERTISSEMENT : restauration du .env impossible, .env laisse tel quel." >&2
import json, os, re, subprocess
from pathlib import Path

persist = Path(os.environ["OKOK_PERSIST_DIR"]) / "env"
dirs = [Path(d) for d in os.environ["OKOK_APP_DIRS"].split() if (Path(d) / "docker-compose.yml").exists()]


def parse(path: Path) -> dict[str, str]:
    data: dict[str, str] = {}
    if not path.exists():
        return data
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        v = v.strip()
        if len(v) >= 2 and v[0] == v[-1] == "'":
            v = v[1:-1]
        data[k.strip()] = v
    return data


def shell_value(v: str) -> str:
    # Meme regle que .platform/hooks/predeploy : lisible par `source` ET par docker compose.
    if re.search(r"[\s();&|<>$`\"\\#]", v) and "'" not in v:
        return f"'{v}'"
    return v


if not persist.exists():
    print("[confighook] pas de copie durable des secrets : rien a restaurer.")
    raise SystemExit(0)
if not dirs:
    print("[confighook] aucun dossier d'application trouve : rien a restaurer.")
    raise SystemExit(0)

merged = parse(persist)
for d in dirs:                       # .env genere par EB (variables de la console)
    merged.update({k: v for k, v in parse(d / ".env").items() if v != ""})
try:                                 # source de verite des variables de la console
    out = subprocess.check_output(os.environ["OKOK_GET_CONFIG"].split(), text=True, timeout=10)
    console = {str(k): str(v) for k, v in json.loads(out).items() if v not in (None, "")}
    merged.update(console)
    # Variable presente dans la console au passage precedent et absente maintenant : supprimee par
    # l'operateur, on la retire aussi du .env et de la copie durable.
    keys_file = persist.parent / "console_keys"
    if keys_file.exists():
        for removed in set(keys_file.read_text(encoding="utf-8").split()) - set(console):
            merged.pop(removed, None)
    keys_file.write_text("\n".join(sorted(console)) + "\n", encoding="utf-8")
    os.chmod(keys_file, 0o600)
except Exception as exc:
    print(f"[confighook] get-config indisponible ({exc}) : .env genere par EB utilise.")

content = "\n".join(f"{k}={shell_value(v)}" for k, v in sorted(merged.items())) + "\n"
for d in dirs:
    (d / ".env").write_text(content, encoding="utf-8")
    os.chmod(d / ".env", 0o600)
persist.write_text(content, encoding="utf-8")
os.chmod(persist, 0o600)

# Cles JWT RS256 : montees dans les conteneurs depuis <app>/infra/keys (non versionne). Un changement de
# configuration recree le dossier vide : sans la cle privee, tout login repond 500.
for name in ("jwt_private.pem", "jwt_public.pem"):
    src = persist.parent / name
    if not src.exists():
        continue
    for d in dirs:
        (d / "infra" / "keys").mkdir(parents=True, exist_ok=True)
        dst = d / "infra" / "keys" / name
        dst.write_bytes(src.read_bytes())
        os.chmod(dst, 0o644)
print(f"[confighook] .env restaure ({len(merged)} entrees) dans {', '.join(str(d) for d in dirs)}.")
PY
exit 0
