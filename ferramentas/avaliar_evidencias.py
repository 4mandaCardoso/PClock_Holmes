"""Mede quanto o Transformer condicionado usa o trecho reservado para responder."""
import argparse
import hashlib
import json
import re
import statistics
import sys
from pathlib import Path

import torch
from torch.nn import functional as F

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nucleo.modelo import TransformerCausal
from nucleo.tokenizador import TokenizadorBPE
from treinar_dialogo import codificar_par, formatar_entrada


def normalizar_trecho(text):
    """Permite comparar respostas curtas ignorando capitalização e pontuação."""
    return ' '.join(re.findall(r'\w+', text.casefold()))


@torch.inference_mode()
def principal():
    """Compara a referência correta, a ausência de trecho e um trecho alheio."""
    parser = argparse.ArgumentParser()
    parser.add_argument('checkpoint', type=Path)
    args = parser.parse_args()
    output = args.checkpoint.with_name('grounding_evaluation.json')
    if output.exists():
        raise SystemExit('Já existe um relatório para este checkpoint.')
    source = (ROOT / 'dados' / 'pira_evidence' / 'pairs.jsonl').read_bytes()
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    saved = torch.load(args.checkpoint, map_location=device, weights_only=True)
    if saved['source_dataset_sha256'] != hashlib.sha256(source).hexdigest():
        raise SystemExit('Checkpoint e conjunto de dados não correspondem.')
    tokenizer = TokenizadorBPE(saved['tokenizer']['vocab'], saved['tokenizer']['merges'])
    config = saved['config']
    model = TransformerCausal(len(tokenizer.vocab), **config).to(device)
    model.load_state_dict(saved['model'])
    model.eval()
    test = [row for row in map(json.loads, source.splitlines()) if row['split'] == 'test']
    results = []

    for reference in test:
        # Distrator de outro trecho, com comprimento semelhante quando possível.
        distractor = min(
            (row for row in test if row['group_id'] != reference['group_id']),
            key=lambda row: abs(len(row['evidence']) - len(reference['evidence'])),
        )
        variants = {'correct': reference['evidence'], 'none': '', 'unrelated': distractor['evidence']}
        losses = {}
        for key, evidence in variants.items():
            pair = codificar_par(tokenizer, reference | {'evidence': evidence}, config['context'])
            if pair is None:
                break
            prefix, sequence = pair
            ids = torch.tensor([sequence], device=device)
            losses[key] = F.cross_entropy(model(ids[:, :-1])[0, len(prefix) - 1:], ids[0, len(prefix):]).item()
        if len(losses) != len(variants):
            continue
        # A geração não recebe os tokens da resposta de referência.
        sequence = tokenizer.codificar(formatar_entrada(reference))
        start = len(sequence)
        for _ in range(min(48, config['context'] - start)):
            token = model(torch.tensor([sequence], device=device))[0, -1].argmax().item()
            if token == 2:
                break
            sequence.append(token)
        response = tokenizer.decodificar(sequence[start:])
        results.append({'id': reference['source_id'], 'question': reference['prompt'],
                        'expected': reference['response'], 'generated': response,
                        'exact_match': normalizar_trecho(response) == normalizar_trecho(reference['response']),
                        'loss': losses})

    if not results:
        raise SystemExit('Nenhum caso comparável.')
    report = {'step': saved['step'], 'device': device, 'count': len(results),
              'loss': {key: statistics.mean(row['loss'][key] for row in results) for key in variants},
              'exact_matches': sum(row['exact_match'] for row in results),
              'limitations': 'Amostra pequena em inglês, sobre oceanos. A perda também pode variar com a posição dos tokens. Igualdade literal não mede equivalência semântica, conversa ou fidelidade de hardware.',
              'samples': results}
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({k: v for k, v in report.items() if k != 'samples'}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    principal()
