"""Classifica ações válidas com um checkpoint próprio, sem executar a ação."""

import math
from pathlib import Path

import torch
from torch.nn import functional as F

from .modelo import TransformerCausal
from .tokenizador import TokenizadorBPE

ALLOWED = ("explain_ram", "retrieve_manual", "compatibility", "add_cart", "offers")


class ModeloLocalDeAcao:
    """Calcula a probabilidade de cada rótulo após a pergunta, sem usar rede."""

    def __init__(self, path: Path, device="cpu"):
        checkpoint = torch.load(path, map_location=device, weights_only=True)
        cfg = checkpoint["config"]
        token_data = checkpoint["tokenizer"]
        self.tokenizer = TokenizadorBPE(
            token_data["vocab"], [tuple(x) for x in token_data["merges"]]
        )
        self.model = TransformerCausal(len(self.tokenizer.vocab), **cfg).to(device)
        self.model.load_state_dict(checkpoint["model"])
        self.model.eval()
        self.context = cfg["context"]
        self.device = device

    def pontuar(self, text):
        """Retorna rótulos e pontuações relativas; não representa confiança calibrada."""
        prefix = text + " ação:"
        prefix_ids = self.tokenizer.codificar(prefix)
        if 3 in prefix_ids:
            return {
                "status": "fallback",
                "reason": "Texto contém tokens desconhecidos.",
            }
        results = []
        for action in ALLOWED:
            ids = self.tokenizer.codificar(prefix + " " + action)
            if len(ids) > self.context + 1 or len(ids) <= len(prefix_ids) or 3 in ids:
                return {
                    "status": "fallback",
                    "reason": "Texto ou ação fora do contexto ou vocabulário.",
                }
            input_ids = torch.tensor([ids[:-1]], device=self.device)
            target = torch.tensor(ids[1:], device=self.device)
            with torch.no_grad():
                logits = self.model(input_ids)[0]
                losses = F.cross_entropy(logits, target, reduction="none")
            pontuar = -float(losses[len(prefix_ids) - 1 :].mean())
            if not math.isfinite(pontuar):
                return {"status": "fallback", "reason": "Pontuação inválida."}
            results.append((action, pontuar))
        results.sort(key=lambda item: item[1], reverse=True)
        return {
            "status": "experimental",
            "action": results[0][0],
            "scores": dict(results),
        }
