"""Prepara somente anotações originais em português do conjunto Aya."""
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
SOURCE = 'https://huggingface.co/datasets/botbotrobotics/aya_dataset_pt'


def principal():
    """Agrupa por autor e elimina prompts duplicados antes de exportar as partições."""
    archive = ROOT / 'artefatos/aya_pt_train.parquet'
    table = pq.read_table(archive, columns=['inputs', 'targets', 'language_code', 'annotation_type', 'user_id'])
    destination = ROOT / 'dados/aya_pt_human'
    destination.mkdir(exist_ok=True)
    duplicates = set()
    rows = []
    contact = re.compile(r'https?://|[\w.+-]+@[\w.-]+\.[a-z]{2,}|\b\d{3}[. -]\d{3}[. -]\d{3}[- ]\d{2}\b', re.I)
    for record in table.to_pylist():
        if record['annotation_type'] != 'original-annotations' or record['language_code'] != 'por':
            continue
        prompt, response = record['inputs'].strip(), record['targets'].strip()
        if not (8 <= len(prompt) <= 900 and 8 <= len(response) <= 1400):
            continue
        if contact.search(prompt + '\n' + response) or not record['user_id']:
            continue
        key = re.sub(r'[^\w]+', ' ', prompt.casefold()).strip()
        if not key or key in duplicates:
            continue
        duplicates.add(key)
        group = hashlib.sha256(record['user_id'].encode()).hexdigest()
        bucket = int(group[:8], 16) % 100
        split = 'train' if bucket < 80 else 'validation' if bucket < 90 else 'test'
        rows.append({'group_id': group, 'split': split, 'prompt': prompt, 'response': response,
                     'origin': 'human_aya_pt_original', 'source_url': SOURCE})
    (destination / 'pairs.jsonl').write_text(
        ''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in rows), encoding='utf8'
    )
    report = {'source': SOURCE, 'upstream': 'https://huggingface.co/datasets/CohereLabs/aya_dataset',
              'revision': '40343d896a9fc8e99b4890de40d5e097f8659774', 'license': 'Apache-2.0',
              'archive_sha256': hashlib.sha256(archive.read_bytes()).hexdigest(),
              'counts': dict(Counter(row['split'] for row in rows)),
              'limits': 'Originais declarados pela fonte. Filtros de dados pessoais são heurísticos. Português geral.'}
    (destination / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    principal()
