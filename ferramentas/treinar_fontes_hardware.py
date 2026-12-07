"""Continua o pré-treino local com material técnico rastreável, em caráter experimental."""
import argparse
import hashlib
import json
import random
import re
import sys
import unicodedata
import zipfile
from collections import Counter
from array import array
from datetime import datetime
from pathlib import Path

import torch
import pyarrow.parquet as pq
from torch.nn import functional as F

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nucleo.modelo import TransformerCausal, herdar_pesos
from nucleo.tokenizador import TokenizadorBPE

TECHFUEL = 'https://huggingface.co/datasets/iBlessi/pc-builder-parts-2026'
IFRN = 'https://jp-guimaraes.github.io/livro-organizacao-e-manutencao-de-computadores/'
BOOKS = 'https://huggingface.co/datasets/dataseek/ptbr-books-publicos'
FIELD_LABELS = {
    'cores': 'núcleos', 'threads': 'threads', 'socket': 'soquete', 'ram_type': 'memória',
    'vram_gb': 'VRAM em GB', 'chipset': 'chipset', 'ram_slots': 'slots de RAM',
    'form_factor': 'formato', 'capacity_gb': 'capacidade em GB', 'interface': 'interface',
    'wattage_w': 'potência nominal em watts',
}


def carregar_documentos():
    """Separa capítulos inteiros e mantém o catálogo como fonte secundária."""
    book = ROOT / 'artefatos/ifrn_hardware.zip'
    parts = ROOT / 'artefatos/techfuel_parts.json'
    docs = {'train': [], 'validation': [], 'test': []}
    with zipfile.ZipFile(book) as archive:
        for name in sorted(archive.namelist()):
            if not re.search(r'/capitulos/livro/\d{2}_[^/]+\.md$', name):
                continue
            file = Path(name).name
            split = 'validation' if file.startswith('05_') else 'test' if file.startswith('09_') else 'train'
            chapter = archive.read(name).decode('utf-8')
            # Remove destinos de links, imagens e marcação. Mantém o texto do autor.
            chapter = re.sub(r'!?\[([^\]]*)\]\([^\n)]*\)', r'\1', chapter)
            chapter = re.sub(r'https?://\S+|<!--.*?-->', '', chapter, flags=re.DOTALL)
            docs[split].append((file, chapter))

    catalog = json.loads(parts.read_text(encoding='utf-8-sig'))
    rows = []
    for kind in ('cpu', 'gpu', 'motherboard', 'ram', 'storage', 'psu', 'case'):
        for entry in catalog[kind]:
            fields = {key: entry[key] for key in FIELD_LABELS if isinstance(entry.get(key), (int, float, str))}
            rows.append({'kind': kind, 'id': entry['id'], 'model': entry['model'],
                         'source': entry.get('source'), 'fields': fields})
    # A leitura deste conjunto ensina formato e vocabulário, sem importar preços, FPS ou medidas de variantes.
    statements = []
    for row in rows:
        facts = '; '.join(f'{FIELD_LABELS[key]}: {value}' for key, value in row['fields'].items())
        if facts and str(row['source']).startswith('https://'):
            statements.append(f'{row["model"]}. {facts}.')
    docs['train'].append(('techfuel_fields', '\n'.join(statements)))
    provenance = {'sources': [
        {'publisher': 'João Paulo Ferreira Guimarães', 'url': IFRN, 'license': 'CC BY-NC-SA 4.0'},
        {'publisher': 'TechFuel HQ', 'url': TECHFUEL, 'license': 'CC BY 4.0', 'version': '2.3.0',
         'revision': '3daf3d0d6d0bb90c54f94364980d2115a894aea9', 'records': len(rows),
         'training_records': len(statements)},
    ], 'sha256': {file.name: hashlib.sha256(file.read_bytes()).hexdigest() for file in (book, parts)}}
    return docs, rows, provenance


def carregar_literatura():
    """Lê em lotes e agrupa fragmentos pelo arquivo da obra ou por texto idêntico."""
    archive = ROOT / 'artefatos/ptbr_books_publicos.parquet'
    books = {'train': [], 'validation': [], 'test': []}
    seen = set()
    per_file = {}
    contact = re.compile(r'https?://\S+|[\w.+-]+@[\w.-]+\.[a-z]{2,}', re.I)
    for batch in pq.ParquetFile(archive).iter_batches(
        batch_size=256, columns=['filename', 'book_type', 'text']
    ):
        for row in batch.to_pylist():
            filename = row['filename']
            if row['book_type'] not in ('bv', 'bn', 'ua') or not filename or not row['text']:
                continue
            if per_file.get(filename, 0) >= 16:
                continue
            text = unicodedata.normalize('NFC', row['text'])
            text = ' '.join(contact.sub(' ', text).split())[:14000].rsplit(' ', 1)[0]
            if len(text) < 1000 or sum(char.isalpha() for char in text) / len(text) < 0.65:
                continue
            key = hashlib.sha256(text.casefold().encode()).digest()
            if key in seen:
                continue
            seen.add(key)
            group = int(hashlib.sha256(filename.encode()).hexdigest()[:8], 16) % 100
            split = 'train' if group < 88 else 'validation' if group < 94 else 'test'
            books[split].append((filename, text))
            per_file[filename] = per_file.get(filename, 0) + 1
    if any(not records for records in books.values()):
        raise SystemExit('Partição literária vazia.')
    source = {'url': BOOKS, 'revision': '433f79a19c1304eb8155bb9331bf725f9f109c17',
              'declared_license': 'CC0-1.0', 'filters': 'categorias bv/bn/ua, NFC, limite de 16 trechos por arquivo',
              'unique_filenames': len(per_file)}
    with archive.open('rb') as handle:
        source['sha256'] = hashlib.file_digest(handle, 'sha256').hexdigest()
    return books, source


def principal():
    """Mede o checkpoint inicial, treina na GPU e avalia a melhor versão."""
    parser = argparse.ArgumentParser()
    parser.add_argument('--steps', type=int, default=1200)
    parser.add_argument('--books', action='store_true', help='Inclui a base literária em português.')
    parser.add_argument('--base', type=Path, help='Checkpoint local para continuar o pré-treino.')
    parser.add_argument('--expand-vocab', action='store_true', help='Adiciona caracteres frequentes do treino e ignora alvos desconhecidos.')
    parser.add_argument('--ff-dim', type=int, help='Amplia a camada interna de cada bloco.')
    parser.add_argument('--layers', type=int, help='Acrescenta blocos causais a partir do checkpoint.')
    args = parser.parse_args()
    if args.steps < 100 or not torch.cuda.is_available():
        raise SystemExit('Use pelo menos 100 passos e uma instalação com CUDA.')
    random.seed(81)
    torch.manual_seed(81)
    device = 'cuda'
    base = args.base or ROOT / 'artefatos/runs/corpus_20261205_230733/best.pt'
    saved = torch.load(base, map_location=device, weights_only=True)
    config = dict(saved['config'])
    if args.ff_dim is not None:
        if not (config.get('ff_dim') or config['dim'] * 4) <= args.ff_dim <= 8192:
            parser.error('--ff-dim deve ampliar a camada e ficar até 8192.')
        config['ff_dim'] = args.ff_dim
    if args.layers is not None:
        if not config['layers'] <= args.layers <= 16:
            parser.error('--layers deve preservar os blocos e ficar até 16.')
        config['layers'] = args.layers
    tokenizer = TokenizadorBPE(saved['tokenizer']['vocab'], [tuple(pair) for pair in saved['tokenizer']['merges']])
    size = saved['config']['context']
    docs, rows, provenance = carregar_documentos()
    books = None
    if args.books:
        books, book_source = carregar_literatura()
        provenance['sources'].append(book_source)
    original_size = len(tokenizer.vocab)
    if args.expand_vocab:
        counts = Counter()
        for _, text in docs['train'] + (books['train'] if books else []):
            counts.update(unicodedata.normalize('NFC', text).lower())
        for char, count in sorted(counts.items()):
            if count >= 80 and not char.isspace() and char not in tokenizer.vocab:
                tokenizer.vocab[char] = len(tokenizer.vocab)

    model = TransformerCausal(len(tokenizer.vocab), **config).to(device)
    herdar_pesos(model, saved['model'])
    initial_state = {name: tensor.detach().cpu().clone() for name, tensor in model.state_dict().items()}
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.00025)
    tokens = {split: [tokenizer.codificar(unicodedata.normalize('NFC', text)) for _, text in items]
              for split, items in docs.items()}
    train = [sequence for sequence in tokens['train'] if len(sequence) > size]
    # O vocabulário local cabe em uint16. Guardar IDs em arrays evita milhões de objetos Python.
    token_type = 'H' if len(tokenizer.vocab) <= 65536 else 'I'
    literature = ({split: [array(token_type, tokenizer.codificar(text)) for _, text in records]
                   for split, records in books.items()} if books else None)
    run = ROOT / 'artefatos/runs' / datetime.now().strftime('hardware_sources_%Y%m%d_%H%M%S')
    run.mkdir(parents=True)
    (run / 'catalog_candidates.json').write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding='utf-8')

    def loss(batch):
        ids = torch.tensor([list(window) for window in batch], device=device)
        logits = model(ids[:, :-1])
        ignore = tokenizer.vocab['<unk>'] if args.expand_vocab else -100
        return F.cross_entropy(logits.flatten(0, 1), ids[:, 1:].flatten(), ignore_index=ignore)

    @torch.inference_mode()
    def measure(split, dataset=tokens):
        model.eval()
        # Obras reservadas podem ter comprimentos bem diferentes.
        sequences = [seq for seq in dataset[split] if len(seq) > size]
        if dataset is tokens:
            seq = sequences[0]
            offsets = [i * (len(seq) - size - 1) // 15 for i in range(16)]
            windows = [seq[offset:offset + size + 1] for offset in offsets]
        else:
            chosen = random.Random(99).sample(sequences, min(32, len(sequences)))
            windows = [seq[(len(seq) - size) // 2: (len(seq) - size) // 2 + size + 1] for seq in chosen]
        return loss(windows).item()

    initial = {split: measure(split) for split in ('validation', 'test')}
    literary_initial = {split: measure(split, literature) for split in ('validation', 'test')} if literature else None
    best = initial['validation'] if not literature else (initial['validation'] + literary_initial['validation']) / 2
    best_step = 0
    history = []
    for step in range(1, args.steps + 1):
        model.train()
        batch = []
        chosen = random.choices(train, weights=[len(seq) for seq in train], k=2 if literature else 8)
        if literature:
            chosen += random.sample(literature['train'], 6)
        for seq in chosen:
            offset = random.randrange(len(seq) - size)
            batch.append(seq[offset:offset + size + 1])
        optimizer.zero_grad(set_to_none=True)
        result = loss(batch)
        result.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()
        if step % 100 == 0:
            pontuar = measure('validation')
            entry = {'step': step, 'validation_loss': pontuar}
            history.append(entry)
            if literature:
                entry['literary_validation_loss'] = measure('validation', literature)
                pontuar = (pontuar + entry['literary_validation_loss']) / 2
            print(json.dumps(entry), flush=True)
            if pontuar < best:
                best, best_step = pontuar, step
                torch.save({'model': model.state_dict(), 'tokenizer': {'vocab': tokenizer.vocab, 'merges': tokenizer.merges},
                            'config': config, 'step': step, 'provenance': provenance}, run / 'best.pt')
    if best_step:
        selected = torch.load(run / 'best.pt', map_location=device, weights_only=True)
        model.load_state_dict(selected['model'])
    else:
        model.load_state_dict(initial_state)
    test = measure('test')
    generations = []
    with torch.inference_mode():
        for prompt in ('A memória RAM', 'O processador', 'O gabinete deve'):
            ids = tokenizer.codificar(prompt)
            start = len(ids)
            for _ in range(32):
                scores = model(torch.tensor([ids[-size:]], device=device))[0, -1].clone()
                if args.expand_vocab:
                    scores[[0, 1, 3]] = -torch.inf
                ids.append(int(scores.argmax()))
            generations.append({'prompt': prompt, 'completion': tokenizer.decodificar(ids[start:])})
    report = {'provenance': provenance, 'device': device, 'initial_loss': initial, 'base': str(base),
              'selected_step': best_step, 'validation_loss': measure('validation'), 'test_loss': test,
              'model_config': config, 'parameters': sum(p.numel() for p in model.parameters()),
              'documents': {split: [name for name, _ in items] for split, items in docs.items()},
              'tokens': {split: sum(map(len, sequences)) for split, sequences in tokens.items()},
              'history': history, 'generations': generations, 'vocab_before': original_size,
              'vocab_after': len(tokenizer.vocab), 'unknown_targets_ignored': args.expand_vocab,
              'scope': 'Pré-treino experimental. Capítulos do mesmo livro não constituem avaliação de generalização entre fontes ou de conversa.'}
    if literature:
        report['literature'] = {'initial_loss': literary_initial,
                                'final_loss': {split: measure(split, literature) for split in ('validation', 'test')},
                                'tokens': {split: sum(map(len, records)) for split, records in literature.items()},
                                'filenames': {split: sorted({file for file, _ in records}) for split, records in books.items()},
                                'document_counts': {split: len(records) for split, records in books.items()}}
    (run / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(run, flush=True)


if __name__ == '__main__':
    principal()
