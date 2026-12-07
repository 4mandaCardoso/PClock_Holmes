"""Monta um corpus supervisionado humano sem cruzar partições de origem."""
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from preparar_superuser import clean, CUTOFF

ROOT = Path(__file__).resolve().parents[1]


def ler_pares(folder):
    path = ROOT / 'dados' / folder / 'pairs.jsonl'
    with path.open(encoding='utf-8') as source:
        return [json.loads(line) for line in source if line.strip()]


def historico_de_arduino():
    """Mantém discussões históricas com resposta aceita e atribuição por publicação."""
    artifacts = ROOT / 'artefatos'
    questions = artifacts / 'ptso_arduino_questions.json'
    answers = artifacts / 'ptso_arduino_answers.json'
    if not questions.exists() or not answers.exists():
        return []
    buscar_por_id = {
        item['answer_id']: item
        for item in json.loads(answers.read_text(encoding='utf-8'))['items']
    }
    rows = []
    for question in json.loads(questions.read_text(encoding='utf-8'))['items']:
        answer = buscar_por_id.get(question.get('accepted_answer_id'))
        if not answer or answer.get('question_id') != question['question_id']:
            continue
        if any(item.get('content_license') != 'CC BY-SA 4.0' or
               item.get('creation_date', CUTOFF) >= CUTOFF or item.get('last_edit_date', 0) >= CUTOFF
               for item in (question, answer)):
            continue
        prompt = clean(question['title'] + '. ' + question.get('body', ''))
        response = clean(answer.get('body', ''))
        if not (25 <= len(prompt) <= 2000 and 25 <= len(response) <= 2000):
            continue
        if re.search(r'\b\d{3}[. -]\d{3}[. -]\d{3}[- ]\d{2}\b', prompt + response):
            continue
        group = 'ptso-' + str(question['question_id'])
        bucket = int(hashlib.sha256(group.encode()).hexdigest()[:8], 16) % 100
        rows.append({
            'group_id': group, 'split': 'train' if bucket < 80 else 'validation' if bucket < 90 else 'test',
            'origin': 'historical_ptso_arduino', 'prompt': prompt, 'response': response,
            'question_url': question['link'], 'answer_url': 'https://pt.stackoverflow.com/a/' + str(answer['answer_id']),
            'question_author': question.get('owner', {}).get('display_name'),
            'answer_author': answer.get('owner', {}).get('display_name'),
            'license': 'CC BY-SA 4.0',
        })
    return rows


def principal():
    rows = ler_pares('aya_pt_human') + ler_pares('oasst2_history') + historico_de_arduino()
    # Se uma pergunta idêntica aparece em partições diferentes, descarte-a em todas.
    groups = {}
    for row in rows:
        normalized = ' '.join(row['prompt'].casefold().split())
        groups.setdefault(normalized, set()).add(row['split'])
    kept = [row for row in rows if len(groups[' '.join(row['prompt'].casefold().split())]) == 1]
    folder = ROOT / 'dados' / 'dialogue_mix'
    folder.mkdir(exist_ok=True)
    path = folder / 'pairs.jsonl'
    path.write_text(''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in kept), encoding='utf-8')
    provenance = {}
    for origin in sorted({row['origin'] for row in kept}):
        provenance[origin] = dict(Counter(row['split'] for row in kept if row['origin'] == origin))
    report = {'counts': provenance, 'cross_split_questions_removed': len(rows) - len(kept),
              'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
              'limitations': 'Suporte comunitário de Arduino em escala pequena. Respostas antigas podem estar desatualizadas.'}
    (folder / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False))


if __name__ == '__main__':
    principal()
