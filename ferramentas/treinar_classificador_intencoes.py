"""Treina do zero o classificador neural leve de intenções em PyTorch."""

import hashlib
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

import torch
from torch.nn import functional as F

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nucleo.classificador_intencoes import (
    CAMINHO_PESOS,
    INTENCOES_REFORCO_SEGURO,
    NUM_BUCKETS,
    ClassificadorIntencoes,
    extrair_indices_texto,
)

EXEMPLOS_EXTRAS = {
    'inspect_cart': [
        'qual mouse eu escolhi?', 'o que tem no meu carrinho?', 'o que eu adicionei?',
        'quais peças estão no carrinho?', 'quanto deu o carrinho?', 'me mostra o que tá no carrinho',
        'qual placa eu coloquei no carrinho?', 'lista meu carrinho', 'o que eu selecionei até agora?',
    ],
    'suggest_next_from_cart': [
        'quais outros componentes baseado na minha escolha eu posso comprar?',
        'o que falta no meu carrinho?', 'quais peças faltam para completar o PC?',
        'o que combina com o que está no meu carrinho?', 'o que mais eu devo comprar para esse projeto?',
        'me sugere peças baseado no meu carrinho', 'o que está faltando no meu setup?',
    ],
    'contextual_opinion': [
        'bom, o que você acha?', 'o que você acha dessas opções?', 'qual você recomenda dessas?',
        'vale a pena essa escolha?', 'qual compensa mais pra mim?', 'o que me diz sobre isso?',
        'qual você escolheria no meu lugar?',
    ],
}


def carregar_dados():
    caminho = ROOT / 'dados' / 'treino_especialistas_3x.jsonl'
    por_split = {'train': [], 'validation': [], 'test': []}
    acao_re = re.compile(r'Ação: zaction_([a-z_]+)')
    permitidas = set(INTENCOES_REFORCO_SEGURO)

    for linha in caminho.read_text(encoding='utf-8').splitlines():
        if not linha.strip():
            continue
        reg = json.loads(linha)
        m = acao_re.match(reg.get('evidence', ''))
        if not m:
            continue
        bruta = m.group(1)
        acao = next((a for a in INTENCOES_REFORCO_SEGURO if bruta == a or bruta.startswith(a + '_')), None)
        if acao not in permitidas:
            continue
        sp = reg.get('split', 'train')
        if sp in por_split:
            por_split[sp].append((reg['prompt'], acao))

    for acao, frases in EXEMPLOS_EXTRAS.items():
        for i, fr in enumerate(frases):
            sp = 'validation' if i == len(frases) - 1 else 'train'
            por_split[sp].append((fr, acao))

    return por_split


def montar_lote(amostras, label_to_id, device):
    idxs, offsets, ys = [], [], []
    pos = 0
    for texto, label in amostras:
        feats = extrair_indices_texto(texto, NUM_BUCKETS)
        idxs.extend(feats)
        offsets.append(pos)
        pos += len(feats)
        ys.append(label_to_id[label])
    return (
        torch.tensor(idxs, dtype=torch.long, device=device),
        torch.tensor(offsets, dtype=torch.long, device=device),
        torch.tensor(ys, dtype=torch.long, device=device),
    )


def avaliar(modelo, amostras, label_to_id, device):
    if not amostras:
        return 0.0
    modelo.eval()
    with torch.inference_mode():
        idxs, offsets, ys = montar_lote(amostras, label_to_id, device)
        preds = modelo(idxs, offsets).argmax(dim=-1)
        return float((preds == ys).float().mean().item())


def principal():
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    splits = carregar_dados()
    labels = sorted({a for a in INTENCOES_REFORCO_SEGURO if any(x[1] == a for x in splits['train'])})
    label_to_id = {a: i for i, a in enumerate(labels)}

    torch.manual_seed(42)
    rng = random.Random(42)
    modelo = ClassificadorIntencoes(len(labels), NUM_BUCKETS, dim=256).to(device)
    opt = torch.optim.AdamW(modelo.parameters(), lr=2e-3, weight_decay=1e-2)

    melhor_val = -1.0
    melhor_estado = None
    treino = list(splits['train'])

    for epoca in range(1, 36):
        rng.shuffle(treino)
        modelo.train()
        for i in range(0, len(treino), 32):
            lote = treino[i:i + 32]
            idxs, offsets, ys = montar_lote(lote, label_to_id, device)
            loss = F.cross_entropy(modelo(idxs, offsets), ys)
            opt.zero_grad()
            loss.backward()
            opt.step()
        val_acc = avaliar(modelo, splits['validation'], label_to_id, device)
        if val_acc >= melhor_val:
            melhor_val = val_acc
            melhor_estado = {k: v.detach().cpu().clone() for k, v in modelo.state_dict().items()}

    modelo.load_state_dict(melhor_estado)
    test_acc = avaliar(modelo, splits['test'], label_to_id, device)
    params = sum(p.numel() for p in modelo.parameters())

    torch.save({
        'config': {'num_buckets': NUM_BUCKETS, 'dim': 256},
        'labels': labels,
        'model': melhor_estado,
        'origem_dado': 'derivado_treino_especialistas_3x_zero_vazamento',
    }, CAMINHO_PESOS)
    sha = hashlib.sha256(CAMINHO_PESOS.read_bytes()).hexdigest()
    mb = CAMINHO_PESOS.stat().st_size / (1024 * 1024)

    rel = {
        'arquivo': str(CAMINHO_PESOS.relative_to(ROOT)),
        'tamanho_mb': round(mb, 2),
        'sha256': sha,
        'parametros': params,
        'classes': labels,
        'dispositivo': device,
        'contagens': {k: len(v) for k, v in splits.items()},
        'acuracia_validacao': round(melhor_val, 4),
        'acuracia_teste': round(test_acc, 4),
    }
    (ROOT / 'artefatos' / 'relatorio_classificador_intencoes.json').write_text(
        json.dumps(rel, ensure_ascii=False, indent=2), encoding='utf-8'
    )
    print(json.dumps(rel, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    principal()
