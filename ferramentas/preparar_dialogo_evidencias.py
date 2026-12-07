"""Prepara supervisão de leitura a partir de fatos oficiais, separada por produto."""

import hashlib
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nucleo.agente import Agente, CAMPOS_DO_CATALOGO
from nucleo.catalogo import carregar_catalogo
from nucleo.evidencias import formatar_valor
from competir_agentes import CASES


def registros_simulados():
    """Ensina a ler números variáveis em fichas fictícias, sem memorizá-los como fatos."""
    rng = random.Random(101)
    groups = (
        (('memória de vídeo', (4, 6, 8, 12, 16, 24), 'GB'),
         ('comprimento', tuple(range(160, 351)), 'mm')),
        (('SRAM', (2, 8, 32, 64, 128, 256, 512), 'KB'),
         ('frequência máxima', (16, 48, 80, 120, 150, 240), 'MHz')),
        (('memória RAM', (4, 8, 12, 16, 24, 32), 'GB'),
         ('armazenamento', (128, 256, 512, 1024), 'GB')),
    )
    for index in range(1200):
        facts = [(label, f'{rng.choice(values)} {unit}') for label, values, unit in rng.choice(groups)]
        rng.shuffle(facts)
        label, value = rng.choice(facts)
        title = f'Unidade fictícia {index:04d}'
        yield {
            'group_id': f'simulation-{index}', 'split': 'train',
            'prompt': rng.choice((f'Que valor consta para {label}?', f'Quanto tem de {label}?',
                                  f'Pode olhar {label} de {title} para mim?')),
            'response': f'A ficha informa {value} para {label}.',
            'evidence': f'Ficha fictícia de {title}. ' + '; '.join(f'{k}: {v}' for k, v in facts),
            'origin': 'deterministic_hardware_simulation',
        }


def montar_registros():
    """Mantém a ficha completa no contexto e supervisiona apenas o atributo pedido."""
    products = [
        item for item in carregar_catalogo()
        if item.get('verification') == 'verified' and item.get('source_url')
        and any(item.get(field) is not None for field in CAMPOS_DO_CATALOGO)
    ]
    # Produtos citados na competição ficam fora do treino e da seleção do checkpoint.
    agent = Agente()
    competition_ids = {item['id'] for _, prompts, _ in CASES
                       for prompt in prompts for item in agent.encontrar_modelos_no_catalogo(prompt)}
    products.sort(key=lambda item: hashlib.sha256(item['id'].encode()).digest())
    validation_ids = {item['id'] for item in
                      [p for p in products if p['id'] not in competition_ids][:max(1, len(products) // 5)]}
    for item in products:
        split = ('test' if item['id'] in competition_ids
                 else 'validation' if item['id'] in validation_ids else 'train')
        title = item['model']
        facts = {
            label: formatar_valor(item[field], unit) for field, (_, label, unit) in CAMPOS_DO_CATALOGO.items()
            if item.get(field) is not None
        }
        passage = f'{title} ({item["variant"]}). ' + '; '.join(
            f'{label}: {value}' for label, value in facts.items()
        )
        for label, value in facts.items():
            for prompt in (
                f'Na ficha de {title}, que valor aparece para {label}?',
                f'Me ajuda a achar {label} na ficha desse produto?',
                f'Preciso anotar {label} de {title}. O que a ficha diz?',
            ):
                yield {
                    'group_id': item['id'], 'split': split, 'prompt': prompt,
                    'response': f'A ficha informa {value} para {label}.',
                    'evidence': passage, 'origin': 'deterministic_official_catalog',
                    'source_url': item['source_url'],
                }


if __name__ == '__main__':
    directory = ROOT / 'dados' / 'grounded_dialogue'
    directory.mkdir(exist_ok=True)
    rows = [*montar_registros(), *registros_simulados()]
    (directory / 'pairs.jsonl').write_text(
        ''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in rows), encoding='utf-8'
    )
    print({split: sum(row['split'] == split for row in rows) for split in ('train', 'validation', 'test')})
