"""Treino técnico inicial de próximo token em artigos CC BY-SA, sem diálogos artificiais."""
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
    """Reserva artigos inteiros, ajusta BPE no treino e registra perda e memória."""
    paths = sorted((ROOT / 'dados' / 'corpus_wikipedia').glob('article_*.json'))
    if len(paths) < 5:
        raise SystemExit('São necessários pelo menos cinco artigos para este teste.')
    articles = [json.loads(path.read_text(encoding='utf-8')) for path in paths]
    train, validation, test = articles[:-2], articles[-2:-1], articles[-1:]
    seed = 42
    random.seed(seed)
    torch.manual_seed(seed)
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    tokenizer = TokenizadorBPE().treinar([x['text'] for x in train], 800)
    sequences = {name: [tokenizer.codificar(a['text']) for a in group] for name, group in [('train',train),('validation',validation),('test',test)]}
    config = {'dim':256, 'heads':4, 'layers':4, 'context':256}
    model = TransformerCausal(len(tokenizer.vocab), **config).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.0003)
    if device == 'cuda': torch.cuda.reset_peak_memory_stats()
    started = time.perf_counter()
    losses = []
    for step in range(20):
        sequence = sequences['train'][step % len(sequences['train'])]
        if len(sequence) <= config['context']:
            raise SystemExit('Artigo de treino curto demais para o contexto.')
        start = random.randrange(len(sequence) - config['context'])
        sample = torch.tensor([sequence[start:start+config['context']+1]], device=device)
        logits = model(sample[:,:-1])
        loss = F.cross_entropy(logits.reshape(-1,len(tokenizer.vocab)),sample[:,1:].reshape(-1))
        optimizer.zero_grad(); loss.backward(); optimizer.step(); losses.append(float(loss.detach()))
    model.eval()
    evaluations = {}
    with torch.no_grad():
        for name in ('validation','test'):
            sequence = sequences[name][0]
            sample = torch.tensor([sequence[:config['context']+1]],device=device)
            logits = model(sample[:,:-1])
            evaluations[name] = {'loss':float(F.cross_entropy(logits.reshape(-1,len(tokenizer.vocab)),sample[:,1:].reshape(-1))), 'unknown_fraction':sequence.count(3)/len(sequence), 'tokens':len(sequence)}
    if device=='cuda': torch.cuda.synchronize()
    artifacts = ROOT / 'artefatos'; artifacts.mkdir(exist_ok=True)
    checkpoint = artifacts / 'corpus_pretrain_experimental.pt'
    if checkpoint.exists(): raise SystemExit('Checkpoint já existe; não será sobrescrito.')
    manifest = [{'title':a['title'],'revision_id':a['revision_id'],'source_url':a['source_url'],'license':a['license'],'sha256':hashlib.sha256(a['text'].encode()).hexdigest()} for a in articles]
    torch.save({'model':model.state_dict(),'optimizer':optimizer.state_dict(),'config':config,'tokenizer':{'vocab':tokenizer.vocab,'merges':tokenizer.merges},'seed':seed,'step':20,'purpose':'pretreino_tecnico_experimental','manifest':manifest},checkpoint)
    report={'purpose':'pretreino_tecnico_experimental','device':device,'torch':torch.__version__,'seed':seed,'config':config,'vocab_size':len(tokenizer.vocab),'parameters':sum(p.numel() for p in model.parameters()),'steps':20,'train_loss_first':losses[0],'train_loss_last':losses[-1],'evaluations':evaluations,'articles':{'train':[a['title'] for a in train],'validation':[a['title'] for a in validation],'test':[a['title'] for a in test]},'peak_vram_bytes':torch.cuda.max_memory_allocated() if device=='cuda' else None,'elapsed_seconds':round(time.perf_counter()-started,2),'warning':'Amostra pequena; não treinado para conversas ou ações.'}
    (artifacts/'corpus_pretrain_report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8'); print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__ == '__main__':
    principal()
