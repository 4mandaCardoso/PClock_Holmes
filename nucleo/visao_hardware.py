"""Classificador visual próprio (CNN leve em PyTorch), separado do OCR do Windows.

Atenção metodológica: esta CNN classifica o padrão visual geral da imagem em
quatro categorias preliminares e NÃO substitui o OCR nem confirma defeito físico
por si só.
"""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

import torch
from torch import nn

ROOT = Path(__file__).resolve().parents[1]
CAMINHO_PESOS_VISAO = ROOT / 'nucleo' / 'visao_hardware.pt'

CLASSES_VISAO = (
    'tela_azul',
    'placa_componente',
    'dano_conector',
    'fora_de_escopo',
)

DESCRICOES_VISAO = {
    'tela_azul': 'Indício visual de tela de erro (tela azul). Use o OCR para confirmar o código de parada.',
    'placa_componente': 'Indício visual de placa eletrônica ou componente de hardware. Confirme o modelo exato pela etiqueta.',
    'dano_conector': 'Hipótese visual preliminar de dano/anomalia física. Não ligue o equipamento se houver risco; descreva o dano.',
    'fora_de_escopo': 'Imagem sem padrão visual claro de hardware ou tela de erro.',
}


class ClassificadorVisaoHardware(nn.Module):
    """CNN leve própria em PyTorch (~100K parâmetros) para imagens RGB 64x64."""

    def __init__(self, num_classes: int = len(CLASSES_VISAO)):
        super().__init__()
        self.features = nn.Sequential(
            nn.Conv2d(3, 16, kernel_size=3, padding=1),
            nn.BatchNorm2d(16),
            nn.ReLU(inplace=True),
            nn.MaxPool2d(2),
            nn.Conv2d(16, 32, kernel_size=3, padding=1),
            nn.BatchNorm2d(32),
            nn.ReLU(inplace=True),
            nn.MaxPool2d(2),
            nn.Conv2d(32, 64, kernel_size=3, padding=1),
            nn.BatchNorm2d(64),
            nn.ReLU(inplace=True),
            nn.AdaptiveAvgPool2d((4, 4)),
        )
        self.classifier = nn.Sequential(
            nn.Flatten(),
            nn.Linear(64 * 4 * 4, 64),
            nn.ReLU(inplace=True),
            nn.Dropout(0.2),
            nn.Linear(64, num_classes),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.classifier(self.features(x))


def _bytes_para_tensor(dados: bytes, tamanho: int = 64) -> torch.Tensor | None:
    try:
        from PIL import Image
    except ImportError:
        return None
    try:
        img = Image.open(BytesIO(dados)).convert('RGB').resize((tamanho, tamanho))
        bruto = torch.tensor(list(img.getdata()), dtype=torch.float32).view(tamanho, tamanho, 3)
        return bruto.permute(2, 0, 1) / 255.0
    except Exception:
        return None


_CACHE_VISAO = None


def classificar_imagem_hardware(dados_imagem: bytes) -> dict | None:
    """Classifica os bytes de uma imagem com a CNN local. Retorna None se indisponível."""
    global _CACHE_VISAO
    if not CAMINHO_PESOS_VISAO.exists():
        return None
    tensor = _bytes_para_tensor(dados_imagem, 64)
    if tensor is None:
        return None
    if _CACHE_VISAO is None:
        salvo = torch.load(CAMINHO_PESOS_VISAO, map_location='cpu', weights_only=True)
        classes = tuple(salvo['classes'])
        modelo = ClassificadorVisaoHardware(len(classes)).eval()
        modelo.load_state_dict(salvo['model'])
        _CACHE_VISAO = (modelo, classes, salvo.get('origem_dado', 'sintetico'))
    modelo, classes, origem = _CACHE_VISAO
    with torch.inference_mode():
        probs = torch.softmax(modelo(tensor.unsqueeze(0))[0], dim=-1)
        conf, idx = probs.max(dim=-1)
        classe = classes[int(idx.item())]
    return {
        'classe': classe,
        'confianca': round(float(conf.item()), 4),
        'descricao': DESCRICOES_VISAO.get(classe, ''),
        'origem_modelo': origem,
    }
