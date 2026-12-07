"""Avalia a referência clássica apenas com dados revisados e sem vazamento."""

import hashlib
import json
import sys
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def principal():
    path = ROOT / "dados" / "exemplos_treinamento.jsonl"
    rows = [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if not rows or any(
        row.get("review_status") not in ("user_reviewed", "licensed_source")
        for row in rows
    ):
        raise SystemExit(
            "Avaliação bloqueada: os exemplos precisam de revisão ou licença documentada."
        )
    if any(row.get('origin') not in ('user_authored', 'synthetic_user_scenarios', 'licensed_source') for row in rows):
        raise SystemExit('Avaliação bloqueada: origem não autorizada para o corpus principal.')
    groups, texts = {}, {}
    for row in rows:
        for index, key in (
            (groups, row["group_id"]),
            (texts, row["text"].strip().casefold()),
        ):
            if key in index and index[key] != row["split"]:
                raise SystemExit("Vazamento detectado entre partições.")
            index[key] = row["split"]
    train = [row for row in rows if row["split"] == "train"]
    test = [row for row in rows if row["split"] == "test"]
    if not train or not test or len({r["intent"] for r in train}) < 2:
        raise SystemExit(
            "São necessários treino, teste e pelo menos duas classes de intenção."
        )
    vectorizer = TfidfVectorizer(ngram_range=(1, 2))
    model = LogisticRegression(max_iter=1000, random_state=42)
    model.fit(
        vectorizer.fit_transform([row["text"] for row in train]),
        [row["intent"] for row in train],
    )
    predicted = model.predict(vectorizer.transform([row["text"] for row in test]))
    result = {
        "baseline": "TF-IDF + regressão logística",
        "test_examples": len(test),
        "classification": classification_report(
            [row["intent"] for row in test],
            predicted,
            output_dict=True,
            zero_division=0,
        ),
        "transformer": "Não avaliado: checkpoint principal ausente.",
        "fidelidade_e_referencia": "Não avaliadas neste relatório.",
    }
    checkpoint_path = ROOT / "artefatos" / "checkpoints" / "minimo.pt"
    if checkpoint_path.exists():
        import torch
        from nucleo.inferencia import ModeloLocalDeAcao

        checkpoint = torch.load(checkpoint_path, map_location="cpu", weights_only=True)
        if (
            checkpoint.get("dataset_sha256")
            != hashlib.sha256(path.read_bytes()).hexdigest()
        ):
            raise SystemExit(
                "Checkpoint não corresponde ao dataset de teste informado."
            )
        scorer = ModeloLocalDeAcao(checkpoint_path)
        outputs = [scorer.pontuar(row["text"]) for row in test]
        transformer_predictions = [item.get("action", "fallback") for item in outputs]
        result["transformer"] = {
            "classification": classification_report(
                [row["intent"] for row in test],
                transformer_predictions,
                output_dict=True,
                zero_division=0,
            ),
            "fallbacks": sum(item["status"] == "fallback" for item in outputs),
            "errors": [
                {
                    "text": row["text"],
                    "expected": row["intent"],
                    "predicted": prediction,
                }
                for row, prediction in zip(test, transformer_predictions)
                if row["intent"] != prediction
            ],
            "method": "Pontuação comparativa das ações permitidas; não mede geração livre.",
        }
    output = ROOT / "artefatos" / "evaluation.json"
    output.parent.mkdir(exist_ok=True)
    output.write_text(
        json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    principal()
