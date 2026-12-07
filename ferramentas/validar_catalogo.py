import json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nucleo.catalogo import carregar_catalogo, medir_cobertura

report = medir_cobertura(carregar_catalogo())
print(json.dumps(report, ensure_ascii=False, indent=2))
raise SystemExit(bool(report["missing"]))
