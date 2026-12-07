"""Gera contextos estruturados a partir de fichas oficiais e condições simuladas."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nucleo.catalogo import carregar_catalogo


def principal():
    """Exporta fatos e alvos verificáveis sem gerar respostas em linguagem natural."""
    rows = []
    for item in carregar_catalogo():
        if item.get('verification') != 'verified' or not item.get('source_url'):
            continue
        for field in (
            'length_mm', 'gpu_max_length_mm', 'vram_gb', 'socket', 'capacity_gb', 'ram_gb',
            'storage_gb', 'chip', 'clock_mhz', 'sram_kb', 'flash_kb', 'flash_mb',
            'wireless', 'screen_inches', 'storage_options',
        ):
            if item.get(field) is None:
                continue
            rows.append({
                'group_id': item['id'], 'task': 'read_catalog_field', 'origin': 'official_catalog_field',
                'context': {'model': item['model'], 'variant': item['variant'], 'kind': item['kind'],
                            'attributes': {field: item[field]}, 'source_url': item['source_url']},
                'request': {'field': field}, 'expected': {'field': field, 'value': item[field]},
            })
    # Preços de cenário são dados de teste. Eles nunca entram no catálogo e não representam lojas.
    for kind in ('computador', 'notebook', 'celular', 'console'):
        for budget in (1500, 3500, 6000):
            for price_offset in (-250, 0, 300):
                price = budget + price_offset
                rows.append({
                    'group_id': f'budget-{kind}-{budget}', 'task': 'compare_budget',
                    'origin': 'deterministic_simulation', 'context': {'kind': kind, 'budget_brl': budget},
                    'request': {'price_brl': price}, 'expected': {
                        'within_budget': price <= budget, 'difference_brl': budget - price,
                    },
                })
    path = ROOT / 'dados' / 'contextos_hardware.jsonl'
    path.write_text(''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in rows), encoding='utf8')
    print(f'{len(rows)} contextos em {path}')


if __name__ == '__main__':
    principal()
