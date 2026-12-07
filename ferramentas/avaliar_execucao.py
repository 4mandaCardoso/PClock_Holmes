"""Avalia uma única vez um checkpoint selecionado no artigo de teste reservado."""
import hashlib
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
    if len(sys.argv) != 2:
        raise SystemExit('Uso: python ferramentas/avaliar_execucao.py caminho\\best.pt')
    path = Path(sys.argv[1]).resolve()
    output = path.parent / 'test_evaluation.json'
    if output.exists():
        raise SystemExit('Já existe avaliação para esta execução; o arquivo não será sobrescrito.')
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    saved = torch.load(path, map_location=device, weights_only=True)
    paths = sorted((ROOT / 'dados/corpus_wikipedia').glob('article_*.json'))
    if len(paths) != len(saved['manifest']):
        raise SystemExit('A lista de artigos mudou após o treino.')
    article = json.loads(paths[-1].read_text(encoding='utf-8'))
    entry = saved['manifest'][-1]
    if article['revision_id'] != entry['revision_id'] or hashlib.sha256(article['text'].encode()).hexdigest() != entry['sha256']:
        raise SystemExit('O artigo reservado diverge do manifesto.')
    tokenizer = TokenizadorBPE(saved['tokenizer']['vocab'], [tuple(x) for x in saved['tokenizer']['merges']])
    ids = tokenizer.codificar(article['text'])
    context = saved['config']['context']
    if len(ids) <= context:
        raise SystemExit('Artigo reservado curto demais.')
    model = TransformerCausal(len(tokenizer.vocab), **saved['config']).to(device)
    model.load_state_dict(saved['model'])
    model.eval()
    scores = []
    generations = []
    with torch.no_grad():
        for i in range(8):
            offset = round(i * (len(ids) - context - 1) / 7)
            batch = torch.tensor([ids[offset:offset + context + 1]], device=device)
            logits = model(batch[:, :-1])
            scores.append(float(F.cross_entropy(logits.reshape(-1, len(tokenizer.vocab)), batch[:, 1:].reshape(-1))))
        for prompt in ('A memória RAM', 'Um processador', 'Uma placa de vídeo'):
            generated = tokenizer.codificar(prompt)
            for _ in range(32):
                batch = torch.tensor([generated[-context:]], device=device)
                generated.append(int(model(batch)[0, -1].argmax()))
            generations.append({'prompt':prompt, 'text':tokenizer.decodificar(generated)})
    report = {'device':device,'checkpoint':str(path),'step':saved['step'],'test_article':article['title'],'test_revision':article['revision_id'],'window_count':len(scores),'test_loss_mean':sum(scores)/len(scores),'test_window_losses':scores,'unknown_fraction':ids.count(3)/len(ids),'generation_method':'greedy, 32 tokens','generations':generations,'warning':'Geração exploratória; teste de intenções e fidelidade não está implementado neste experimento.'}
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    principal()
