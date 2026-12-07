"""Treino causal local; somente exemplos explicitamente revisados ou licenciados."""

import argparse, hashlib, json, random, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import torch
from torch.nn import functional as F
from nucleo.modelo import TransformerCausal
from nucleo.tokenizador import TokenizadorBPE


def principal():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--profile", choices=["cpu-minimo", "gpu-inicial"], default="cpu-minimo"
    )
    parser.add_argument("--steps", type=int, default=20)
    parser.add_argument(
        "--dataset", type=Path, default=ROOT / "dados/exemplos_treinamento.jsonl"
    )
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if args.steps < 1:
        parser.error("--steps deve ser positivo")
    rows = [
        json.loads(line)
        for line in args.dataset.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if not rows or any(
        x.get("review_status") not in ("user_reviewed", "licensed_source") for x in rows
    ):
        raise SystemExit(
            "Treino bloqueado: revise e marque todos os exemplos com review_status=user_reviewed ou licensed_source com licença documentada."
        )
    if any(x.get('origin') not in ('user_authored', 'synthetic_user_scenarios', 'licensed_source') for x in rows):
        raise SystemExit('Treino bloqueado: origem não autorizada. Exemplos anteriores gerados por IA servem apenas para revisão, não para treino.')
    groups = {}
    texts = {}
    for x in rows:
        if (
            x.get("split") not in ("train", "validation", "test")
            or not x.get("group_id")
            or not x.get("text")
            or not x.get("intent")
        ):
            raise SystemExit("Registro incompleto.")
        for mapping, key in (
            (groups, x["group_id"]),
            (texts, x["text"].strip().casefold()),
        ):
            if key in mapping and mapping[key] != x["split"]:
                raise SystemExit(
                    "Vazamento detectado entre partições: grupo ou texto repetido."
                )
            mapping[key] = x["split"]
    train = [x["text"] + " ação: " + x["intent"] for x in rows if x["split"] == "train"]
    if not train or not any(x["split"] == "test" for x in rows):
        raise SystemExit("São necessários dados de treino e teste separados.")
    cfg = {
        "cpu-minimo": dict(dim=96, heads=4, layers=2, context=64),
        "gpu-inicial": dict(dim=256, heads=4, layers=4, context=256),
    }[args.profile]
    if args.profile == "gpu-inicial" and not torch.cuda.is_available():
        raise SystemExit(
            "CUDA indisponível. Use --profile cpu-minimo ou verifique o ambiente."
        )
    device = "cuda" if args.profile == "gpu-inicial" else "cpu"
    seed = 42
    random.seed(seed)
    torch.manual_seed(seed)
    art = ROOT / "artefatos"
    (art / "checkpoints").mkdir(parents=True, exist_ok=True)
    checkpoint = art / "checkpoints/minimo.pt"
    digest = hashlib.sha256(args.dataset.read_bytes()).hexdigest()
    if args.resume:
        saved = torch.load(checkpoint, map_location=device, weights_only=False)
        if saved["dataset_sha256"] != digest or saved["config"] != cfg:
            raise SystemExit("Dataset ou configuração diverge do checkpoint.")
        tok = TokenizadorBPE(
            saved["tokenizer"]["vocab"],
            [tuple(x) for x in saved["tokenizer"]["merges"]],
        )
    else:
        tok = TokenizadorBPE().treinar(train, 4000)
    sequences = [tok.codificar(t) for t in train]
    if any(len(x) > cfg["context"] + 1 for x in sequences):
        raise SystemExit(
            "Exemplo excede o contexto; não será truncado silenciosamente."
        )
    model = TransformerCausal(len(tok.vocab), **cfg).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=3e-4)
    done = 0
    if args.resume:
        model.load_state_dict(saved["model"])
        opt.load_state_dict(saved["optimizer"])
        done = saved["step"]
        torch.set_rng_state(saved["rng_cpu"])
        if device == "cuda" and saved.get("rng_cuda") is not None:
            torch.cuda.set_rng_state(saved["rng_cuda"])
    if device == "cuda":
        torch.cuda.reset_peak_memory_stats()
    start = time.perf_counter()
    losses = []
    for step in range(done, done + args.steps):
        ids = sequences[step % len(sequences)]
        if len(ids) < 2:
            raise SystemExit("Exemplo tokenizado curto demais.")
        x = torch.tensor([ids[:-1]], device=device)
        y = torch.tensor([ids[1:]], device=device)
        loss = F.cross_entropy(model(x).reshape(-1, len(tok.vocab)), y.reshape(-1))
        opt.zero_grad()
        loss.backward()
        grad = float(model.token_embedding.weight.grad.norm())
        opt.step()
        losses.append(float(loss.detach()))
    if device == "cuda":
        torch.cuda.synchronize()
    saved = {
        "model": model.state_dict(),
        "optimizer": opt.state_dict(),
        "config": cfg,
        "tokenizer": {"vocab": tok.vocab, "merges": tok.merges},
        "seed": seed,
        "step": done + args.steps,
        "dataset_sha256": digest,
        "rng_cpu": torch.get_rng_state(),
        "rng_cuda": torch.cuda.get_rng_state() if device == "cuda" else None,
    }
    torch.save(saved, checkpoint)
    tok.salvar(art / "tokenizer.json")
    report = {
        "device": device,
        "torch": torch.__version__,
        "seed": seed,
        "parameters": sum(p.numel() for p in model.parameters()),
        "steps_total": done + args.steps,
        "loss_first": losses[0],
        "loss_last": losses[-1],
        "gradient_norm": grad,
        "seconds": time.perf_counter() - start,
        "peak_vram_bytes": (
            torch.cuda.max_memory_allocated() if device == "cuda" else None
        ),
        "dataset_sha256": digest,
        "checkpoint": str(checkpoint),
        "warning": "Teste mínimo não demonstra qualidade de respostas.",
    }
    (art / "run.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    principal()
