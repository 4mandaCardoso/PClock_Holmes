import json, re
from collections import Counter


class TokenizadorBPE:
    """BPE pequeno, treinado somente com o split de treino."""

    def __init__(self, vocab=None, merges=None):
        self.vocab = vocab or {"<pad>": 0, "<bos>": 1, "<eos>": 2, "<unk>": 3}
        self.merges = merges or []
        self._merge_ranks = {pair: rank for rank, pair in enumerate(self.merges)}
        self._source_ids = {symbol.casefold(): index for symbol, index in self.vocab.items()
                            if symbol.startswith(('https://', 'http://')) and symbol.endswith('</w>')}
        self._control_ids = {symbol.removesuffix('</w>'): index for symbol, index in self.vocab.items()
                             if re.fullmatch(r'(?:zref\d+|zaction_[a-z_]+)</w>', symbol)}
        # O cache é local a esta instância e evita repetir todas as fusões para a mesma palavra.
        self._encoded_words = {}

    @staticmethod
    def separar_palavras(text):
        return re.findall(r"\S+", text.lower())

    def treinar(self, texts, target_size=512):
        self._encoded_words.clear()
        word_counts = Counter(
            " ".join(list(w)) + " </w>" for t in texts for w in self.separar_palavras(t)
        )
        symbols = {s for word in word_counts for s in word.split()}
        while len(symbols) < target_size:
            pairs = Counter()
            for word, count in word_counts.items():
                seq = word.split()
                for i in range(len(seq) - 1):
                    pairs[(seq[i], seq[i + 1])] += count
            if not pairs:
                break
            (a, b), n = pairs.most_common(1)[0]
            if n < 2:
                break
            merged = a + b
            self.merges.append((a, b))
            symbols.add(merged)
            updated = Counter()
            for word, count in word_counts.items():
                updated[" ".join(self._fundir(word.split(), a, b))] += count
            word_counts = updated
        for sym in sorted(symbols):
            if sym not in self.vocab:
                self.vocab[sym] = len(self.vocab)
        self._merge_ranks = {pair: rank for rank, pair in enumerate(self.merges)}
        return self

    @staticmethod
    def _fundir(seq, a, b):
        out = []
        i = 0
        while i < len(seq):
            if i + 1 < len(seq) and seq[i] == a and seq[i + 1] == b:
                out.append(a + b)
                i += 2
            else:
                out.append(seq[i])
                i += 1
        return out

    def codificar(self, text):
        ids = []
        if self._control_ids:
            # A referência continua inteira mesmo no fim da frase.
            text = re.sub(r'\b(zref\d+|zaction_[a-z_]+)\b', r' \1 ', text, flags=re.IGNORECASE)
        for word in self.separar_palavras(text):
            if word in self._control_ids:
                ids.append(self._control_ids[word])
                continue
            # Uma URL cadastrada no treino pode ser emitida inteira pelo gerador.
            source = (self._source_ids.get(word + '</w>', self.vocab.get(word + '</w>'))
                      if word.startswith(('https://', 'http://')) else None)
            if source is not None:
                ids.append(source)
                continue
            if word not in self._encoded_words:
                seq = list(word) + ["</w>"]
                # Aplica só regras presentes na palavra, na mesma ordem do treino.
                last_rank = -1
                while len(seq) > 1:
                    rank = len(self.merges)
                    for pair in zip(seq, seq[1:]):
                        candidato = self._merge_ranks.get(pair, -1)
                        if last_rank < candidato < rank:
                            rank = candidato
                    if rank == len(self.merges):
                        break
                    seq = self._fundir(seq, *self.merges[rank])
                    last_rank = rank
                self._encoded_words[word] = tuple(self.vocab.get(s, 3) for s in seq)
            ids.extend(self._encoded_words[word])
        return ids or [3]

    def decodificar(self, ids):
        rev = {v: k for k, v in self.vocab.items()}
        return "".join(rev.get(i, "?") for i in ids).replace("</w>", " ").strip()

    def salvar(self, path):
        open(path, "w", encoding="utf-8").write(
            json.dumps({"vocab": self.vocab, "merges": self.merges}, ensure_ascii=False)
        )

    @classmethod
    def carregar(cls, path):
        d = json.load(open(path, encoding="utf-8"))
        return cls(d["vocab"], [tuple(x) for x in d["merges"]])
