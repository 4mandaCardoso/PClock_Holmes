"""Avalia checkpoint experimental em pares humanos reservados e perguntas técnicas."""
import hashlib
import argparse
import json
import re
import sys
from pathlib import Path

import torch
from torch.nn import functional as F

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nucleo.modelo import TransformerCausal
from nucleo.agente import CAMPOS_DO_CATALOGO, normalizar_texto
from nucleo.catalogo import carregar_catalogo
from nucleo.evidencias import formatar_valor
from nucleo.roteamento_especialistas import dominio_do_contexto
from nucleo.tokenizador import TokenizadorBPE
from treinar_dialogo import codificar_par, formatar_entrada


def gerar_texto(model, tokenizer, prompt, context, device, block_repeats=False, max_new_tokens=96,
             forbidden_tokens=()):
    """Gera uma resposta e opcionalmente impede repetir trigramas já emitidos."""
    ids = tokenizer.codificar(prompt)
    original_length = len(ids)
    for _ in range(max_new_tokens):
        batch = torch.tensor([ids[-context:]], device=device)
        scores = model(batch)[0, -1].clone()
        scores[[0, 1, 3]] = -torch.inf
        if forbidden_tokens:
            scores[list(forbidden_tokens)] = -torch.inf
        generated = ids[original_length:]
        if block_repeats and len(generated) >= 5:
            suffix = generated[-5:]
            for pos in range(len(generated) - 5):
                if generated[pos:pos + 5] == suffix:
                    scores[generated[pos + 5]] = -torch.inf
        token = int(scores.argmax())
        if token == 2:
            break
        ids.append(token)
    return tokenizer.decodificar(ids[original_length:])


def gerar_com_busca_em_feixe(model, tokenizer, prompt, context, device, width=3, max_new_tokens=96, forbidden_tokens=()):
    """Compara continuações completas em lote, sem usar respostas da prova."""
    prefix = tokenizer.codificar(prompt)
    active = [((), 0.0)]
    completed = []

    def pontuacao_da_continuacao(entry):
        tokens, log_probability = entry
        # A normalização impede que uma resposta vazia vença só por ser curta.
        return log_probability / max(1, len(tokens)) ** 0.7

    for _ in range(max_new_tokens):
        batch = torch.tensor([(prefix + list(tokens))[-context:] for tokens, _ in active], device=device)
        scores = model(batch)[:, -1]
        scores[:, [0, 1, 3, *forbidden_tokens]] = -torch.inf
        for index, (tokens, _) in enumerate(active):
            if len(tokens) < 2:
                continue
            suffix = tokens[-2:]
            repeated = [tokens[i + 2] for i in range(len(tokens) - 2) if tokens[i:i + 2] == suffix]
            scores[index, repeated] = -torch.inf
        top = scores.log_softmax(-1).topk(width + 1)
        expanded = []
        for (tokens, previous), probabilities, ids in zip(active, top.values.tolist(), top.indices.tolist()):
            for token, probability in zip(ids, probabilities):
                if token == 2:
                    if tokens:
                        completed.append((tokens, previous + probability))
                elif probability != -float('inf'):
                    expanded.append(((*tokens, token), previous + probability))
        active = sorted(expanded, key=pontuacao_da_continuacao, reverse=True)[:width]
        completed = sorted(completed, key=pontuacao_da_continuacao, reverse=True)[:width]
        if not active:
            break
        if completed and pontuacao_da_continuacao(completed[0]) >= max(logp / max_new_tokens ** 0.7 for _, logp in active):
            break

    options = completed or active
    return tokenizer.decodificar(list(max(options, key=pontuacao_da_continuacao)[0])) if options else ''


def selecionar_fato_do_catalogo(model, tokenizer, prompt, item, context, device):
    """Compara apenas continuações que reproduzem um campo da ficha fornecida."""
    prefix = tokenizer.codificar(prompt)
    scores = []
    for key, (_, label, unit) in CAMPOS_DO_CATALOGO.items():
        if item.get(key) is None:
            continue
        value = formatar_valor(item[key], unit)
        continuation = tokenizer.codificar(f'A ficha informa {value} para {label}.') + [2]
        ids = torch.tensor([prefix + continuation], device=device)
        if ids.shape[1] > context + 1 or 3 in continuation:
            continue
        logits = model(ids[:, :-1])[0, len(prefix)-1:]
        loss = F.cross_entropy(logits, ids[0, len(prefix):])
        scores.append((float(loss), value))
    return min(scores)[1] if scores else None


def principal():
    parser = argparse.ArgumentParser()
    parser.add_argument('checkpoint', type=Path)
    parser.add_argument('--rank-values', action='store_true',
                        help='Compara respostas livres com escolha restrita à ficha.')
    args = parser.parse_args()
    checkpoint_path = args.checkpoint.resolve()
    filename = 'test_evaluation_ranked.json' if args.rank_values else 'test_evaluation.json'
    output = checkpoint_path.parent / filename
    if output.exists():
        raise SystemExit('Avaliação já existe e não será sobrescrita.')
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    checkpoint = torch.load(checkpoint_path,map_location=device,weights_only=True)
    if checkpoint.get('purpose') != 'human_dialogue_experimental':
        raise SystemExit('Tipo inesperado de checkpoint.')
    # Seleciona o conjunto correspondente ao checkpoint e verifica sua integridade abaixo.
    sources = {'CC-BY-4.0': 'dados/pira_human/pairs.jsonl',
               'CC BY-SA 4.0': 'dados/superuser_historical/pairs.jsonl',
               'Apache-2.0': 'dados/oasst1_human/pairs.jsonl',
               'mixed_documented': 'dados/dialogue_mix/pairs.jsonl',
               'documented_official_facts': 'dados/grounded_dialogue/pairs.jsonl',
               'local_dialogue_distillation': 'dados/free_dialogue/pairs.jsonl',
               'local_guided_distillation': 'dados/guided_dialogue/pairs.jsonl',
               'local_guided_expanded': 'dados/guided_expanded_dialogue/pairs.jsonl',
               'local_guided_references': 'dados/guided_reference_dialogue/pairs.jsonl',
               'local_guided_atomic': 'dados/guided_atomic_dialogue/pairs.jsonl',
               'local_guided_typed': 'dados/guided_typed_dialogue/pairs.jsonl',
               'local_guided_last': 'dados/guided_last_dialogue/pairs.jsonl',
               'local_guided_expert': 'dados/guided_expert_dialogue/pairs.jsonl',
               'local_guided_expert_rich': 'dados/guided_expert_rich_dialogue/pairs.jsonl'}
    license_name = checkpoint.get('dataset_license')
    if license_name not in sources:
        raise SystemExit('Licença ou conjunto de dados desconhecido.')
    candidates = [ROOT / sources[license_name]]
    if license_name == 'local_guided_expert':
        candidates.extend(ROOT / 'dados' / filename for filename in (
            'treino_fontes_reparo.jsonl', 'treino_fontes_reparo_variado.jsonl',
        ))
    if license_name == 'CC-BY-4.0':
        candidates.append(ROOT / 'dados/pira_evidence/pairs.jsonl')
    if license_name == 'Apache-2.0':
        candidates.append(ROOT / 'dados/oasst1_history/pairs.jsonl')
        candidates.append(ROOT / 'dados/oasst2_history/pairs.jsonl')
        candidates.append(ROOT / 'dados/aya_pt_human/pairs.jsonl')
    source = next(
        (path for path in candidates if path.is_file()
         and hashlib.sha256(path.read_bytes()).hexdigest() == checkpoint['source_dataset_sha256']),
        None,
    )
    if source is None:
        raise SystemExit('O dataset foi alterado desde o treino.')
    rows = [json.loads(line) for line in source.read_text(encoding='utf-8').splitlines() if line.strip()]
    if license_name in ('local_guided_expert', 'local_guided_expert_rich'):
        rows = [row for row in rows if dominio_do_contexto(row['evidence']) == checkpoint['expert']]
    tokenizer = TokenizadorBPE(checkpoint['tokenizer']['vocab'], [tuple(x) for x in checkpoint['tokenizer']['merges']])
    model = TransformerCausal(len(tokenizer.vocab),**checkpoint['config']).to(device)
    model.load_state_dict(checkpoint['model']); model.eval()
    usable = [pair for row in rows if row['split']=='test' and (pair := codificar_par(tokenizer,row,checkpoint['config']['context']))]
    losses=[]; generations=[]; grounded_facts=[]
    catalog = {item['id']: item for item in carregar_catalogo()} if args.rank_values else {}
    with torch.no_grad():
        for prefix,full in usable:
            tokens=torch.tensor([full],device=device)
            logits=model(tokens[:,:-1])[0]
            losses.append(float(F.cross_entropy(logits[len(prefix)-1:],tokens[0,len(prefix):])))
        # Cenários de avaliação, mantidos fora dos dados de treino.
        examples = (
            ('', 'Oi, tudo bem?'),
            ('', 'O que é RAM?'),
            ('Pergunta: O que é RAM? Resposta: É a memória temporária de trabalho. ', 'E 16 GB é suficiente?'),
            ('', 'Meu PC não liga. O que devo verificar?'),
            ('', 'Uma GPU de 320 mm cabe em um gabinete com limite de 300 mm?'),
        )
        for history, question in examples:
            prompt = history + 'Pergunta: ' + question + ' Resposta:'
            context = checkpoint['config']['context']
            generations.append({
                'history': history, 'question': question,
                'generated': gerar_texto(model, tokenizer, prompt, context, device),
                'generated_trigram_block': gerar_texto(model, tokenizer, prompt, context, device, block_repeats=True),
                'unknown_prompt_tokens': tokenizer.codificar(prompt).count(3),
            })
        for row in rows:
            if row['split'] != 'test' or row.get('origin') != 'deterministic_official_catalog':
                continue
            # O valor esperado é comparado com fronteiras completas, inclusive as unidades.
            prompt = formatar_entrada(row)
            answer = gerar_texto(model, tokenizer, prompt, checkpoint['config']['context'],
                              device, block_repeats=True)
            expected = row['response'].removeprefix('A ficha informa ').rsplit(' para ', 1)[0]
            needle = re.escape(normalizar_texto(expected))
            result = {
                'product': row['group_id'], 'question': row['prompt'], 'expected_value': expected,
                'answer': answer,
                'value_recovered': bool(re.search(r'(?<!\w)' + needle + r'(?!\w)', normalizar_texto(answer))),
            }
            if args.rank_values:
                result['ranked_value'] = selecionar_fato_do_catalogo(
                    model, tokenizer, prompt, catalog[row['group_id']], checkpoint['config']['context'], device
                )
            grounded_facts.append(result)
    report={'device':device,'step':checkpoint['step'],'test_pairs':len(usable),'test_mean_loss':sum(losses)/len(losses) if losses else None,'samples':generations,'warning':'Dados de diálogo genéricos; não mede ações, fidelidade ao catálogo ou segurança. Teste foi observado nesta etapa e não é uma avaliação final independente.'}
    if grounded_facts:
        report['grounded_facts'] = {'matched': sum(row['value_recovered'] for row in grounded_facts),
                                    'total': len(grounded_facts), 'cases': grounded_facts}
        if args.rank_values:
            report['grounded_facts']['ranked_matched'] = sum(
                row['ranked_value'] == row['expected_value'] for row in grounded_facts
            )
    output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__ == '__main__':
    principal()
