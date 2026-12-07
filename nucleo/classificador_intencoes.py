"""Classificador neural leve de intenções treinado do zero em PyTorch."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from pathlib import Path

import torch
from torch import nn

ROOT = Path(__file__).resolve().parents[1]
CAMINHO_PESOS = ROOT / 'nucleo' / 'classificador_intencoes.pt'
NUM_BUCKETS = 4096

# Intenções seguras que podem ser acionadas como reforço quando as regras caem em clarify
INTENCOES_REFORCO_SEGURO = (
    'greet',
    'about_assistant',
    'out_of_domain',
    'acknowledge',
    'build_questions',
    'diagnose_power',
    'compare_ram_ssd',
    'ram_for_games',
    'suggest_gpu',
    'inspect_cart',
    'suggest_next_from_cart',
    'contextual_opinion',
)


def _normalizar(texto: str) -> str:
    limpo = ''.join(
        c for c in unicodedata.normalize('NFD', texto.casefold())
        if not unicodedata.combining(c)
    )
    return ' '.join(re.sub(r'[^\w\s]', ' ', limpo).split())


def extrair_indices_texto(texto: str, num_buckets: int = NUM_BUCKETS) -> list[int]:
    """Converte palavras e trigramas de caracteres em índices determinísticos (hash trick)."""
    plain = _normalizar(texto)
    if not plain:
        return [0]
    features: list[str] = []
    palavras = plain.split()
    features.extend(f'w:{p}' for p in palavras)
    for i in range(len(palavras) - 1):
        features.append(f'b:{palavras[i]}_{palavras[i + 1]}')
    marcado = f' {plain} '
    for i in range(len(marcado) - 2):
        features.append(f'c:{marcado[i:i + 3]}')
    indices = []
    for feat in features:
        h = int(hashlib.blake2b(feat.encode('utf-8'), digest_size=4).hexdigest(), 16)
        indices.append(1 + (h % (num_buckets - 1)))
    return indices or [0]


class ClassificadorIntencoes(nn.Module):
    """Rede neural leve (~1,2M parâmetros) com EmbeddingBag + MLP para classificar intenções."""

    def __init__(self, num_classes: int, num_buckets: int = NUM_BUCKETS, dim: int = 256):
        super().__init__()
        self.emb = nn.EmbeddingBag(num_buckets, dim, mode='mean', padding_idx=0)
        self.net = nn.Sequential(
            nn.LayerNorm(dim),
            nn.Linear(dim, dim),
            nn.GELU(),
            nn.Dropout(0.15),
            nn.Linear(dim, num_classes),
        )

    def forward(self, indices: torch.Tensor, offsets: torch.Tensor) -> torch.Tensor:
        return self.net(self.emb(indices, offsets))


_CACHE = None


def prever_intencao_neural(texto: str, limiar: float = 0.90) -> tuple[str | None, float]:
    """Prevê uma intenção segura com confiança >= limiar. Retorna (acao_ou_None, confianca)."""
    global _CACHE
    if not texto or len(texto.strip()) < 4:
        return None, 0.0
    if _CACHE is None:
        if not CAMINHO_PESOS.exists():
            return None, 0.0
        salvo = torch.load(CAMINHO_PESOS, map_location='cpu', weights_only=True)
        labels = salvo['labels']
        cfg = salvo['config']
        modelo = ClassificadorIntencoes(len(labels), cfg['num_buckets'], cfg['dim']).eval()
        modelo.load_state_dict(salvo['model'])
        _CACHE = (modelo, labels, cfg['num_buckets'])
    modelo, labels, nb = _CACHE
    idxs = extrair_indices_texto(texto, nb)
    with torch.inference_mode():
        logits = modelo(torch.tensor(idxs, dtype=torch.long), torch.tensor([0], dtype=torch.long))
        probs = torch.softmax(logits[0], dim=-1)
        conf, idx = probs.max(dim=-1)
        acao = labels[int(idx.item())]
        valor = float(conf.item())
    if valor >= limiar and acao in INTENCOES_REFORCO_SEGURO:
        return acao, valor
    return None, valor
