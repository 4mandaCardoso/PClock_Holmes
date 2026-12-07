"""Expande abreviações e gírias comuns da escrita informal em português."""

import re

# Somente formas inequívocas; "pra", "ta" e "to" ficam como estão porque as regras já as aceitam.
GIRIAS = {
    'oq': 'o que',
    'oque': 'o que',
    'oqe': 'o que',
    'q': 'que',
    'vc': 'você',
    'vcs': 'vocês',
    'voce': 'você',
    'pq': 'por que',
    'pk': 'por que',
    'tb': 'também',
    'tbm': 'também',
    'tmb': 'também',
    'mt': 'muito',
    'mto': 'muito',
    'mta': 'muita',
    'mts': 'muitos',
    'blz': 'beleza',
    'vlw': 'valeu',
    'hj': 'hoje',
    'dps': 'depois',
    'msm': 'mesmo',
    'cmg': 'comigo',
    'qnt': 'quanto',
    'qnto': 'quanto',
    'qto': 'quanto',
    'qndo': 'quando',
    'qd': 'quando',
    'qdo': 'quando',
    'pfv': 'por favor',
    'pf': 'por favor',
    'pls': 'por favor',
    'ñ': 'não',
    'naum': 'não',
    'eh': 'é',
    'neh': 'né',
    'td': 'tudo',
    'tds': 'todos',
    'cpd': 'computador',
    'kd': 'cadê',
    'mds': 'meu Deus',
    'sla': 'sei lá',
    'tlg': 'tá ligado',
    'monitoe': 'monitor',
    'monitro': 'monitor',
    'monito': 'monitor',
    'tecldo': 'teclado',
    'notbook': 'notebook',
    'notebbok': 'notebook',
    'placadevideo': 'placa de vídeo',
}

_PADRAO = re.compile(
    r'(?<![\w$])(' + '|'.join(sorted(map(re.escape, GIRIAS), key=len, reverse=True)) + r')(?![\w])',
    re.IGNORECASE,
)


def expandir_girias(texto: str) -> str:
    """Troca abreviações isoladas pela forma completa sem mexer em medidas, SKUs ou URLs."""
    if not texto:
        return texto
    partes = re.split(r'(https?://\S+)', texto)
    for i in range(0, len(partes), 2):
        partes[i] = _PADRAO.sub(lambda m: GIRIAS[m.group(1).casefold()], partes[i])
    return ''.join(partes)
