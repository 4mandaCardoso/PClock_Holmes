"""Experimento supervisionado com pares do OASST1 declarados humanos.

Não cria o modelo de produção: há poucos diálogos gerais, filtragem heurística
e não há rótulos de ações de hardware ou prova de fidelidade às fontes.
"""
import hashlib
import argparse
from collections import defaultdict
import json
import re
import random
import sys
import time
from datetime import datetime
from pathlib import Path

import torch
from torch.nn import functional as F

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nucleo.modelo import TransformerCausal, herdar_pesos
from nucleo.roteamento_especialistas import DOMINIOS_ESPECIALIZADOS, dominio_do_contexto
from nucleo.tokenizador import TokenizadorBPE


def formatar_entrada(row):
    """Coloca o documento e o histórico antes da instrução de resposta."""
    # O histórico entra no contexto, mas só a resposta final recebe supervisão.
    previous = ' '.join(
        ('Pergunta: ' if turn['role'] == 'prompter' else 'Resposta: ') + turn['text']
        for turn in row.get('history', [])
    )
    evidence = ' Evidência: ' + row['evidence'] if row.get('evidence') else ''
    question = ' Pergunta: ' + row['prompt']
    context = question + evidence if row.get('evidence_after') else evidence + question
    return (previous + context + ' Resposta:').strip()


def codificar_par(tokenizer, row, context):
    """Mantém o contexto e a resposta inteiros e exclui entradas desconhecidas."""
    prefix = tokenizer.codificar(formatar_entrada(row))
    full = prefix + tokenizer.codificar(row['response']) + [2]
    if len(full) > context + 1 or len(full) <= len(prefix) or 3 in full:
        return None
    return prefix, full


def principal():
    parser = argparse.ArgumentParser()
    dataset = parser.add_mutually_exclusive_group()
    dataset.add_argument('--pira', action='store_true', help='Experimenta os pares humanos originais do Pirá 1.0.')
    dataset.add_argument('--superuser', action='store_true', help='Experimenta perguntas técnicas históricas em inglês.')
    dataset.add_argument('--history', action='store_true', help='Treina com o histórico humano da ramificação.')
    dataset.add_argument('--oasst2', action='store_true', help='Treina com as ramificações do OpenAssistant 2.')
    dataset.add_argument('--aya', action='store_true', help='Treina com anotações originais em português do Aya.')
    dataset.add_argument('--mix', action='store_true', help='Mistura diálogo humano, histórico e amostra técnica.')
    dataset.add_argument('--evidence', action='store_true', help='Inclui os trechos do Pirá no contexto.')
    dataset.add_argument('--grounded', action='store_true', help='Aprende a extrair fatos da ficha oficial no contexto.')
    dataset.add_argument('--free-dialogue', action='store_true', help='Ajusta a geração livre com diálogos locais.')
    parser.add_argument('--resume', type=Path, help='Continua um checkpoint do mesmo conjunto de dados.')
    parser.add_argument('--base', type=Path, help='Checkpoint local de pré-treino para a etapa supervisionada.')
    parser.add_argument('--steps', type=int, default=1500, help='Número máximo de passos adicionais.')
    parser.add_argument('--context', type=int, default=512, help='Janela máxima de tokens, sem truncar exemplos.')
    parser.add_argument('--ff-dim', type=int, help='Amplia os neurônios da camada interna de cada bloco.')
    parser.add_argument('--batch-size', type=int, default=1, help='Pares supervisionados por atualização.')
    parser.add_argument('--balance-free-dialogue', action='store_true',
                        help='Reforça diagnóstico e diálogo frente a exemplos numéricos.')
    parser.add_argument('--augment-free-dialogue', action='store_true',
                        help='Varia a escrita das perguntas e representa URLs oficiais como unidades.')
    parser.add_argument('--tool-context', action='store_true', help='Usa diálogos com dados estruturados de ferramentas.')
    parser.add_argument('--expanded-tools', action='store_true', help='Amplia o treino de ferramentas com comparações.')
    parser.add_argument('--value-references', action='store_true', help='Aprende a citar valores das ferramentas sem arredondar.')
    parser.add_argument('--atomic-actions', action='store_true', help='Usa marcadores inteiros e equilibra ações raras.')
    parser.add_argument('--typed-actions', action='store_true', help='Distingue riscos, erros e lacunas nos marcadores.')
    parser.add_argument('--plan-last', action='store_true', help='Coloca os dados logo antes da resposta.')
    parser.add_argument('--expert', choices=DOMINIOS_ESPECIALIZADOS, help='Ajusta separadamente um domínio do gerador.')
    parser.add_argument('--dados-especialista', type=Path, help='Usa um conjunto local do mesmo formato para o especialista.')
    parser.add_argument('--rich-catalog', action='store_true', help='Usa referências de fatos textuais no catálogo.')
    parser.add_argument('--fontes-reparo', action='store_true', help='Acrescenta sintomas derivados de fontes públicas.')
    parser.add_argument('--fontes-reparo-variadas', action='store_true', help='Inclui relatos curtos além das perguntas derivadas.')
    parser.add_argument('--unfreeze-layers', type=int, default=2, help='Quantidade de blocos finais descongelados no ajuste de especialista.')
    parser.add_argument('--lr', type=float, default=0.0001, help='Taxa de aprendizado do AdamW.')
    args = parser.parse_args()
    if args.dados_especialista and (not args.expert or args.fontes_reparo):
        parser.error('--dados-especialista exige --expert e não combina com --fontes-reparo.')
    if not 1 <= args.batch_size <= 16:
        parser.error('--batch-size deve estar entre 1 e 16.')
    if (args.balance_free_dialogue or args.augment_free_dialogue or args.tool_context) and not args.free_dialogue:
        parser.error('As opções de variação e balanceamento exigem --free-dialogue.')
    if args.expanded_tools and not args.tool_context:
        parser.error('--expanded-tools exige --tool-context.')
    if args.value_references and not args.expanded_tools:
        parser.error('--value-references exige --expanded-tools.')
    if args.atomic_actions and not args.value_references:
        parser.error('--atomic-actions exige --value-references.')
    if args.typed_actions and not args.atomic_actions:
        parser.error('--typed-actions exige --atomic-actions.')
    if args.plan_last and not args.typed_actions:
        parser.error('--plan-last exige --typed-actions.')
    if args.expert and not args.plan_last:
        parser.error('--expert exige --plan-last.')
    if args.rich_catalog and args.expert != 'catalogo':
        parser.error('--rich-catalog exige --expert catalogo.')
    if args.fontes_reparo and args.expert != 'diagnostico':
        parser.error('--fontes-reparo exige --expert diagnostico.')
    if args.fontes_reparo_variadas and not args.fontes_reparo:
        parser.error('--fontes-reparo-variadas exige --fontes-reparo.')
    if args.resume and args.base:
        parser.error('--resume e --base são mutuamente exclusivos.')
    source = args.base or ROOT / 'artefatos/runs/corpus_20261205_230733/best.pt'
    if args.mix:
        data_path = ROOT / 'dados/dialogue_mix/pairs.jsonl'
        expected_origin = ('human_aya_pt_original', 'human_declared_oasst2_synthetic_false', 'historical_ptso_arduino')
        dataset_license = 'mixed_documented'
    elif args.free_dialogue:
        folder = ('guided_expert_rich_dialogue' if args.rich_catalog else 'guided_expert_dialogue'
                  if args.expert else 'guided_last_dialogue' if args.plan_last else 'guided_typed_dialogue'
                  if args.typed_actions else 'guided_atomic_dialogue'
                  if args.atomic_actions else 'guided_reference_dialogue'
                  if args.value_references else 'guided_expanded_dialogue'
                  if args.expanded_tools else 'guided_dialogue' if args.tool_context else 'free_dialogue')
        data_path = ROOT / 'dados' / folder / 'pairs.jsonl'
        if args.dados_especialista:
            data_path = args.dados_especialista
        if args.fontes_reparo:
            nome = 'treino_fontes_reparo_variado.jsonl' if args.fontes_reparo_variadas else 'treino_fontes_reparo.jsonl'
            data_path = ROOT / 'dados' / nome
        expected_origin = ('local_dialogue_distillation', 'local_verified_fact_distillation')
        dataset_license = ('local_guided_expert_rich' if args.rich_catalog else 'local_guided_expert'
                           if args.expert else 'local_guided_last'
                           if args.plan_last else 'local_guided_typed' if args.typed_actions else
                           'local_guided_atomic' if args.atomic_actions else
                           'local_guided_references' if args.value_references else
                           'local_guided_expanded' if args.expanded_tools else
                           'local_guided_distillation' if args.tool_context else 'local_dialogue_distillation')
    elif args.grounded:
        data_path = ROOT / 'dados/grounded_dialogue/pairs.jsonl'
        expected_origin = ('deterministic_official_catalog', 'deterministic_hardware_simulation')
        dataset_license = 'documented_official_facts'
    elif args.aya:
        data_path = ROOT / 'dados/aya_pt_human/pairs.jsonl'
        expected_origin, dataset_license = 'human_aya_pt_original', 'Apache-2.0'
    elif args.oasst2:
        data_path = ROOT / 'dados/oasst2_history/pairs.jsonl'
        expected_origin, dataset_license = 'human_declared_oasst2_synthetic_false', 'Apache-2.0'
    elif args.evidence:
        data_path = ROOT / 'dados/pira_evidence/pairs.jsonl'
        expected_origin, dataset_license = 'human_pira_1_evidence', 'CC-BY-4.0'
    elif args.pira:
        data_path, expected_origin, dataset_license = ROOT / 'dados/pira_human/pairs.jsonl', 'human_pira_1_original', 'CC-BY-4.0'
    elif args.superuser:
        data_path, expected_origin, dataset_license = ROOT / 'dados/superuser_historical/pairs.jsonl', 'superuser_pre_november_2022', 'CC BY-SA 4.0'
    else:
        folder = 'oasst1_history' if args.history else 'oasst1_human'
        data_path, expected_origin, dataset_license = ROOT / 'dados' / folder / 'pairs.jsonl', 'human_declared_oasst1_synthetic_false', 'Apache-2.0'
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    checkpoint = torch.load(source, map_location=device, weights_only=True)
    if args.resume:
        checkpoint = torch.load(args.resume, map_location=device, weights_only=True)
        expected_hash = hashlib.sha256(data_path.read_bytes()).hexdigest()
        if checkpoint.get('source_dataset_sha256') != expected_hash:
            raise SystemExit('O checkpoint não corresponde ao conjunto selecionado.')
    rows = [json.loads(line) for line in data_path.read_text(encoding='utf-8').splitlines() if line.strip()]
    if args.expert:
        rows = [row for row in rows if dominio_do_contexto(row['evidence']) == args.expert]
    allowed_origins = expected_origin if isinstance(expected_origin, tuple) else (expected_origin,)
    if any(row.get('origin') not in allowed_origins for row in rows):
        raise SystemExit('Origem inesperada no conjunto de diálogos.')
    groups = {}
    for row in rows:
        group, split = row['group_id'], row['split']
        if group in groups and groups[group] != split:
            raise SystemExit('Árvore encontrada em mais de uma partição.')
        groups[group] = split
    tokenizer = TokenizadorBPE(checkpoint['tokenizer']['vocab'], [tuple(x) for x in checkpoint['tokenizer']['merges']])
    old_tokenizer = TokenizadorBPE(dict(tokenizer.vocab), tokenizer.merges)
    # Semente anterior à expansão: as novas posições e embeddings também são reproduzíveis.
    random.seed(45)
    torch.manual_seed(45)
    # Somente caracteres presentes no treino são adicionados ao vocabulário.
    before = len(tokenizer.vocab)
    for row in rows:
        if row['split'] == 'train':
            for char in (formatar_entrada(row) + row['response']).lower():
                if not char.isspace() and char not in tokenizer.vocab:
                    tokenizer.vocab[char] = len(tokenizer.vocab)
            if args.augment_free_dialogue:
                for url in re.findall(r'https?://\S+', row['response']):
                    symbol = url + '</w>'
                    if symbol not in tokenizer.vocab:
                        tokenizer.vocab[symbol] = len(tokenizer.vocab)
            if args.atomic_actions:
                for marker in re.findall(r'\b(?:zaction_[a-z_]+|zref\d+)\b', row.get('evidence', '')):
                    symbol = marker + '</w>'
                    if symbol not in tokenizer.vocab:
                        tokenizer.vocab[symbol] = len(tokenizer.vocab)
    tokenizer = TokenizadorBPE(tokenizer.vocab, tokenizer.merges)
    if args.context < checkpoint['config']['context'] or args.context > 2048:
        raise SystemExit('O contexto deve manter a janela anterior e não exceder 2048 tokens.')
    config = dict(checkpoint['config']); config['context'] = args.context
    old_ff = config.get('ff_dim') or 4 * config['dim']
    if args.ff_dim is not None:
        if not old_ff <= args.ff_dim <= 8192:
            parser.error(f'--ff-dim deve estar entre {old_ff} e 8192.')
        config['ff_dim'] = args.ff_dim
    model = TransformerCausal(len(tokenizer.vocab), **config)
    herdar_pesos(model, checkpoint['model'])
    if args.atomic_actions:
        with torch.no_grad():
            for marker, index in tokenizer._control_ids.items():
                if index < before:
                    continue
                pieces = [piece for piece in old_tokenizer.codificar(marker.removeprefix('zaction_')) if piece != 3]
                if pieces:
                    for weights in (model.token_embedding.weight, model.output.weight):
                        weights[index].copy_(weights[pieces].mean(0))
    model.to(device)
    if args.expert:
        # O domínio adapta os últimos blocos sem apagar a base compartilhada.
        n_layers = len(model.blocks.layers)
        if args.unfreeze_layers < n_layers:
            for layer in list(model.blocks.layers)[:-args.unfreeze_layers]:
                layer.requires_grad_(False)
    prepared = {'train': [], 'validation': [], 'test': []}
    excluded = {'train': 0, 'validation': 0, 'test': 0}
    by_action = defaultdict(list)
    for row in rows:
        pair = codificar_par(tokenizer,row,config['context'])
        if pair is None: excluded[row['split']] += 1
        else:
            prepared[row['split']].append(pair)
            if args.atomic_actions and row['split'] == 'train':
                action = row['evidence'].split(';', 1)[0]
                by_action[action].append(pair)
            # Aumenta a exposição a turnos e ao suporte técnico sem alterar validação ou teste.
            if args.mix and row['split'] == 'train' and row['origin'] != 'human_aya_pt_original':
                prepared['train'].extend([pair] * 3)
            if args.balance_free_dialogue and row['split'] == 'train':
                text = row['prompt'].casefold()
                if row['origin'] == 'local_verified_fact_distillation' or not any(ch.isdigit() for ch in text):
                    prepared['train'].extend([pair] * 2)
            if args.augment_free_dialogue and row['split'] == 'train':
                # Preserva modelos, unidades e contexto. Varia apenas a abertura e o fechamento.
                alternatives = (
                    f'Surgiu uma dúvida: {row["prompt"]}',
                    f'{row["prompt"].rstrip(".?!")} me explica por favor?',
                )
                for prompt in alternatives:
                    variant = codificar_par(tokenizer, {**row, 'prompt': prompt}, config['context'])
                    if variant:
                        prepared['train'].append(variant)
                        if args.atomic_actions:
                            by_action[action].append(variant)
    if args.atomic_actions:
        # As ações raras ganham exposição sem mudar a validação nem a prova final.
        for pairs in by_action.values():
            missing = max(0, 120 - len(pairs))
            prepared['train'].extend(random.choices(pairs, k=missing))
    if min(len(prepared[name]) for name in prepared) < 3:
        raise SystemExit('Exemplos insuficientes em pelo menos uma partição.')
    random.seed(45); torch.manual_seed(45)
    optimizer = torch.optim.AdamW((p for p in model.parameters() if p.requires_grad), lr=args.lr)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=max(1, args.steps), eta_min=args.lr * 0.1)
    prefix = f'expert_{args.expert}' if args.expert else 'human_dialogue'
    run = ROOT/'artefatos'/'runs'/datetime.now().strftime(prefix + '_%Y%m%d_%H%M%S')
    run.mkdir(parents=True,exist_ok=False)
    best_path = run/'best.pt'; best=float('inf'); misses=0; history=[]; started=time.perf_counter()
    if device=='cuda': torch.cuda.reset_peak_memory_stats()

    def calcular_perda_do_par(pair):
        prefix, full = pair
        ids=torch.tensor([full],device=device)
        logits=model(ids[:,:-1])[0]
        # A perda começa no primeiro token da resposta; não treina para repetir a pergunta.
        return F.cross_entropy(logits[len(prefix)-1:],ids[0,len(prefix):])

    def calcular_perda_do_lote(pairs):
        # Padding à direita não afeta tokens reais sob a máscara causal.
        length = max(len(full) - 1 for _, full in pairs)
        inputs, targets = [], []
        for prefix, full in pairs:
            padding = [0] * (length - len(full) + 1)
            inputs.append(full[:-1] + padding)
            targets.append([-100] * (len(prefix) - 1) + full[len(prefix):] + [-100] * len(padding))
        logits = model(torch.tensor(inputs, device=device))
        labels = torch.tensor(targets, device=device)
        return F.cross_entropy(logits.flatten(0, 1), labels.flatten())

    initial_step = checkpoint.get('step', 0) if args.resume else 0
    training = prepared['train']
    index = len(training)
    patience = 10 if args.expert else 6 if args.free_dialogue else 4
    for step in range(1,args.steps + 1):
        # Embaralha a cada época para evitar viés de ordenação por autor ou árvore.
        if index >= len(training):
            random.shuffle(training)
            index = 0
        batch = training[index:index + args.batch_size]
        index += args.batch_size
        model.train()
        loss = calcular_perda_do_par(batch[0]) if len(batch) == 1 else calcular_perda_do_lote(batch)
        optimizer.zero_grad(); loss.backward(); torch.nn.utils.clip_grad_norm_(model.parameters(),1.0); optimizer.step(); scheduler.step()
        interval = 100 if args.expert else 200 if args.aya or args.mix or args.free_dialogue else 50
        if step % interval: continue
        model.eval()
        with torch.no_grad(): validation = sum(float(calcular_perda_do_par(pair)) for pair in prepared['validation'])/len(prepared['validation'])
        metric={'step':step,'train_loss':float(loss.detach()),'validation_loss':validation}; history.append(metric); print(json.dumps(metric),flush=True)
        if validation < best - 0.005:
            best=validation; misses=0
            torch.save({'model':model.state_dict(),'config':config,'tokenizer':{'vocab':tokenizer.vocab,'merges':tokenizer.merges},'purpose':'human_dialogue_experimental','source_checkpoint':str(args.resume or source),'source_dataset_sha256':hashlib.sha256(data_path.read_bytes()).hexdigest(),'dataset_license':dataset_license,'step':initial_step + step,'expert':args.expert},best_path)
        else: misses += 1
        if misses >= patience: break
    if device=='cuda': torch.cuda.synchronize()
    report={'device':device,'usable':{k:len(v) for k,v in prepared.items()},'excluded':excluded,'vocab_before':before,'vocab_after':len(tokenizer.vocab),'context':config['context'],'best_validation_loss':best,'measurements':history,'reason':'parada antecipada' if misses>=patience else 'limite de passos','seconds':round(time.perf_counter()-started,2),'peak_vram_bytes':torch.cuda.max_memory_allocated() if device=='cuda' else None,'checkpoint':str(best_path),'warning':'Experimental; não aprovado para chat nem avaliado para ações ou fidelidade de hardware.'}
    report['batch_size'] = args.batch_size
    report['balanced_free_dialogue'] = args.balance_free_dialogue
    report['augmented_free_dialogue'] = args.augment_free_dialogue
    report['expert'] = args.expert
    report['ff_dim'] = config.get('ff_dim', old_ff)
    report['parameters'] = sum(parameter.numel() for parameter in model.parameters())
    (run/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8'); print(json.dumps({'run':str(run),'usable':report['usable'],'reason':report['reason']},ensure_ascii=False),flush=True)


if __name__ == '__main__':
    principal()
