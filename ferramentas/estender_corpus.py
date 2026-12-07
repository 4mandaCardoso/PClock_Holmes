"""Continua um pré-treino técnico e mede um artigo reservado a cada etapa."""
import hashlib
import json
import random
import sys
import time
from pathlib import Path

import torch
from torch.nn import functional as F

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nucleo.modelo import TransformerCausal
from nucleo.tokenizador import TokenizadorBPE


def principal():
    original = ROOT / 'artefatos' / 'corpus_pretrain_experimental.pt'
    output = ROOT / 'artefatos' / 'corpus_pretrain_extended.pt'
    if output.exists():
        raise SystemExit('Checkpoint estendido já existe; não será sobrescrito.')
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    data = torch.load(original, map_location=device, weights_only=True)
    articles = [json.loads(p.read_text(encoding='utf-8')) for p in sorted((ROOT / 'dados/corpus_wikipedia').glob('article_*.json'))]
    for article, source in zip(articles, data['manifest']):
        if article['revision_id'] != source['revision_id'] or hashlib.sha256(article['text'].encode()).hexdigest() != source['sha256']:
            raise SystemExit('Artigo alterado em relação ao checkpoint original.')
    tok = TokenizadorBPE(data['tokenizer']['vocab'], [tuple(x) for x in data['tokenizer']['merges']])
    train = [tok.codificar(a['text']) for a in articles[:-2]]
    validation = tok.codificar(articles[-2]['text'])
    context = data['config']['context']
    model = TransformerCausal(len(tok.vocab), **data['config']).to(device)
    model.load_state_dict(data['model'])
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.0003)
    optimizer.load_state_dict(data['optimizer'])
    random.seed(43); torch.manual_seed(43)
    if device == 'cuda': torch.cuda.reset_peak_memory_stats()
    started = time.perf_counter(); measurements = []
    for step in range(300):
        model.train(); seq=train[step % len(train)]; start=random.randrange(len(seq)-context)
        batch=torch.tensor([seq[start:start+context+1]],device=device)
        loss=F.cross_entropy(model(batch[:,:-1]).reshape(-1,len(tok.vocab)),batch[:,1:].reshape(-1))
        optimizer.zero_grad(); loss.backward(); optimizer.step()
        if (step+1) % 100 == 0:
            model.eval()
            with torch.no_grad():
                val=torch.tensor([validation[:context+1]],device=device)
                val_loss=F.cross_entropy(model(val[:,:-1]).reshape(-1,len(tok.vocab)),val[:,1:].reshape(-1))
            measurements.append({'step':data['step']+step+1,'train_loss':float(loss.detach()),'validation_loss':float(val_loss)})
            print(json.dumps(measurements[-1]),flush=True)
    if device == 'cuda': torch.cuda.synchronize()
    data.update({'model':model.state_dict(),'optimizer':optimizer.state_dict(),'step':data['step']+300})
    torch.save(data,output)
    report={'device':device,'measurements':measurements,'elapsed_seconds':round(time.perf_counter()-started,2),'peak_vram_bytes':torch.cuda.max_memory_allocated() if device=='cuda' else None,'checkpoint':str(output),'warning':'Experimento de linguagem com corpus pequeno; não treinado para ações ou conversa.'}
    (ROOT/'artefatos/corpus_extended_report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')


if __name__ == '__main__':
    principal()
