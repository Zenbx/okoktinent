#!/usr/bin/env bash
# Fabrique okoktinent-eb-bundle.zip prêt pour upload dans AWS Elastic Beanstalk (avec permissions +x conservées).
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
OUT_ZIP="${1:-$ROOT_DIR/okoktinent-eb-bundle.zip}"

python3 - "$ROOT_DIR" "$OUT_ZIP" <<'PY'
import os
import sys
import zipfile
from pathlib import Path

root = Path(sys.argv[1]).resolve()
out_zip = Path(sys.argv[2]).resolve()

EXCLUDED_DIRS = {".git", "__pycache__", ".venv", "venv", "node_modules", "dist", "keys", "certs"}
EXCLUDED_FILES = {".env", out_zip.name}
EXEC_SUFFIXES = (".sh",)

count = 0
with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = Path(dirpath).relative_to(root)
        # Exclude infra/keys, infra/nginx/certs and unwanted dirs
        dirnames[:] = [
            d for d in sorted(dirnames)
            if d not in EXCLUDED_DIRS
            and not (rel_dir == Path("infra") and d == "keys")
            and not (rel_dir == Path("infra/nginx") and d == "certs")
        ]
        for fname in sorted(filenames):
            if fname in EXCLUDED_FILES or fname.endswith((".pyc", ".sqlite3", ".zip")):
                continue
            if fname.startswith(".env.") and fname != ".env.example":
                continue
            fpath = Path(dirpath) / fname
            arcname = (rel_dir / fname).as_posix() if rel_dir != Path(".") else fname
            info = zipfile.ZipInfo.from_file(fpath, arcname)
            is_exec = fname.endswith(EXEC_SUFFIXES) or os.access(fpath, os.X_OK)
            mode = 0o755 if is_exec else 0o644
            info.external_attr = (mode & 0xFFFF) << 16
            with open(fpath, "rb") as fh:
                zf.writestr(info, fh.read(), compress_type=zipfile.ZIP_DEFLATED)
            count += 1

print(f"Bundle Elastic Beanstalk créé : {out_zip} ({count} fichiers, {out_zip.stat().st_size // 1024} Ko)")
PY
