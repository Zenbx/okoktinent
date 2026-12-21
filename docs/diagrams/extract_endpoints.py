"""Genere docs/diagrams/endpoints.json depuis les schemas OpenAPI des 5 services (source de verite = le code)."""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SERVICES = ["auth", "boutique", "paiement", "livraison", "notification"]
CHILD = r'''
import json, django
django.setup()
from drf_spectacular.generators import SchemaGenerator
sch = SchemaGenerator().get_schema(request=None, public=True)
out = []
for path, ops in sch["paths"].items():
    for method, op in ops.items():
        if method not in ("get", "post", "put", "patch", "delete"):
            continue
        body = op.get("requestBody", {}).get("content", {}).get("application/json", {}).get("schema", {})
        out.append({
            "method": method.upper(), "path": path, "operation_id": op.get("operationId"),
            "summary": op.get("summary", ""), "description": op.get("description", ""),
            "tags": op.get("tags", []), "security": op.get("security", []),
            "parameters": [{"name": p["name"], "in": p["in"], "required": p.get("required", False)} for p in op.get("parameters", [])],
            "request_schema": body.get("$ref", "").split("/")[-1] if body.get("$ref") else ("inline" if body else None),
            "responses": sorted(op.get("responses", {}).keys()),
        })
print(json.dumps(out))
'''


def main() -> int:
    data = {}
    for s in SERVICES:
        env = dict(
            os.environ,
            PYTHONPATH=f"{ROOT}/okoktinent/shared:.",
            DJANGO_SETTINGS_MODULE="config.settings",
            DJANGO_ENV="development",
            USE_SQLITE_FOR_TESTS="1",
            **{f"DJANGO_SECRET_KEY_{s.upper()}": "x" * 60},
        )
        r = subprocess.run(
            [sys.executable, "-c", CHILD],
            cwd=ROOT / "okoktinent/services" / s, env=env, capture_output=True, text=True,
        )
        line = [x for x in r.stdout.splitlines() if x.startswith("[")]
        if r.returncode or not line:
            print(r.stderr[-800:], file=sys.stderr)
            return 1
        ops = sorted(json.loads(line[-1]), key=lambda o: (o["path"], o["method"]))
        for i, o in enumerate(ops, 1):
            o["id"] = f"{s}_{i:02d}"
        data[s] = ops
    (ROOT / "docs/diagrams/endpoints.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print({k: len(v) for k, v in data.items()}, "total", sum(len(v) for v in data.values()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
