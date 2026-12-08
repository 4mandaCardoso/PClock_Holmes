"""Treino por preferência (DPO — Direct Preference Optimization) em PyTorch local.

Ensina o TransformerCausal a preferir respostas auditadas e naturais frente a
respostas rejeitadas pela auditoria (repetições, contradições, frases cortadas).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

import torch
from torch.nn import functional as F

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nucleo.coleta_aprendizado import FILA_APRENDIZADO
from nucleo.modelo import TransformerCausal
from nucleo.tokenizador import TokenizadorBPE
from nucleo.agente import normalizar_texto

# Pares contrastivos de referência para DPO (zero vazamento das 6 provas)
PARES_CONTRASTIVOS_BASE = {
    'conversa': [
        (
            'Pergunta: Me dá uma receita de bolo Evidência: Ação: zaction_out_of_domain Resposta:',
            'Esse assunto foge do meu foco principal, que é hardware e manutenção de computadores, notebooks, celulares e microcontroladores. Me conta se você quer escolher uma peça, comparar modelos ou resolver algum problema no PC ou notebook.',
            'Esse assunto foge do meu foco principal, que é hardware e manutenção de computadores, notebooks, celulares e microcontroladores. Me conta se você quer escolher uma peça, comparar modelos ou resolver algum problema no PC ou noteboom.',
        ),
        (
            'Pergunta: E pra jogar serve? Evidência: Ação: zaction_ram_for_games Resposta:',
            'Pra jogar, a RAM ajuda a manter os dados do jogo e de outros programas disponíveis ao mesmo tempo. Se já tem memória sobrando, adicionar mais costuma mudar pouco. Eu começaria pelos requisitos recomendados do jogo e pelo uso de memória com ele aberto. Qual jogo você tem em mente?',
            'Prar, confira o tipo de ram já tem instalada?',
        ),
        (
            'Pergunta: Oi, como vai? Evidência: Ação: zaction_greet Resposta:',
            'Oi! Tudo bem? Me conta o que você quer descobrir sobre seu PC. Está escolhendo uma peça ou tentando resolver algum problema?',
            'Não peguei bem o que você quer investigar. Me conta um pouco mais.',
        ),
        (
            'Pergunta: Quem é você? Evidência: Ação: zaction_about_assistant Resposta:',
            'Sou o PClock Holmes, assistente local especialista em hardware. Posso ajudar a escolher peças, comparar fichas oficiais, verificar encaixe e compatibilidade no carrinho, consultar ofertas online e fazer triagem de sintomas ou códigos de erro do PC. Sobre qual computador ou peça você quer conversar?',
            'Sou uma ia generica de internet sem foco.',
        ),
    ],
    'compras': [
        (
            'Pergunta: inclui o monitor Evidência: Ação: zaction_describe_goal_common; usage_goal: estudos; includes_monitor: True Resposta:',
            'Até aqui temos foco em estudos, monitor incluído. Quanto você quer gastar?',
            'Até aqui temos um teto de foco em estudos. O orçamento inclui o monitor ou é só para o PC?',
        ),
        (
            'Pergunta: só o PC Evidência: Ação: zaction_describe_goal_sopc; usage_goal: trabalho; includes_monitor: False Resposta:',
            'Até aqui temos foco em trabalho, só o PC. Quanto você quer gastar?',
            'Até aqui temos um teto de foco em trabalho. O orçamento inclui o monitor ou é só o PC?',
        ),
    ],
}


def _log_prob_resposta(modelo, ids_prefixo: list[int], ids_resp: list[int], context: int, device: str) -> torch.Tensor:
    completo = (ids_prefixo + ids_resp + [2])[-(context + 1):]
    if len(completo) < 2:
        return torch.tensor(0.0, device=device)
    x = torch.tensor([completo[:-1]], dtype=torch.long, device=device)
    y = torch.tensor([completo[1:]], dtype=torch.long, device=device)
    logits = modelo(x)
    log_probs = F.log_softmax(logits, dim=-1)
    alvo = log_probs.gather(-1, y.unsqueeze(-1)).squeeze(-1)[0]
    inicio_resp = max(0, len(completo) - 1 - (len(ids_resp) + 1))
    return alvo[inicio_resp:].mean()


def coletar_pares_dpo(dominio: str, caminho_fila: Path = FILA_APRENDIZADO, *,
                     reservadas=(), usar_base=True) -> list[tuple[str, str, str]]:
    proibidas = set(reservadas)
    pares = [
        (prefixo, escolhida, rejeitada)
        for prefixo, escolhida, rejeitada in (PARES_CONTRASTIVOS_BASE.get(dominio, ()) if usar_base else ())
        if normalizar_texto(prefixo.removeprefix("Pergunta: ").split(" Evidência:", 1)[0]) not in proibidas
    ]
    vistos = set()
    if caminho_fila.exists():
        for linha in caminho_fila.read_text(encoding='utf-8').splitlines():
            if not linha.strip():
                continue
            try:
                reg = json.loads(linha)
            except ValueError:
                continue
            if not isinstance(reg, dict) or reg.get('dominio') != dominio:
                continue
            prompt = normalizar_texto(str(reg.get("prompt") or ""))
            if not prompt or prompt in proibidas or prompt in vistos:
                continue
            if reg.get('response') and reg.get('rejected') and reg.get('evidence'):
                if reg['response'] != reg['rejected'] and '(aguardando revisão humana)' not in reg['response']:
                    pref = f"Pergunta: {reg['prompt']} Evidência: {reg['evidence']} Resposta:"
                    pares.append((pref, reg['response'], reg['rejected']))
                    vistos.add(prompt)
    return pares


def treinar_dpo(checkpoint: Path, dominio: str, passos: int = 40, beta: float = 0.1,
                lr: float = 2e-5, unfreeze_layers: int = 2, caminho_fila: Path = FILA_APRENDIZADO,
                reservadas=(), usar_base=True) -> dict:
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    salvo = torch.load(checkpoint, map_location='cpu', weights_only=True)
    cfg = salvo['config']
    tok = TokenizadorBPE(
        salvo['tokenizer']['vocab'],
        [tuple(p) for p in salvo['tokenizer']['merges']],
    )
    pesos_f32 = {k: (v.float() if v.is_floating_point() else v) for k, v in salvo['model'].items()}

    policy = TransformerCausal(len(tok.vocab), **cfg).to(device)
    policy.load_state_dict(pesos_f32)
    ref = TransformerCausal(len(tok.vocab), **cfg).to(device).eval()
    ref.load_state_dict(pesos_f32)
    for p in ref.parameters():
        p.requires_grad_(False)

    # Congela camadas iniciais e ajusta apenas os blocos finais + projeção de saída
    total_camadas = cfg['layers']
    inicio_descong = max(0, total_camadas - unfreeze_layers)
    for nome, p in policy.named_parameters():
        descong = nome.startswith(('norm.', 'output.')) or any(
            nome.startswith(f'blocks.layers.{i}.') for i in range(inicio_descong, total_camadas)
        )
        p.requires_grad_(descong)

    pares_brutos = coletar_pares_dpo(dominio, caminho_fila, reservadas=reservadas, usar_base=usar_base)
    codificados = []
    for pref, esc, rej in pares_brutos:
        ip, ie, ir = tok.codificar(pref), tok.codificar(esc), tok.codificar(rej)
        if ie and ir and 3 not in ip and 3 not in ie and 3 not in ir:
            codificados.append((ip, ie, ir))
    if not codificados:
        raise ValueError(f'Nenhum par DPO utilizável para o domínio {dominio}.')

    opt = torch.optim.AdamW([p for p in policy.parameters() if p.requires_grad], lr=lr, weight_decay=0.01)
    perdas = []
    policy.train()
    for step in range(1, passos + 1):
        ip, ie, ir = codificados[(step - 1) % len(codificados)]
        pi_w = _log_prob_resposta(policy, ip, ie, cfg['context'], device)
        pi_l = _log_prob_resposta(policy, ip, ir, cfg['context'], device)
        with torch.inference_mode():
            ref_w = _log_prob_resposta(ref, ip, ie, cfg['context'], device)
            ref_l = _log_prob_resposta(ref, ip, ir, cfg['context'], device)
        vantagem = beta * ((pi_w - ref_w) - (pi_l - ref_l))
        # Pequeno termo SFT na escolhida evita desvio da distribuição base
        loss = -F.logsigmoid(vantagem) - 0.15 * pi_w
        opt.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(policy.parameters(), 1.0)
        opt.step()
        perdas.append(float(loss.item()))

    carimbo = datetime.now().strftime('%Y%m%d_%H%M%S')
    pasta_run = ROOT / 'artefatos' / 'runs' / f'dpo_{dominio}_{carimbo}'
    pasta_run.mkdir(parents=True, exist_ok=True)
    destino = pasta_run / 'best.pt'
    novo_salvo = dict(salvo)
    novo_salvo['model'] = {k: v.detach().cpu().half() if v.is_floating_point() else v.detach().cpu() for k, v in policy.state_dict().items()}
    novo_salvo['dpo_info'] = {'beta': beta, 'passos': passos, 'pares': len(codificados), 'lr': lr}
    torch.save(novo_salvo, destino)
    sha = hashlib.sha256(destino.read_bytes()).hexdigest()

    rel = {
        'dominio': dominio,
        'checkpoint_origem': str(checkpoint),
        'checkpoint_dpo': str(destino.relative_to(ROOT)),
        'sha256': sha,
        'pares_dpo': len(codificados),
        'pares_descartados_tokenizador': len(pares_brutos) - len(codificados),
        'passos': passos,
        'perda_inicial': round(perdas[0], 4),
        'perda_final': round(perdas[-1], 4),
        'dispositivo': device,
    }
    (ROOT / 'artefatos' / f'relatorio_dpo_{dominio}_{carimbo}.json').write_text(
        json.dumps(rel, ensure_ascii=False, indent=2), encoding='utf-8'
    )
    return rel


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--dominio', choices=('conversa', 'compras', 'catalogo', 'encaixe', 'diagnostico'), default='conversa')
    parser.add_argument('--checkpoint', type=Path, default=None)
    parser.add_argument('--passos', type=int, default=40)
    parser.add_argument('--beta', type=float, default=0.1)
    parser.add_argument('--lr', type=float, default=2e-5)
    parser.add_argument('--fila', type=Path, default=FILA_APRENDIZADO)
    args = parser.parse_args()
    ckpt = args.checkpoint or (ROOT / 'artefatos' / 'pesos_publicados' / f'{args.dominio}.pt')
    from preparar_treino_triplicado import coletar_todas_falas_reservadas
    print(json.dumps(treinar_dpo(ckpt, args.dominio, args.passos, args.beta, args.lr,
                                caminho_fila=args.fila, reservadas=coletar_todas_falas_reservadas()),
                     ensure_ascii=False, indent=2))
