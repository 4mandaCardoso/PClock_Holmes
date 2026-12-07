"""Teste técnico com IDs numéricos artificiais; não produz modelo do agente."""

import json, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import torch
from torch.nn import functional as F
from nucleo.modelo import TransformerCausal

torch.manual_seed(42)
device = "cuda" if torch.cuda.is_available() else "cpu"
model = TransformerCausal(64, dim=96, heads=4, layers=2, context=64).to(device)
optimizer = torch.optim.AdamW(model.parameters(), lr=0.001)
ids = torch.arange(33, device=device).remainder(64).unsqueeze(0)
started = time.perf_counter()
if device == "cuda":
    torch.cuda.reset_peak_memory_stats()
losses = []
for _ in range(5):
    logits = model(ids[:, :-1])
    loss = F.cross_entropy(logits.reshape(-1, 64), ids[:, 1:].reshape(-1))
    optimizer.zero_grad()
    loss.backward()
    optimizer.step()
    losses.append(float(loss.detach()))
if device == "cuda":
    torch.cuda.synchronize()
art = ROOT / "artefatos"
art.mkdir(exist_ok=True)
path = art / "smoke_checkpoint.pt"
torch.save(
    {
        "model": model.state_dict(),
        "optimizer": optimizer.state_dict(),
        "config": {"vocab_size": 64, "dim": 96, "heads": 4, "layers": 2, "context": 64},
        "purpose": "numeric_smoke_only",
    },
    path,
)
loaded = torch.load(path, map_location=device, weights_only=True)
model.load_state_dict(loaded["model"])
model.eval()
with torch.no_grad():
    shape = list(model(ids[:, :-1]).shape)
report = {
    "purpose": "numeric_smoke_only",
    "device": device,
    "gpu": torch.cuda.get_device_name(0) if device == "cuda" else None,
    "initial_loss": losses[0],
    "final_loss": losses[-1],
    "steps": 5,
    "logits_shape": shape,
    "parameters": sum(p.numel() for p in model.parameters()),
    "peak_vram_bytes": torch.cuda.max_memory_allocated() if device == "cuda" else None,
    "elapsed_seconds": round(time.perf_counter() - started, 2),
    "checkpoint": str(path),
}
(art / "smoke_gpu.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
print(json.dumps(report, indent=2))
