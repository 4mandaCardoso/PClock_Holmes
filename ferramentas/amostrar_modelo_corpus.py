"""Amostra curta de geração do checkpoint técnico, sem uso no chat."""
import json
import sys
from pathlib import Path

import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nucleo.modelo import TransformerCausal
from nucleo.tokenizador import TokenizadorBPE


def principal():
    path = ROOT / 'artefatos' / 'corpus_pretrain_experimental.pt'
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    data = torch.load(path, map_location=device, weights_only=True)
    tokenizer = TokenizadorBPE(data['tokenizer']['vocab'], [tuple(x) for x in data['tokenizer']['merges']])
    model = TransformerCausal(len(tokenizer.vocab), **data['config']).to(device)
    model.load_state_dict(data['model'])
    model.eval()
    prompt = 'A memória RAM'
    ids = tokenizer.codificar(prompt)
    with torch.no_grad():
        for _ in range(24):
            input_ids = torch.tensor([ids[-data['config']['context']:]], device=device)
            logits = model(input_ids)[0, -1]
            ids.append(int(logits.argmax()))
    result = {'prompt':prompt, 'output':tokenizer.decodificar(ids), 'device':device, 'method':'argmax, 24 tokens', 'warning':'Amostra exploratória, não é resposta validada nem usada no chat.'}
    (ROOT / 'artefatos' / 'corpus_generation_sample.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__ == '__main__':
    principal()
