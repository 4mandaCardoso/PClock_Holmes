import heapq
import math
import re
from collections import Counter, defaultdict


def extrair_termos(text):
    return re.findall(r"[\wÀ-ÿ-]+", text.lower())


class BM25:
    def __init__(self, docs, k1=1.5, b=0.75):
        """Indexa os termos e calcula uma vez a contribuição de cada documento."""
        self.docs = list(docs)
        tokens = [extrair_termos(doc["text"] + " " + doc.get("title", "")) for doc in self.docs]
        average = sum(map(len, tokens)) / max(1, len(tokens))
        frequencies = Counter(term for doc in tokens for term in set(doc))
        idf = {
            term: math.log(1 + (len(tokens) - count + 0.5) / (count + 0.5))
            for term, count in frequencies.items()
        }
        self.index = defaultdict(list)
        for doc_id, doc in enumerate(tokens):
            if not doc:
                continue
            normalization = k1 * (1 - b + b * len(doc) / average)
            for term, count in Counter(doc).items():
                weight = idf[term] * count * (k1 + 1) / (count + normalization)
                self.index[term].append((doc_id, weight))

    def recuperar(self, query, product_id=None, limit=3):
        """Visita apenas trechos com termos em comum e mantém o desempate original."""
        scores = defaultdict(float)
        for term in extrair_termos(query):
            for doc_id, weight in self.index.get(term, ()):
                if not product_id or self.docs[doc_id].get("product_id") == product_id:
                    scores[doc_id] += weight
        ranked = heapq.nlargest(limit, scores, key=lambda doc_id: (scores[doc_id], -doc_id))
        return [self.docs[doc_id] | {"score": round(scores[doc_id], 3)} for doc_id in ranked]
