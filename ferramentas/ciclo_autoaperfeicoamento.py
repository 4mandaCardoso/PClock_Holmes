"""Ciclo completo de autoaperfeiçoamento com portão de qualidade e zero regressão.

Fluxo:
1. Lê dados/fila_aprendizado.jsonl e filtra vazamentos nas 6 provas (147 falas reservadas).
2. Executa treino candidato (DPO ou SFT) na GPU.
3. Roda o portão completo: 74/74 + 8/8 + 6/6 + 3 provas divergentes (36 casos).
4. Só promove o novo peso para artefatos/pesos_publicados/<dominio>.pt se mantiver
   100% nas provas oficiais (74/74, 8/8, 6/6), 0 erros de citação e não regredir nas divergentes.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'ferramentas'))

from nucleo.agente import normalizar_texto
from nucleo.coleta_aprendizado import FILA_APRENDIZADO
from preparar_treino_triplicado import coletar_todas_falas_reservadas
from avaliar_chat_hardware import falas_reservadas
from treinar_dpo import treinar_dpo


def filtrar_fila_segura(caminho_fila: Path = FILA_APRENDIZADO, dominio=None) -> tuple[list[dict], int]:
    """Descarta qualquer registro que coincida com as 147 falas reservadas das 6 provas."""
    proibidas = coletar_todas_falas_reservadas() | falas_reservadas()
    validos, bloqueados, vistos = [], 0, set()
    if not caminho_fila.exists():
        return validos, bloqueados
    for linha in caminho_fila.read_text(encoding='utf-8').splitlines():
        if not linha.strip():
            continue
        try:
            reg = json.loads(linha)
        except ValueError:
            continue
        if not isinstance(reg, dict) or (dominio and reg.get('dominio') != dominio):
            continue
        prompt = normalizar_texto(reg.get('prompt') or '')
        if prompt in proibidas:
            bloqueados += 1
            continue
        if '(aguardando revisão humana)' in str(reg.get('response', '')):
            continue
        grupo = (reg.get("dominio"), prompt)
        if prompt and grupo not in vistos and reg.get('response') and reg.get('rejected') and reg.get('evidence'):
            validos.append(reg)
            vistos.add(grupo)
    return validos, bloqueados


def avaliar_manifesto(manifesto: Path) -> dict:
    py = sys.executable
    r74 = subprocess.run(
        [py, '-X', 'utf8', str(ROOT / 'ferramentas' / 'competir_agentes.py'),
         '--expert-manifest', str(manifesto), '--max-new-tokens', '256'],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )
    dados74 = json.loads(r74.stdout.strip().splitlines()[-1])
    ch = next(iter(dados74['challengers'].values()))
    rel74 = json.loads(Path(dados74['report']).read_text(encoding='utf-8'))
    cand_rel = next(iter(rel74['challengers'].values()))
    citacoes = sum(len(c.get('citation_issues', [])) for c in cand_rel.get('cases', []))

    r8 = subprocess.run(
        [py, '-X', 'utf8', str(ROOT / 'ferramentas' / 'verificar_ativacao.py'),
         str(manifesto), '--expert-manifest'],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )
    r6 = subprocess.run(
        [py, '-X', 'utf8', str(ROOT / 'ferramentas' / 'verificar_ativacao.py'),
         str(manifesto), '--expert-manifest', '--fresh'],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )
    divergentes = subprocess.run(
        [py, '-X', 'utf8', str(ROOT / 'ferramentas' / 'avaliar_provas_divergentes.py'),
         '--expert-manifest', str(manifesto)],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )
    resumo_div = json.loads(divergentes.stdout.strip())
    rel_div = json.loads(Path(resumo_div['report']).read_text(encoding='utf-8'))
    with tempfile.TemporaryDirectory() as tmp:
        chat_saida = Path(tmp) / 'chat.json'
        subprocess.run(
            [py, '-X', 'utf8', str(ROOT / 'ferramentas' / 'avaliar_chat_hardware.py'), '--manifesto', str(manifesto),
             '--saida', str(chat_saida)],
            cwd=ROOT, capture_output=True, text=True, check=True,
        )
        rel_chat = json.loads(chat_saida.read_text(encoding='utf-8'))
    return {
        'passed_74': ch['passed'],
        'reward_74': ch['reward'],
        'citation_issues': citacoes,
        'ok_8': '8 / 8' in r8.stdout,
        'ok_6': '6 / 6' in r6.stdout,
        'divergentes': resumo_div['resumo'],
        'divergentes_falhas': {nome: [caso['case'] for caso in prova['cases'] if not caso['passed']]
                               for nome, prova in rel_div['provas'].items()},
        'chat': rel_chat['categorias'],
        'chat_falhas': [json.dumps(f["perguntas"], ensure_ascii=False) for f in rel_chat['falhas']],
    }


def executar_ciclo(dominio: str = 'conversa', minimo_exemplos: int = 30,
                   forcar: bool = False, passos_dpo: int = 40) -> dict:
    validos, bloqueados = filtrar_fila_segura(dominio=dominio)
    if not validos or (len(validos) < minimo_exemplos and not forcar):
        rel = {
            'timestamp': datetime.now(timezone.utc).isoformat(timespec='seconds'),
            'status': 'aguardando_mais_exemplos',
            'exemplos_validos': len(validos),
            'minimo_exigido': minimo_exemplos,
            'vazamentos_bloqueados': bloqueados,
            'promovido': False,
        }
        (ROOT / 'artefatos' / 'relatorio_autoaperfeicoamento.json').write_text(
            json.dumps(rel, ensure_ascii=False, indent=2), encoding='utf-8'
        )
        return rel

    origem = ROOT / 'artefatos' / 'pesos_publicados' / f'{dominio}.pt'
    manifesto_atual = ROOT / 'artefatos' / 'conjunto_especialistas_fp16.json'
    base_man = json.loads(manifesto_atual.read_text(encoding='utf-8-sig'))
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        fila = tmp_dir / 'fila_validada.jsonl'
        fila.write_text(''.join(json.dumps(reg, ensure_ascii=False) + '\n' for reg in validos), encoding='utf-8')
        res_dpo = treinar_dpo(origem, dominio=dominio, passos=passos_dpo, caminho_fila=fila,
                             reservadas=coletar_todas_falas_reservadas() | falas_reservadas(), usar_base=False)
        novo_ckpt = ROOT / res_dpo['checkpoint_dpo']
        man_cand = {}
        for dom, rel_path in base_man.items():
            man_cand[dom] = str(novo_ckpt) if dom == dominio else str((manifesto_atual.parent / rel_path).resolve())
        cand_path = tmp_dir / 'candidato.json'
        cand_path.write_text(json.dumps(man_cand, ensure_ascii=False, indent=2), encoding='utf-8')
        metricas = avaliar_manifesto(cand_path)
        baseline = avaliar_manifesto(manifesto_atual)

    aprovado = (
        metricas['passed_74'] == 74
        and metricas['citation_issues'] == 0
        and metricas['ok_8']
        and metricas['ok_6']
        and all(m['passed'] >= baseline['divergentes'][nome]['passed'] and
                m['citation_issues'] <= baseline['divergentes'][nome]['citation_issues']
                for nome, m in metricas['divergentes'].items())
        and all(m['passou'] >= baseline['chat'][nome]['passou'] for nome, m in metricas['chat'].items())
        and all(set(falhas) <= set(baseline['divergentes_falhas'][nome])
                for nome, falhas in metricas['divergentes_falhas'].items())
        and set(metricas['chat_falhas']) <= set(baseline['chat_falhas'])
    )
    melhorou = (
        any(m['passed'] > baseline['divergentes'][nome]['passed'] or
            m['citation_issues'] < baseline['divergentes'][nome]['citation_issues']
            for nome, m in metricas['divergentes'].items())
        or any(m['passou'] > baseline['chat'][nome]['passou'] for nome, m in metricas['chat'].items())
    )
    aprovado = aprovado and melhorou
    if aprovado:
        arquivo_temporario = origem.with_suffix('.candidato')
        shutil.copy2(novo_ckpt, arquivo_temporario)
        arquivo_temporario.replace(origem)

    rel = {
        'timestamp': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'status': 'promovido' if aprovado else 'rejeitado_pelo_portao',
        'dominio': dominio,
        'exemplos_validos_fila': len(validos),
        'vazamentos_bloqueados': bloqueados,
        'dpo': res_dpo,
        'metricas_portao': metricas,
        'metricas_baseline': baseline,
        'promovido': aprovado,
    }
    (ROOT / 'artefatos' / 'relatorio_autoaperfeicoamento.json').write_text(
        json.dumps(rel, ensure_ascii=False, indent=2), encoding='utf-8'
    )
    return rel


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--dominio', choices=('conversa', 'compras', 'catalogo', 'encaixe', 'diagnostico'), default='conversa')
    parser.add_argument('--minimo', type=int, default=30)
    parser.add_argument('--forcar', action='store_true')
    parser.add_argument('--passos-dpo', type=int, default=40)
    args = parser.parse_args()
    print(json.dumps(executar_ciclo(args.dominio, args.minimo, args.forcar, args.passos_dpo), ensure_ascii=False, indent=2))
