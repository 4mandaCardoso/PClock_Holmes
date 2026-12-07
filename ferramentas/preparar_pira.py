"""Prepara somente perguntas e respostas originais humanas do Pirá 1.0."""
import hashlib
import json
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / 'artefatos' / 'pira_source.zip'
OUTPUT = ROOT / 'dados' / 'pira_human'


def principal():
    """Separa documentos por fonte, evitando variantes do mesmo artigo entre partições."""
    with zipfile.ZipFile(ARCHIVE) as archive:
        name = next(n for n in archive.namelist() if '/Pira1.0/JSON/' in n and '-C-Total.json' in n)
        rows = json.loads(archive.read(name))

    pairs = []
    for row in rows:
        question = row.get('question_pt_origin')
        answer = row.get('answer_pt_origin')
        article = row.get('eid_article_scopus') or row.get('text_excerpts_un_reports')
        if not all(isinstance(value, str) and value.strip() for value in (question, answer, article)):
            continue
        if '�' in question or '�' in answer or row.get('question_meaningful', 0) not in (4, 5):
            continue
        # Particionar pela fonte reduz o vazamento entre perguntas sobre o mesmo documento.
        group = hashlib.sha256(article.encode('utf-8')).hexdigest()
        bucket = int(group[:8], 16) % 100
        split = 'train' if bucket < 80 else 'validation' if bucket < 90 else 'test'
        pairs.append({'group_id': group, 'split': split, 'prompt': question.strip(),
                      'response': answer.strip(), 'origin': 'human_pira_1_original',
                      'source_id': row.get('id_qa')})

    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / 'pairs.jsonl').write_text(''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in pairs), encoding='utf-8')
    report = {'source': 'https://github.com/C4AI/Pira', 'version': '1.0', 'license': 'CC-BY-4.0',
              'archive_sha256': hashlib.sha256(ARCHIVE.read_bytes()).hexdigest(),
              'counts': {split: sum(row['split'] == split for row in pairs) for split in ('train', 'validation', 'test')},
              'limitation': 'Perguntas originais humanas sobre oceanos; não são dados de hardware.'}
    (OUTPUT / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    principal()
