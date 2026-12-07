"""Continua o pré-treino técnico com parada antecipada por validação.

Este experimento usa apenas artigos identificados no checkpoint anterior. O artigo
de teste permanece intocado durante a seleção do melhor checkpoint.
"""
import hashlib
import argparse
import json
import random
import sys
import time
from datetime import datetime
from pathlib import Path

import torch
from torch.nn import functional as F

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nucleo.modelo import TransformerCausal
from nucleo.tokenizador import TokenizadorBPE


def principal():
    """Retoma estado, valida janelas fixas e para quando não há melhora sustentada."""
    parser = argparse.ArgumentParser()
    parser.add_argument('--checkpoint', type=Path, default=ROOT / 'artefatos/corpus_pretrain_extended.pt')
    parser.add_argument('--extra', action='store_true', help='Inclui artigos extras sem alterar validação e teste.')
    args = parser.parse_args()
    source = args.checkpoint
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    saved = torch.load(source, map_location=device, weights_only=True)
    paths = sorted((ROOT / 'dados/corpus_wikipedia').glob('article_*.json'))
    articles = [json.loads(path.read_text(encoding='utf-8')) for path in paths]
    if len(articles) != len(saved['manifest']):
        raise SystemExit('A quantidade de artigos diverge do manifesto do checkpoint.')
    for article, entry in zip(articles, saved['manifest']):
        if article['revision_id'] != entry['revision_id'] or hashlib.sha256(article['text'].encode('utf-8')).hexdigest() != entry['sha256']:
            raise SystemExit('O conteúdo ou a revisão de um artigo foi alterado.')

    tokenizer = TokenizadorBPE(saved['tokenizer']['vocab'], [tuple(x) for x in saved['tokenizer']['merges']])
    train_articles = articles[:-2]
    extra_manifest = []
    if args.extra:
        seen = {article['page_id'] for article in articles}
        for path in sorted((ROOT / 'dados/corpus_wikipedia_extra').glob('*.json')):
            article = json.loads(path.read_text(encoding='utf-8'))
            if article['page_id'] in seen:
                continue
            seen.add(article['page_id'])
            train_articles.append(article)
            extra_manifest.append({'title':article['title'],'page_id':article['page_id'],'revision_id':article['revision_id'],'source_url':article['source_url'],'license':article['license'],'sha256':hashlib.sha256(article['text'].encode('utf-8')).hexdigest()})
    train = [tokenizer.codificar(article['text']) for article in train_articles]
    validation = tokenizer.codificar(articles[-2]['text'])
    context = saved['config']['context']
    if any(len(seq) <= context for seq in train) or len(validation) <= context:
        raise SystemExit('Algum artigo é curto demais para o contexto configurado.')
    model = TransformerCausal(len(tokenizer.vocab), **saved['config']).to(device)
    model.load_state_dict(saved['model'])
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.0003)
    optimizer.load_state_dict(saved['optimizer'])
    random.seed(44)
    torch.manual_seed(44)
    run = ROOT / 'artefatos' / 'runs' / datetime.now().strftime('corpus_%Y%m%d_%H%M%S')
    run.mkdir(parents=True, exist_ok=False)
    checkpoint = run / 'best.pt'
    offsets = [round(i * (len(validation) - context - 1) / 7) for i in range(8)]
    best = float('inf')
    misses = 0
    measurements = []
    start_time = time.perf_counter()
    if device == 'cuda':
        torch.cuda.reset_peak_memory_stats()

    for step in range(1, 2001):
        model.train()
        seq = train[(step - 1) % len(train)]
        offset = random.randrange(len(seq) - context)
        batch = torch.tensor([seq[offset:offset + context + 1]], device=device)
        logits = model(batch[:, :-1])
        loss = F.cross_entropy(logits.reshape(-1, len(tokenizer.vocab)), batch[:, 1:].reshape(-1))
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()
        if step % 100:
            continue
        model.eval()
        with torch.no_grad():
            scores = []
            for pos in offsets:
                batch = torch.tensor([validation[pos:pos + context + 1]], device=device)
                logits = model(batch[:, :-1])
                scores.append(float(F.cross_entropy(logits.reshape(-1, len(tokenizer.vocab)), batch[:, 1:].reshape(-1))))
        pontuar = sum(scores) / len(scores)
        total_step = saved['step'] + step
        measurements.append({'step': total_step, 'train_loss': float(loss.detach()), 'validation_loss': pontuar})
        print(json.dumps(measurements[-1]), flush=True)
        if pontuar < best - 0.005:
            best = pontuar
            misses = 0
            torch.save({'model':model.state_dict(),'optimizer':optimizer.state_dict(),'config':saved['config'],'tokenizer':saved['tokenizer'],'seed':44,'step':total_step,'purpose':'pretreino_tecnico_experimental','manifest':saved['manifest'],'extra_manifest':extra_manifest}, checkpoint)
        else:
            misses += 1
        if misses >= 4:
            break

    if device == 'cuda':
        torch.cuda.synchronize()
    report = {'device':device,'train_articles':[a['title'] for a in train_articles],'elapsed_seconds':round(time.perf_counter()-start_time,2),'peak_vram_bytes':torch.cuda.max_memory_allocated() if device=='cuda' else None,'best_validation_loss':best,'measurements':measurements,'reason':'parada antecipada' if misses>=4 else 'limite de 2000 passos adicionais','checkpoint':str(checkpoint),'warning':'Pré-treino de linguagem em artigos; não é treino de conversa nem de ações.'}
    (run/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'run':str(run),'best':best,'reason':report['reason']},ensure_ascii=False),flush=True)


if __name__ == '__main__':
    principal()
