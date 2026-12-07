import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def carregar_catalogo(include_tests=False):
    paths = [ROOT / "dados" / "catalogo_real.json", ROOT / "dados" / "catalogo_dispositivos.json"]
    if include_tests:
        paths.append(ROOT / "dados" / "catalogo_teste.json")
    return [
        item for path in paths for item in json.loads(path.read_text(encoding="utf-8"))
    ]


def buscar_por_id(items, item_id):
    return next((x for x in items if x["id"] == item_id), None)


def medir_cobertura(items):
    required = ("id", "kind", "manufacturer", "model", "variant", "verification")
    missing = [
        {"id": x.get("id"), "fields": [k for k in required if not x.get(k)]}
        for x in items
    ]
    return {
        "records": len(items),
        "missing": [x for x in missing if x["fields"]],
        "kinds": sorted({x["kind"] for x in items}),
    }
