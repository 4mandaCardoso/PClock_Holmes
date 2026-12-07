"""Exporta avaliações humanas (👍/👎) do SQLite e falhas da fila para revisão e novo treino."""

import json
import sqlite3
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nucleo.banco import DB
from nucleo.coleta_aprendizado import FILA_APRENDIZADO


def exportar_painel(caminho_db: Path = DB, caminho_fila: Path = FILA_APRENDIZADO):
    positivos = []
    negativos = []
    if caminho_db.exists():
        with sqlite3.connect(caminho_db) as con:
            try:
                rows = con.execute(
                    'SELECT conversation_id, message, rating FROM feedback ORDER BY rowid DESC'
                ).fetchall()
            except sqlite3.OperationalError:
                rows = []
            for cid, msg, rating in rows:
                item = {'conversation_id': cid, 'message': msg, 'rating': int(rating)}
                if int(rating) > 0:
                    positivos.append(item)
                else:
                    negativos.append(item)

    fila = []
    if caminho_fila.exists():
        for linha in caminho_fila.read_text(encoding='utf-8').splitlines():
            if linha.strip():
                try:
                    fila.append(json.loads(linha))
                except ValueError:
                    continue

    motivos = Counter(r.get('motivo', 'desconhecido') for r in fila)
    dominios = Counter(r.get('dominio', 'conversa') for r in fila)
    total_fb = len(positivos) + len(negativos)
    taxa_aprov = (len(positivos) / total_fb * 100.0) if total_fb else 0.0

    saida_jsonl = ROOT / 'dados' / 'revisao_humana_exportada.jsonl'
    with saida_jsonl.open('w', encoding='utf-8') as f:
        for r in fila:
            f.write(json.dumps(r, ensure_ascii=False) + '\n')
        for n in negativos:
            f.write(json.dumps({
                'motivo': 'feedback_negativo_sqlite',
                'conversation_id': n['conversation_id'],
                'rejected': n['message'],
            }, ensure_ascii=False) + '\n')

    md = [
        '# Painel de Avaliação Humana — PClock Holmes',
        '',
        f'- Gerado em: `{datetime.now(timezone.utc).isoformat(timespec="seconds")}`',
        f'- Avaliações positivas (👍): **{len(positivos)}**',
        f'- Avaliações negativas (👎): **{len(negativos)}**',
        f'- Taxa de aprovação humana: **{taxa_aprov:.1f}%**',
        f'- Turnos na fila automática de aprendizado (`dados/fila_aprendizado.jsonl`): **{len(fila)}**',
        '',
        '## Distribuição por motivo',
        *(f'- `{k}`: {v}' for k, v in motivos.most_common()),
        '',
        '## Distribuição por domínio',
        *(f'- `{k}`: {v}' for k, v in dominios.most_common()),
        '',
        '## Últimos feedbacks negativos para revisão',
        *(f'- Caso `{n["conversation_id"][:8]}`: {n["message"][:160]}' for n in negativos[:15]),
    ]
    saida_md = ROOT / 'artefatos' / 'painel_avaliacao_humana.md'
    saida_md.parent.mkdir(parents=True, exist_ok=True)
    saida_md.write_text('\n'.join(md) + '\n', encoding='utf-8')
    return {
        'positivos': len(positivos),
        'negativos': len(negativos),
        'fila_aprendizado': len(fila),
        'taxa_aprovacao_pct': round(taxa_aprov, 1),
        'painel_md': str(saida_md.relative_to(ROOT)),
        'export_jsonl': str(saida_jsonl.relative_to(ROOT)),
    }


if __name__ == '__main__':
    print(json.dumps(exportar_painel(), ensure_ascii=False, indent=2))
