import json, random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
random.seed(42)
examples = []
templates = [
    ("o que é RAM?", "explain_ram"),
    ("mostre o manual da placa", "retrieve_manual"),
    ("ela cabe no gabinete?", "compatibility"),
    ("adicione ela ao carrinho", "add_cart"),
    ("tem oferta na loja?", "offers"),
]
for group in range(30):
    for text, intent in templates:
        examples.append(
            {
                "group_id": f"c{group}",
                "text": text.replace("?", random.choice(["?", "", " por favor?"])),
                "intent": intent,
                "action": {"name": intent},
                "origin": "assistant_generated_reference_only",
            }
        )
groups = list({x["group_id"] for x in examples})
groups.sort()
random.shuffle(groups)
splits = {
    g: ("train" if i < 21 else "validation" if i < 25 else "test")
    for i, g in enumerate(groups)
}
for x in examples:
    x["split"] = splits[x["group_id"]]
random.shuffle(examples)
out = ROOT / "dados/examples_ai_review_only.jsonl"
if out.exists():
    raise SystemExit("Arquivo de referência já existe; não será sobrescrito.")
out.write_text(
    "\n".join(json.dumps(x, ensure_ascii=False) for x in examples), encoding="utf-8"
)
print(f"{len(examples)} exemplos em {out}")
