"""Triplica o volume de treino (>3x sobre v12) reservando todas as 6 provas (74 + 8 + 6 + A + B + C)."""

import hashlib
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'ferramentas'))

from avaliar_provas_divergentes import PROVAS_DIVERGENTES
from verificar_ativacao import CASES as RELEASE_CASES, FRESH_CASES
from competir_agentes import CASES as COMPETITION_CASES
from nucleo.agente import Agente, normalizar_texto
from nucleo.roteamento_especialistas import DOMINIOS_ESPECIALIZADOS, dominio_do_contexto
from preparar_especialistas_v2 import (
    atribuir_split_por_grupo,
    carregar_fontes_reparo_existentes,
    cenarios_catalogo,
    cenarios_compras,
    cenarios_conversa,
    cenarios_diagnostico,
    cenarios_encaixe,
    cenarios_varejo_simulado,
    processar_grupo,
)


def coletar_todas_falas_reservadas():
    """Bloqueia todas as falas das 6 provas: 74 originais, 8 ativação, 6 suplementar e 36 divergentes (A, B, C)."""
    proibidas = set()
    for grupo in (COMPETITION_CASES, RELEASE_CASES, FRESH_CASES, *PROVAS_DIVERGENTES.values()):
        for item in grupo:
            for prompt in item[1]:
                proibidas.add(normalizar_texto(prompt))
    return proibidas


PREFIXOS_POR_VARIANTE = {
    1: (
        'Pode conferir: ',
        'Por favor, ',
        'Dúvida rápida: ',
        'Quero checar: ',
        'Me ajuda com isso: ',
        'Antes de decidir, ',
    ),
    2: (
        'Olha só: ',
        'Na prática, ',
        'Para minha lista, ',
        'Tô pesquisando e queria saber: ',
        'Só confirmando: ',
        'Preciso verificar: ',
    ),
}

SUFIXOS_POR_VARIANTE = {
    1: (' por favor', ' se possível', ' com detalhe'),
    2: (' para eu anotar', ' de forma objetiva', ' rapidinho'),
}


def variar_prompt(prompt, variante, idx):
    """Cria paráfrases naturais preservando termos técnicos, SKUs e medidas sem alterar a ação."""
    limpo = prompt.strip()
    if not limpo:
        return limpo
    # Evita adicionar prefixo em saudações curtas ou continuações muito curtas para preservar roteamento
    palavras = limpo.split()
    if len(palavras) <= 3:
        return limpo
    if idx % 2 == 0:
        pref = PREFIXOS_POR_VARIANTE[variante][idx % len(PREFIXOS_POR_VARIANTE[variante])]
        # Mantém maiúscula inicial se for sigla/SKU, senão minúscula
        corpo = limpo if (len(limpo) >= 2 and limpo[:2].isupper()) else limpo[0].lower() + limpo[1:]
        return pref + corpo
    suf = SUFIXOS_POR_VARIANTE[variante][idx % len(SUFIXOS_POR_VARIANTE[variante])]
    if limpo.endswith('?'):
        return limpo[:-1] + ',' + suf + '?'
    if limpo.endswith('.'):
        return limpo[:-1] + ',' + suf + '.'
    return limpo + ',' + suf


def expandir_grupos_3x(grupos_base):
    """Mantém os grupos originais e gera duas novas famílias de paráfrases por grupo (total ~3x)."""
    expandidos = []
    for idx, (gid, prompts) in enumerate(grupos_base):
        expandidos.append((gid, prompts))
        for var in (1, 2):
            novos = tuple(
                variar_prompt(p, var, idx + t_idx) if t_idx == 0 else p
                for t_idx, p in enumerate(prompts)
            )
            if novos != prompts:
                expandidos.append((f'{gid}_var{var}', novos))
    return expandidos


def gerar_conjunto_3x(nome_saida, rich_catalog=False):
    proibidas = coletar_todas_falas_reservadas()
    agent = Agente()
    agent.consultar_varejo = lambda *args: ([], [])

    grupos_base = []
    if rich_catalog:
        grupos_base.extend(cenarios_catalogo(agent))
    else:
        grupos_base.extend(cenarios_conversa())
        grupos_base.extend(cenarios_encaixe())
        grupos_base.extend(cenarios_diagnostico())
        grupos_base.extend(cenarios_compras())
        grupos_base.extend(cenarios_catalogo(agent))

    # Divide primeiro por grupo base para que paráfrases do mesmo diálogo NUNCA cruzem treino/val/teste!
    grupos_divididos = atribuir_split_por_grupo(grupos_base)
    registros = []
    for split, (gid, prompts) in grupos_divididos:
        variacoes = expandir_grupos_3x([(gid, prompts)])
        for v_gid, v_prompts in variacoes:
            registros.extend(processar_grupo(agent, v_gid, v_prompts, proibidas, split, rich_catalog=rich_catalog))

    if not rich_catalog:
        varejo_casos = cenarios_varejo_simulado()
        for idx, (perfil, gid, prompts) in enumerate(varejo_casos):
            split = 'validation' if idx % 11 == 0 else 'test' if idx % 13 == 0 else 'train'
            agent.consultar_varejo = perfil
            for v_gid, v_prompts in expandir_grupos_3x([(gid, prompts)]):
                registros.extend(processar_grupo(agent, v_gid, v_prompts, proibidas, split))
        agent.consultar_varejo = lambda *args: ([], [])

        # Incorpora fontes públicas de reparo (ORA, CompCat, FACTO, Backblaze, Dell)
        extras_reparo = carregar_fontes_reparo_existentes(proibidas)
        registros.extend(extras_reparo)

    # Deduplica por (histórico + prompt)
    assinaturas = {}
    for row in sorted(registros, key=lambda r: ('train', 'validation', 'test').index(r['split'])):
        hist = tuple(normalizar_texto(t['text']) for t in row.get('history', ()))
        chave = (*hist, normalizar_texto(row['prompt']))
        assinaturas.setdefault(chave, row)
    finais = list(assinaturas.values())

    # Consistência de split por group_id
    grupo_split = {}
    for row in finais:
        g = row['group_id']
        if g in grupo_split:
            row['split'] = grupo_split[g]
        else:
            grupo_split[g] = row['split']

    # Garante que nenhuma ação fique com zero exemplos no treino
    acoes_no_treino = {r['evidence'].split(';', 1)[0] for r in finais if r['split'] == 'train'}
    grupos_para_treino = set()
    for r in finais:
        acao = r['evidence'].split(';', 1)[0]
        if acao not in acoes_no_treino:
            grupos_para_treino.add(r['group_id'])
            acoes_no_treino.add(acao)
    for r in finais:
        if r['group_id'] in grupos_para_treino:
            r['split'] = 'train'

    # Auditoria estrita contra TODAS as 6 provas (124 casos)
    vazamentos = 0
    for row in finais:
        if normalizar_texto(row['prompt']) in proibidas:
            vazamentos += 1
        if any(normalizar_texto(t['text']) in proibidas for t in row.get('history', ())):
            vazamentos += 1
    assert vazamentos == 0, f'Detectados {vazamentos} vazamentos nas 6 provas!'

    random.Random(20261206).shuffle(finais)
    out_path = ROOT / 'dados' / nome_saida
    payload = ''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in finais).encode('utf-8')
    out_path.write_bytes(payload)
    sha = hashlib.sha256(payload).hexdigest()

    contagens = defaultdict(Counter)
    acoes = Counter()
    for r in finais:
        dom = dominio_do_contexto(r['evidence'])
        contagens[dom][r['split']] += 1
        acoes[r['evidence'].split(';', 1)[0]] += 1

    resumo = {
        'arquivo': str(out_path.relative_to(ROOT)),
        'sha256': sha,
        'total': len(finais),
        'vazamentos_6_provas': vazamentos,
        'falas_reservadas_bloqueadas': len(proibidas),
        'por_dominio': {d: dict(contagens[d]) for d in DOMINIOS_ESPECIALIZADOS},
        'acoes_distintas': len(acoes),
    }
    resumo_path = ROOT / 'artefatos' / f'preparo_{out_path.stem}.json'
    resumo_path.write_text(json.dumps(resumo, ensure_ascii=False, indent=2), encoding='utf-8')
    return resumo


if __name__ == '__main__':
    r1 = gerar_conjunto_3x('treino_especialistas_3x.jsonl', rich_catalog=False)
    r2 = gerar_conjunto_3x('treino_catalogo_rich_3x.jsonl', rich_catalog=True)
    print(json.dumps({'geral_3x': r1, 'catalogo_rich_3x': r2}, ensure_ascii=False, indent=2))
