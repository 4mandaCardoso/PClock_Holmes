"""Treina a CNN leve de visão computacional separada do OCR com data augmentation e matriz de confusão."""

import hashlib
import json
import sys
from pathlib import Path

import torch
from torch.nn import functional as F

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nucleo.visao_hardware import CAMINHO_PESOS_VISAO, CLASSES_VISAO, ClassificadorVisaoHardware


def aplicar_augmentation(img: torch.Tensor, gen: torch.Generator) -> torch.Tensor:
    """Aplica variações realistas de iluminação, contraste, espelhamento e ruído de sensor."""
    if torch.rand(1, generator=gen).item() > 0.5:
        img = torch.flip(img, dims=[2])
    brilho = 0.85 + torch.rand(1, generator=gen).item() * 0.30
    contraste = 0.85 + torch.rand(1, generator=gen).item() * 0.30
    media = img.mean(dim=(1, 2), keepdim=True)
    img = (img - media) * contraste + media * brilho
    ruido = torch.randn(img.shape, generator=gen) * 0.035
    return (img + ruido).clamp(0.0, 1.0)


def gerar_amostra_sintetica(classe_idx: int, gen: torch.Generator, tamanho: int = 64) -> torch.Tensor:
    """Gera padrão visual sintético variado (com múltiplos estilos por classe) para protótipo de visão."""
    img = torch.zeros(3, tamanho, tamanho)
    if classe_idx == 0:  # tela_azul: fundo azul Windows (vários tons) + texto branco + QR/carinha
        img[0] = 0.02 + torch.rand(1, generator=gen) * 0.14
        img[1] = 0.25 + torch.rand(1, generator=gen) * 0.30
        img[2] = 0.65 + torch.rand(1, generator=gen) * 0.30
        inicio_y = int(torch.randint(8, 18, (1,), generator=gen).item())
        for linha in range(inicio_y, 56, int(torch.randint(5, 9, (1,), generator=gen).item())):
            larg = int(torch.randint(14, 48, (1,), generator=gen).item())
            img[:, linha:linha + 2, 6:6 + larg] = 0.90 + torch.rand(1, generator=gen) * 0.10
        # Bloco QR no canto inferior esquerdo
        img[:, 44:54, 6:16] = 0.92
        img[:, 46:52, 8:14] = 0.15
    elif classe_idx == 1:  # placa_componente: PCB verde, azul, preta ou vermelha + trilhas + pinos/chips
        paleta = int(torch.randint(0, 4, (1,), generator=gen).item())
        cores = ((0.08, 0.38, 0.18), (0.06, 0.20, 0.42), (0.12, 0.13, 0.16), (0.42, 0.10, 0.12))
        r, g, b = cores[paleta]
        img[0], img[1], img[2] = r, g, b
        passo = int(torch.randint(6, 11, (1,), generator=gen).item())
        for pos in range(4, 60, passo):
            img[1, pos:pos + 1, :] = min(1.0, g + 0.30)
            img[0, :, pos:pos + 1] = min(1.0, r + 0.25)
        for _ in range(int(torch.randint(2, 5, (1,), generator=gen).item())):
            y = int(torch.randint(6, 46, (1,), generator=gen).item())
            x = int(torch.randint(6, 46, (1,), generator=gen).item())
            h = int(torch.randint(8, 16, (1,), generator=gen).item())
            w = int(torch.randint(8, 16, (1,), generator=gen).item())
            img[:, y:y + h, x:x + w] = 0.10
            img[0, y:y + h, x:x + 2] = 0.78
            img[1, y:y + h, x:x + 2] = 0.72
    elif classe_idx == 2:  # dano_conector: superfície cinza/vidro + trincas ramificadas ou mancha de oxidação/queima
        base = 0.20 + torch.rand(1, generator=gen) * 0.35
        img[:] = base
        for ramo in range(2):
            desloc_y = int(torch.randint(-10, 11, (1,), generator=gen).item())
            for k in range(6, 58):
                desl = int(torch.randint(-2, 3, (1,), generator=gen).item())
                y = max(0, min(tamanho - 1, (k if ramo == 0 else tamanho - 1 - k) + desloc_y + desl))
                img[:, y, k] = 0.94
        cy = int(torch.randint(16, 48, (1,), generator=gen).item())
        cx = int(torch.randint(16, 48, (1,), generator=gen).item())
        img[0, cy - 7:cy + 7, cx - 7:cx + 7] = 0.42
        img[1, cy - 7:cy + 7, cx - 7:cx + 7] = 0.18
        img[2, cy - 7:cy + 7, cx - 7:cx + 7] = 0.07
    else:  # fora_de_escopo: cenas comuns (gradientes quentes, blocos coloridos, texturas suaves)
        cor = torch.rand(3, 1, 1, generator=gen) * 0.75 + 0.15
        cor[2] = min(float(cor[2].item()), 0.50)
        img[:] = cor
        grad = torch.linspace(-0.15, 0.25, tamanho).view(1, tamanho, 1)
        img = (img + grad).clamp(0.0, 1.0)
        by = int(torch.randint(10, 40, (1,), generator=gen).item())
        bx = int(torch.randint(10, 40, (1,), generator=gen).item())
        img[:, by:by + 16, bx:bx + 16] = (cor.squeeze() * 0.7 + 0.2).view(3, 1, 1).clamp(0.0, 1.0)
    return aplicar_augmentation(img, gen)


def criar_split(qtd_por_classe: int, seed: int):
    gen = torch.Generator().manual_seed(seed)
    xs, ys = [], []
    for c in range(len(CLASSES_VISAO)):
        for _ in range(qtd_por_classe):
            xs.append(gerar_amostra_sintetica(c, gen))
            ys.append(c)
    return torch.stack(xs), torch.tensor(ys, dtype=torch.long)


def metricas_por_classe(preds: torch.Tensor, alvos: torch.Tensor):
    n = len(CLASSES_VISAO)
    matriz = [[0] * n for _ in range(n)]
    for p, y in zip(preds.tolist(), alvos.tolist()):
        matriz[y][p] += 1
    detalhes = {}
    for c, nome in enumerate(CLASSES_VISAO):
        vp = matriz[c][c]
        fp = sum(matriz[r][c] for r in range(n) if r != c)
        fn = sum(matriz[c][k] for k in range(n) if k != c)
        prec = vp / (vp + fp) if (vp + fp) else 0.0
        rec = vp / (vp + fn) if (vp + fn) else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
        detalhes[nome] = {'precisao': round(prec, 4), 'revocacao': round(rec, 4), 'f1': round(f1, 4)}
    return matriz, detalhes


def principal():
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    x_tr, y_tr = criar_split(400, 202611)
    x_val, y_val = criar_split(80, 202612)
    x_te, y_te = criar_split(80, 202613)

    torch.manual_seed(42)
    modelo = ClassificadorVisaoHardware(len(CLASSES_VISAO)).to(device)
    opt = torch.optim.AdamW(modelo.parameters(), lr=2e-3, weight_decay=1e-3)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=25)

    melhor_val = -1.0
    melhor_estado = None
    for epoca in range(1, 26):
        modelo.train()
        perm = torch.randperm(len(x_tr))
        for i in range(0, len(x_tr), 32):
            idx = perm[i:i + 32]
            bx, by = x_tr[idx].to(device), y_tr[idx].to(device)
            loss = F.cross_entropy(modelo(bx), by)
            opt.zero_grad()
            loss.backward()
            opt.step()
        sched.step()
        modelo.eval()
        with torch.inference_mode():
            val_acc = float((modelo(x_val.to(device)).argmax(dim=-1) == y_val.to(device)).float().mean().item())
        if val_acc >= melhor_val:
            melhor_val = val_acc
            melhor_estado = {k: v.detach().cpu().clone() for k, v in modelo.state_dict().items()}

    modelo.load_state_dict(melhor_estado)
    modelo.eval()
    with torch.inference_mode():
        preds_te = modelo(x_te.to(device)).argmax(dim=-1).cpu()
        test_acc = float((preds_te == y_te).float().mean().item())
    matriz, por_classe = metricas_por_classe(preds_te, y_te)

    params = sum(p.numel() for p in modelo.parameters())
    torch.save({
        'classes': list(CLASSES_VISAO),
        'model': melhor_estado,
        'origem_dado': 'sintetico_estruturado_com_augmentation_prototipo_visao',
    }, CAMINHO_PESOS_VISAO)
    sha = hashlib.sha256(CAMINHO_PESOS_VISAO.read_bytes()).hexdigest()
    mb = CAMINHO_PESOS_VISAO.stat().st_size / (1024 * 1024)

    rel = {
        'arquivo': str(CAMINHO_PESOS_VISAO.relative_to(ROOT)),
        'tamanho_mb': round(mb, 3),
        'sha256': sha,
        'parametros': params,
        'classes': list(CLASSES_VISAO),
        'dispositivo': device,
        'amostras': {'train': len(x_tr), 'validation': len(x_val), 'test': len(x_te)},
        'origem_dado': 'sintetico_estruturado_com_augmentation_prototipo_visao',
        'nota_metodologica': 'CNN própria treinada do zero com data augmentation sobre padrões sintéticos para arquitetura de visão separada do OCR; requer base fotográfica licenciada real para uso diagnóstico clínico.',
        'acuracia_validacao': round(melhor_val, 4),
        'acuracia_teste': round(test_acc, 4),
        'matriz_confusao_teste': matriz,
        'metricas_por_classe': por_classe,
    }
    (ROOT / 'artefatos' / 'relatorio_visao_hardware.json').write_text(
        json.dumps(rel, ensure_ascii=False, indent=2), encoding='utf-8'
    )
    print(json.dumps(rel, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    principal()
