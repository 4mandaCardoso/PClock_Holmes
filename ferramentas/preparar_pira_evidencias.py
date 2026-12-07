"""Prepara perguntas humanas acompanhadas dos trechos publicados com o Pirá 1.0."""
import hashlib
import json
import re
import zipfile
from collections import Counter
from html import unescape
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def principal():
    """Preserva a separação por documento e registra a procedência de cada amostra."""
    archive = ROOT / 'artefatos' / 'pira_source.zip'
    with zipfile.ZipFile(archive) as source:
        member = next(path for path in source.namelist()
                      if '/Pira1.0/JSON/' in path and '-C-Total.json' in path)
        records = json.loads(source.read(member))

    pairs = []
    for record in records:
        evidence = record.get('text_excerpts_un_reports')
        question = record.get('question_en_origin')
        answer = record.get('answer_en_origin')
        if not all(isinstance(value, str) and value.strip() for value in (evidence, question, answer)):
            continue
        if record.get('question_meaningful') not in (4, 5) or record.get('answer_in_text') is not True:
            continue
        # O mesmo trecho permanece na mesma partição, inclusive se a marcação HTML variar.
        cleaned = ' '.join(unescape(re.sub(r'<[^>]+>', ' ', evidence)).split())
        if not 80 <= len(cleaned) <= 2800:
            continue
        group = hashlib.sha256(cleaned.casefold().encode()).hexdigest()
        bucket = int(group[:8], 16) % 100
        split = 'train' if bucket < 80 else 'validation' if bucket < 90 else 'test'
        pairs.append({'group_id': group, 'split': split, 'prompt': question.strip(),
                      'response': answer.strip(), 'evidence': cleaned,
                      'source_id': record['id_qa'], 'origin': 'human_pira_1_evidence'})

    destination = ROOT / 'dados' / 'pira_evidence'
    destination.mkdir(parents=True, exist_ok=True)
    (destination / 'pairs.jsonl').write_text(
        ''.join(json.dumps(pair, ensure_ascii=False) + '\n' for pair in pairs), encoding='utf-8'
    )
    report = {'source': 'https://github.com/C4AI/Pira', 'dataset_license': 'CC-BY-4.0',
              'archive_sha256': hashlib.sha256(archive.read_bytes()).hexdigest(),
              'counts': dict(Counter(pair['split'] for pair in pairs)), 'language': 'en',
              'scope': 'Recorte experimental sobre oceanos. Não é validação de hardware nem de conversação.'}
    (destination / 'report.json').write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    principal()
