"""Treina um reordenador de evidências e mede seu efeito na geração livre."""
import argparse
import json
import math
import random
import sys
from datetime import datetime
from pathlib import Path

import torch
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nucleo.agente import CAMPOS_DO_CATALOGO, normalizar_texto
from nucleo.catalogo import carregar_catalogo
from nucleo.diagnostico import ERRORS
from nucleo.modelo import TransformerCausal
from nucleo.busca import BM25
from nucleo.tokenizador import TokenizadorBPE
from avaliar_dialogo import gerar_texto


def ler_pares_humanos():
    """Separa autores de treino e teste conforme a preparação existente do Aya."""
    path = ROOT / 'dados/aya_pt_human/pairs.jsonl'
    with path.open(encoding='utf-8') as source:
        rows = [json.loads(line) for line in source if line.strip()]
    if any(row['origin'] != 'human_aya_pt_original' for row in rows):
        raise ValueError('Origem inesperada no corpus.')
    return [row for row in rows if row['split'] == 'train'], [row for row in rows if row['split'] == 'test']


class OrdenadorTreinado:
    """Aprende os pesos de similaridade léxica e de caracteres, com negativos difíceis."""

    def __init__(self, training):
        self.word = TfidfVectorizer(ngram_range=(1, 2), strip_accents='unicode', min_df=2)
        self.char = TfidfVectorizer(analyzer='char_wb', ngram_range=(3, 5), min_df=3, max_features=30000)
        texts = [normalizar_texto(row[key]) for row in training for key in ('prompt', 'response')]
        for vectorizer in (self.word, self.char):
            vectorizer.fit(texts)
        self.classifier = LogisticRegression(max_iter=300, class_weight='balanced', random_state=61)
        self.pairwise = LogisticRegression(max_iter=300, fit_intercept=False, random_state=61)

    def extrair_caracteristicas(self, query, candidates):
        """Usa texto e termos em comum, sem consumir índice ou rótulo do candidato."""
        query = normalizar_texto(query)
        candidates = [normalizar_texto(text) for text in candidates]
        query_terms = set(query.split())
        stats = [[len(query_terms & set(text.split())) / max(1, len(query_terms)),
                  math.log1p(len(text))] for text in candidates]
        for vectorizer in (self.word, self.char):
            scores = (vectorizer.transform(candidates) @ vectorizer.transform([query]).T).toarray().ravel()
            for row, value in zip(stats, scores):
                row.append(float(value))
        return stats

    @staticmethod
    def pontuacoes_lexicais(query, candidates):
        index = BM25([{'text': value, 'id': i} for i, value in enumerate(candidates)])
        scores = {row['id']: row['score'] for row in index.recuperar(query, limit=len(candidates))}
        return [math.log1p(scores.get(i, 0)) for i in range(len(candidates))]

    def ajustar(self, training):
        extrair_caracteristicas, labels, differences, pair_labels = [], [], [], []
        for query, candidates, correct in montar_exemplos(training, limit=1400):
            matrix = self.extrair_caracteristicas(query, candidates)
            extrair_caracteristicas.extend(matrix)
            labels.extend(index == correct for index in range(len(candidates)))
            augmented = [row + [pontuar] for row, pontuar in zip(matrix, self.pontuacoes_lexicais(query, candidates))]
            for index, row in enumerate(augmented):
                if index != correct:
                    delta = [truth - distractor for truth, distractor in zip(augmented[correct], row)]
                    differences.extend([delta, [-feature for feature in delta]])
                    pair_labels.extend([True, False])
        self.classifier.fit(extrair_caracteristicas, labels)
        self.pairwise.fit(differences, pair_labels)

    def ordenar(self, query, candidates, pairwise=False):
        matrix = self.extrair_caracteristicas(query, candidates)
        if pairwise:
            matrix = [row + [pontuar] for row, pontuar in zip(matrix, self.pontuacoes_lexicais(query, candidates))]
            ranking = self.pairwise.decision_function(matrix)
        else:
            ranking = self.classifier.predict_proba(matrix)[:, 1]
        return sorted(range(len(candidates)), key=lambda index: (-ranking[index], index))


def montar_exemplos(rows, limit):
    """Usa a resposta humana vinculada e sete distratores, incluindo respostas lexicalmente próximas."""
    bank = [row['response'] for row in rows]
    index = BM25([{'text': text, 'id': i} for i, text in enumerate(bank)])
    rng = random.Random(61)
    for target in rng.sample(range(len(rows)), min(limit, len(rows))):
        query = rows[target]['prompt']
        negatives = [doc['id'] for doc in index.recuperar(query, limit=10)
                     if normalizar_texto(doc['text']) != normalizar_texto(bank[target])][:4]
        while len(negatives) < 7:
            candidato = rng.randrange(len(bank))
            if candidato not in negatives and normalizar_texto(bank[candidato]) != normalizar_texto(bank[target]):
                negatives.append(candidato)
        candidates = [target, *negatives]
        rng.shuffle(candidates)
        yield query, [bank[i] for i in candidates], candidates.index(target)


def avaliar_recuperacao(ranker, test):
    counts = {'bm25': [], 'learned': [], 'pairwise': []}
    for query, candidates, correct in montar_exemplos(test, limit=240):
        lexical = BM25([{'text': text, 'id': i} for i, text in enumerate(candidates)])
        order = [row['id'] for row in lexical.recuperar(query, limit=len(candidates))]
        order += [i for i in range(len(candidates)) if i not in order]
        counts['bm25'].append(order.index(correct) + 1)
        counts['learned'].append(ranker.ordenar(query, candidates).index(correct) + 1)
        counts['pairwise'].append(ranker.ordenar(query, candidates, pairwise=True).index(correct) + 1)
    return {method: {'cases': len(ranks), 'top1': sum(ordenar == 1 for ordenar in ranks),
                     'mrr': sum(1 / ordenar for ordenar in ranks) / len(ranks)}
            for method, ranks in counts.items()}


def evidencias_de_hardware():
    """Usa fatos de fichas verificadas e guias oficiais na condição experimental."""
    rows = []
    for item in carregar_catalogo():
        if item.get('verification') != 'verified' or not item.get('source_url'):
            continue
        facts = [f'{label}: {item[key]} {unit}'.strip()
                 for key, (_, label, unit) in CAMPOS_DO_CATALOGO.items() if item.get(key) is not None]
        if facts:
            rows.append({'text': f'{item["model"]} {item["variant"]}: ' + '; '.join(facts),
                         'identifiers': [item['model'], item['variant']],
                         'source': item['source_url']})
    rows.extend({'text': code + ': ' + text, 'identifiers': [code], 'source': source}
                for code, (text, source) in ERRORS.items())
    return rows


@torch.inference_mode()
def avaliar_geracao(path, ranker):
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    saved = torch.load(path, map_location=device, weights_only=True)
    tokenizer = TokenizadorBPE(saved['tokenizer']['vocab'], [tuple(pair) for pair in saved['tokenizer']['merges']])
    model = TransformerCausal(len(tokenizer.vocab), **saved['config']).to(device)
    model.load_state_dict(saved['model'])
    model.eval()
    context = saved['config']['context']
    evidence = evidencias_de_hardware()
    cases = (
        ('Qual é a SRAM do Arduino UNO R3?', ('2 kb', 'arduino')),
        ('Qual chip vem no iPhone 16?', ('a18',)),
        ('Qual o clock do ESP32-S3?', ('240 mhz',)),
        ('O que significa o erro WHEA_UNCORRECTABLE_ERROR?', ('erro de hardware',)),
        ('Quanto armazenamento existe no Xbox Series S?', ('512 gb', '1 tb')),
        ('Pico 2 W tem Bluetooth?', ('bluetooth 5 2',)),
    )
    output = []
    for question, required in cases:
        passages = [row['text'] for row in evidence]
        index = ranker.ordenar(question, passages, pairwise=True)[0]
        chosen = evidence[index]
        pontuacoes_lexicais = ranker.pontuacoes_lexicais(question, passages)
        lexical = evidence[max(range(len(evidence)), key=pontuacoes_lexicais.__getitem__)]
        # Um identificador explícito prevalece sobre termos genéricos de outras fichas.
        query = f' {normalizar_texto(question)} '
        identity_lengths = [
            max((len(name) for identifier in row['identifiers']
                 if (name := normalizar_texto(identifier)) and f' {name} ' in query), default=0)
            for row in evidence
        ]
        matched = evidence[max(range(len(evidence)), key=lambda i: (identity_lengths[i], pontuacoes_lexicais[i]))]
        prompt = f'Pergunta: {question} Resposta:'
        cold = gerar_texto(model, tokenizer, prompt, context, device, block_repeats=True)
        warm = gerar_texto(model, tokenizer, 'Evidência: ' + chosen['text'] + ' ' + prompt,
                        context, device, block_repeats=True)
        lexical_answer = gerar_texto(model, tokenizer, 'Evidência: ' + lexical['text'] + ' ' + prompt,
                                  context, device, block_repeats=True) if lexical != chosen else warm
        answers_by_evidence = {chosen['text']: warm, lexical['text']: lexical_answer}
        matched_answer = answers_by_evidence.get(matched['text'])
        if matched_answer is None:
            matched_answer = gerar_texto(model, tokenizer, 'Evidência: ' + matched['text'] + ' ' + prompt,
                                      context, device, block_repeats=True)
        output.append({'question': question, 'required': required, 'evidence': chosen, 'bm25_evidence': lexical,
                       'identifier_evidence': matched, 'identifier_conditioned': matched_answer,
                       'plain': cold, 'conditioned': warm,
                       'bm25_conditioned': lexical_answer,
                       'plain_required_met': all(term in normalizar_texto(cold) for term in required),
                       'bm25_required_met': all(term in normalizar_texto(lexical_answer) for term in required),
                       'identifier_required_met': all(term in normalizar_texto(matched_answer) for term in required),
                       'conditioned_required_met': all(term in normalizar_texto(warm) for term in required)})
    return output


def principal():
    parser = argparse.ArgumentParser()
    parser.add_argument('checkpoint', nargs='?', type=Path)
    args = parser.parse_args()
    training, test = ler_pares_humanos()
    ranker = OrdenadorTreinado(training)
    ranker.ajustar(training)
    report = {'retrieval': avaliar_recuperacao(ranker, test),
              'checkpoint': str(args.checkpoint) if args.checkpoint else None,
              'scope': 'Reordenação em português geral com oito candidatos. A geração mede requisitos mínimos e requer revisão humana.'}
    if args.checkpoint:
        report['generation'] = avaliar_geracao(args.checkpoint, ranker)
    output = ROOT / 'artefatos' / f'learned_evidence_{datetime.now():%Y%m%d_%H%M%S}.json'
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(output)
    print(json.dumps(report['retrieval'], ensure_ascii=False))


if __name__ == '__main__':
    principal()
