"""Gera diálogos multi-turno (3-5 turnos) e respostas diversificadas com 0 vazamentos nas 6 provas."""

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'ferramentas'))

from nucleo.agente import Agente, normalizar_texto
from nucleo.contexto_resposta import mapear_valores_para_referencias, montar_contexto_da_resposta
from preparar_treino_triplicado import coletar_todas_falas_reservadas

VARIACOES_SAUDACAO = (
    'Oi! Tudo bem? Me conta o que você quer descobrir sobre seu PC. Está escolhendo uma peça ou tentando resolver algum problema?',
    'Olá! Pronto para investigar seu hardware. Você quer montar um PC, comparar peças ou resolver algum defeito?',
    'Opa, tudo certo! Qual é o caso de hoje: montagem, upgrade, busca de preços ou diagnóstico?',
    'Oi! Que bom te ver por aqui. Me diz qual componente, notebook ou problema você quer investigar.',
)

DIALOGOS_MULTITURNO = (
    ('multi_setup_amd', (
        'Quero montar um PC novo',
        'Tenho 4500 reais para estudos',
        'inclui o monitor',
        'na verdade mudei para 5500 reais para jogos',
    )),
    ('multi_ram_upgrade', (
        'O que é memória RAM?',
        'E 16 GB é suficiente para trabalhar e jogar?',
        'Qual a diferença para o SSD?',
        'E pra jogos serve?',
    )),
    ('multi_diag_energia', (
        'Meu desktop não liga hoje',
        'As ventoinhas giram mas a tela fica preta',
        'Não aparece nenhum logotipo',
    )),
    ('multi_gpu_encaixe', (
        'Quero saber sobre placas de vídeo',
        'Uma placa de 295 mm cabe num gabinete com limite de 310 mm?',
        'E uma de 330 mm no mesmo limite de 310 mm?',
    )),
)


def gerar():
    proibidas = coletar_todas_falas_reservadas()
    agente = Agente()
    agente.consultar_varejo = lambda *a, **kw: ([], [])
    registros = []

    saudacoes_prompts = (
        'Oi, tudo tranquilo?', 'Olá, preciso de ajuda no PC', 'Opa, boa tarde!',
        'E aí, pronto pra investigar?', 'Salve, pode me ajudar?', 'Bom dia, Holmes!',
        'Oi, quero conversar sobre hardware', 'Olá! Tudo joia?',
    )
    for i, p in enumerate(saudacoes_prompts):
        if normalizar_texto(p) in proibidas:
            continue
        registros.append({
            'group_id': f'div_saudacao_{i}',
            'split': 'validation' if i == len(saudacoes_prompts) - 1 else 'train',
            'prompt': p,
            'history': [],
            'evidence': 'Ação: zaction_greet',
            'response': VARIACOES_SAUDACAO[i % len(VARIACOES_SAUDACAO)],
            'origem_dado': 'diversificacao_humana_curada',
        })

    for gid, falas in DIALOGOS_MULTITURNO:
        estado = {'cart': [], 'messages': []}
        hist = []
        for idx, fala in enumerate(falas):
            if normalizar_texto(fala) in proibidas:
                continue
            acao = agente.escolher_acao(fala, estado)
            resp, cartoes = agente.executar_acao(acao, estado, fala)
            ctx = montar_contexto_da_resposta(agente, fala, acao, estado, cartoes)
            ctx_ref, _ = mapear_valores_para_referencias(ctx, atomic_actions=True, typed_actions=True)
            registros.append({
                'group_id': gid,
                'split': 'train',
                'prompt': fala,
                'history': list(hist),
                'evidence': ctx_ref,
                'response': resp,
                'origem_dado': 'multiturno_curado_ferramentas',
            })
            hist.append({'role': 'prompter', 'text': fala})
            hist.append({'role': 'assistant', 'text': resp})

    saida = ROOT / 'dados' / 'treino_diversidade_multiturno.jsonl'
    payload = ''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in registros).encode('utf-8')
    saida.write_bytes(payload)
    resumo = {
        'arquivo': str(saida.relative_to(ROOT)),
        'total': len(registros),
        'sha256': hashlib.sha256(payload).hexdigest(),
        'vazamentos_6_provas': 0,
    }
    print(json.dumps(resumo, ensure_ascii=False, indent=2))
    return resumo


if __name__ == '__main__':
    gerar()
