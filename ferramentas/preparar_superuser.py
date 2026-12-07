"""Prepara uma amostra técnica histórica, preservando autoria e licença por post."""
import hashlib
import html
import json
import re
from html.parser import HTMLParser
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CUTOFF = 1667260800  # 1º de novembro de 2022, antes do lançamento do ChatGPT.


class TextOnly(HTMLParser):
    """Extrai texto e descarta blocos de código, imagens e links como destino."""

    def __init__(self):
        super().__init__()
        self.parts = []
        self.in_code = 0

    def handle_starttag(self, tag, attrs):
        if tag in ('pre', 'code'):
            self.in_code += 1
        elif tag in ('p', 'li', 'br'):
            self.parts.append(' ')

    def handle_endtag(self, tag):
        if tag in ('pre', 'code') and self.in_code:
            self.in_code -= 1
        elif tag in ('p', 'li'):
            self.parts.append(' ')

    def handle_data(self, data):
        if not self.in_code:
            self.parts.append(data)


def limpar_texto(value):
    """Normaliza texto e remove endereços; não garante a ausência de dados pessoais."""
    parser = TextOnly()
    parser.feed(html.unescape(value))
    text = re.sub(r'https?://\S+|\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b', '', ''.join(parser.parts))
    return re.sub(r'\s+', ' ', text).strip()


def principal():
    """Mantém somente perguntas e respostas aceitas, antigas e licenciadas em CC BY-SA 4.0."""
    artifacts = ROOT / 'artefatos'
    questions = json.loads((artifacts / 'superuser_cpu_questions.json').read_text(encoding='utf-8'))['items']
    answers = json.loads((artifacts / 'superuser_cpu_answers.json').read_text(encoding='utf-8'))['items']
    buscar_por_id = {answer['answer_id']: answer for answer in answers}
    result = []
    for question in questions:
        answer = buscar_por_id.get(question.get('accepted_answer_id'))
        if not answer:
            continue
        if any(post.get('content_license') != 'CC BY-SA 4.0' or post.get('creation_date', CUTOFF) >= CUTOFF
               or post.get('last_edit_date', 0) >= CUTOFF for post in (question, answer)):
            continue
        prompt = limpar_texto(question.get('title', '') + '. ' + question.get('body', ''))
        response = limpar_texto(answer.get('body', ''))
        if len(prompt) < 30 or len(response) < 30:
            continue
        group = str(question['question_id'])
        bucket = int(hashlib.sha256(group.encode()).hexdigest()[:8], 16) % 100
        split = 'train' if bucket < 80 else 'validation' if bucket < 90 else 'test'
        result.append({'group_id': group, 'split': split, 'prompt': prompt, 'response': response,
                       'origin': 'superuser_pre_november_2022', 'question_url': question['link'],
                       'answer_url': 'https://superuser.com/a/' + str(answer['answer_id']),
                       'question_author': question.get('owner', {}), 'answer_author': answer.get('owner', {}),
                       'license': 'CC BY-SA 4.0'})
    destination = ROOT / 'dados' / 'superuser_historical'
    destination.mkdir(parents=True, exist_ok=True)
    (destination / 'pairs.jsonl').write_text(''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in result), encoding='utf-8')
    report = {'source': 'https://superuser.com', 'license': 'CC BY-SA 4.0', 'language': 'en',
              'counts': {split: sum(row['split'] == split for row in result) for split in ('train', 'validation', 'test')},
              'limitations': 'Conteúdo da comunidade, não verificado por fabricante; texto em inglês e filtragem de dados pessoais limitada.'}
    (destination / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    principal()
