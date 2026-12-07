"""Mede o checkpoint estendido no artigo reservado e registra uma geração curta."""
import json
import sys
from pathlib import Path

import torch
from torch.nn import functional as F

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nucleo.modelo import TransformerCausal
from nucleo.tokenizador import TokenizadorBPE


def principal():
    checkpoint = ROOT / 'artefatos' / 'corpus_pretrain_extended.pt'
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    data = torch.load(checkpoint, map_location=device, weights_only=True)
    tokenizer = TokenizadorBPE(data['tokenizer']['vocab'], [tuple(x) for x in data['tokenizer']['merges']])
    model = TransformerCausal(len(tokenizer.vocab), **data['config']).to(device)
    model.load_state_dict(data['model']); model.eval()
    article_paths = sorted((ROOT / 'dados/corpus_wikipedia').glob('article_*.json'))
    test = json.loads(article_paths[-1].read_text(encoding='utf-8'))
    if test['revision_id'] != data['manifest'][-1]['revision_id']:
        raise SystemExit('O artigo reservado não corresponde ao manifesto.')
    ids = tokenizer.codificar(test['text']); context = data['config']['context']
    window = torch.tensor([ids[:context+1]],device=device)
    with torch.no_grad():
        loss = float(F.cross_entropy(model(window[:,:-1]).reshape(-1,len(tokenizer.vocab)),window[:,1:].reshape(-1)))
        generated = tokenizer.codificar('A memória RAM')
        for _ in range(24):
            sample = torch.tensor([generated[-context:]],device=device)
            generated.append(int(model(sample)[0,-1].argmax()))
    report = {'device':device,'test_article':test['title'],'test_revision':test['revision_id'],'test_loss':loss,'prompt':'A memória RAM','generation':tokenizer.decodificar(generated),'steps':data['step'],'warning':'Geração técnica não validada; não é usada no chat.'}
    (ROOT/'artefatos/corpus_extended_evaluation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__ == '__main__':
    principal()
