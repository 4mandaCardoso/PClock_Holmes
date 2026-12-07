"""Seleciona pares declarados humanos em português e separa árvores de conversa."""
import hashlib
import argparse
import json
import re
from collections import Counter
from pathlib import Path

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
SOURCE = 'https://huggingface.co/datasets/OpenAssistant/oasst1'


def mensagem_aceitavel(message):
    """Rejeita origem sintética, conteúdo excluído, revisão ausente e riscos evidentes."""
    if message.get('lang') != 'pt-BR' or message.get('synthetic') is not False:
        return False
    if message.get('model_name') or message.get('deleted') is not False or message.get('review_result') is not True:
        return False
    text = message.get('text') or ''
    if not 10 <= len(text) <= 2000 or re.search(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|https?://|\b\d{3}[.\s-]\d{3}[.\s-]\d{3}[-\s]\d{2}\b', text):
        return False
    labels = message.get('labels') or {}
    values = dict(zip(labels.get('name') or [], labels.get('value') or []))
    if any(values.get(key, 0) > 0.1 for key in ('pii', 'spam', 'hate_speech', 'sexual_content', 'violence', 'not_appropriate')):
        return False
    toxicity = message.get('detoxify') or {}
    if any((toxicity.get(key) or 0) > 0.2 for key in ('toxicity','severe_toxicity','identity_attack','threat','sexual_explicit')):
        return False
    return True


def principal():
    parser = argparse.ArgumentParser()
    parser.add_argument('--history', action='store_true', help='Inclui os turnos anteriores da mesma árvore.')
    parser.add_argument('--oasst2', action='store_true', help='Usa o snapshot público do OpenAssistant 2.')
    args = parser.parse_args()
    if args.oasst2 and not args.history:
        parser.error('--oasst2 requer --history.')
    input_path = ROOT / ('artefatos/oasst2_train.parquet' if args.oasst2 else 'artefatos/oasst1_train.parquet')
    folder = 'oasst2_history' if args.oasst2 else 'oasst1_history' if args.history else 'oasst1_human'
    output_dir = ROOT / 'dados' / folder
    source_url = 'https://huggingface.co/datasets/OpenAssistant/oasst2' if args.oasst2 else SOURCE
    revision = '179dd21fc55192153d94adb0e0ce8f69e222bf75' if args.oasst2 else '694bedf'
    output_dir.mkdir(exist_ok=True)
    output = output_dir / 'pairs.jsonl'
    report_path = output_dir / 'report.json'
    if output.exists() or report_path.exists():
        raise SystemExit('Arquivo já existe; não será sobrescrito.')
    messages = pq.read_table(input_path).to_pylist()
    buscar_por_id = {row['message_id']: row for row in messages}
    pairs = []
    for response in messages:
        if response.get('role') != 'assistant' or response.get('rank') not in (0, None) or not mensagem_aceitavel(response):
            continue
        prompt = buscar_por_id.get(response.get('parent_id'))
        if not prompt or prompt.get('role') != 'prompter' or not mensagem_aceitavel(prompt):
            continue
        tree = response['message_tree_id']
        if tree != prompt.get('message_tree_id'):
            continue
        history = []
        if args.history:
            # Segue somente a ramificação real da resposta, preservando papéis e ordem.
            cursor = prompt
            valid = True
            while cursor.get('parent_id'):
                parent = buscar_por_id.get(cursor['parent_id'])
                if not parent or parent.get('message_tree_id') != tree or not mensagem_aceitavel(parent) or parent['role'] == cursor['role']:
                    valid = False
                    break
                history.append({'role': parent['role'], 'text': parent['text']})
                cursor = parent
            if not valid:
                continue
            history.reverse()
        bucket = int(hashlib.sha256(tree.encode()).hexdigest()[:8],16) % 100
        split = 'train' if bucket < 80 else 'validation' if bucket < 90 else 'test'
        origin = 'human_declared_oasst2_synthetic_false' if args.oasst2 else 'human_declared_oasst1_synthetic_false'
        pairs.append({'group_id':tree,'prompt_id':prompt['message_id'],'response_id':response['message_id'],'prompt':prompt['text'],'response':response['text'],'split':split,'origin':origin,'license':'Apache-2.0','source_url':source_url})
        if args.history:
            pairs[-1]['history'] = history
    if not pairs:
        raise SystemExit('Nenhum par passou nos filtros.')
    output.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in pairs),encoding='utf-8')
    report = {'source':source_url,'revision':revision,'license':'Apache-2.0','archive_sha256':hashlib.sha256(input_path.read_bytes()).hexdigest(),'pairs':len(pairs),'splits':dict(Counter(x['split'] for x in pairs)),'method':'Pares pai-filho pt-BR, synthetic=false, model_name ausente, não excluídos, revisão aprovada, filtros heurísticos para PII/toxicidade; divisão por árvore.','limitations':'Origem humana conforme metadados fornecidos; filtros são imperfeitos e não garantem ausência de texto produzido por IA, dados pessoais ou erros. Assuntos gerais, não necessariamente hardware.'}
    report_path.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__ == '__main__':
    principal()
