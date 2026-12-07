"""Coleta automática de falhas de auditoria e feedbacks negativos para melhoria contínua."""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILA_APRENDIZADO = ROOT / 'dados' / 'fila_aprendizado.jsonl'


def registrar_caso_aprendizado(
    *,
    prompt: str,
    acao: str,
    dominio: str | None,
    resposta_aprovada: str,
    resposta_rejeitada: str | None = None,
    evidencia: str = '',
    motivo: str = 'fallback_auditoria',
    destino: Path | None = None,
) -> bool:
    """Anexa um registro auditável à fila local de aprendizado contínuo e DPO."""
    em_pytest = bool(os.environ.get('PYTEST_CURRENT_TEST') or 'pytest' in sys.modules)
    if em_pytest and destino is None:
        return False
    caminho = destino or FILA_APRENDIZADO
    caminho.parent.mkdir(parents=True, exist_ok=True)
    registro = {
        'timestamp': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'motivo': motivo,
        'dominio': dominio or 'conversa',
        'acao': acao,
        'prompt': (prompt or '').strip(),
        'evidence': evidencia,
        'response': (resposta_aprovada or '').strip(),
        'rejected': (resposta_rejeitada or '').strip() if resposta_rejeitada else None,
        'origem_dado': 'coleta_real_uso',
    }
    if not registro['prompt'] or not registro['response']:
        return False
    with caminho.open('a', encoding='utf-8') as f:
        f.write(json.dumps(registro, ensure_ascii=False) + '\n')
    return True
