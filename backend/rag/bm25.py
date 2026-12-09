"""Okapi BM25, self-contained.

~50 lines beats a dependency at this scale, and keeps the tokenizer under our
control -- scheme names, acronyms (PMKISAN, NSMNY) and transliterations
(Chhatravritti) are exactly where lexical match must not be at the mercy of
someone else's defaults. Rebuilt from stored text at load time: tokenising
3.4k docs costs well under a second, so nothing binary is persisted.
"""

import math
import re
from collections import Counter

_TOKEN = re.compile(r"[a-z0-9]+")

K1 = 1.5
B = 0.75


def tokenize(text: str):
    return _TOKEN.findall(text.lower())


class BM25:
    def __init__(self, texts):
        self.doc_tokens = [tokenize(t) for t in texts]
        self.doc_len = [len(t) for t in self.doc_tokens]
        self.avg_len = (sum(self.doc_len) / len(self.doc_len)) if self.doc_len else 0.0
        self.doc_freqs = [Counter(t) for t in self.doc_tokens]
        df = Counter()
        for tokens in self.doc_tokens:
            df.update(set(tokens))
        n = len(self.doc_tokens)
        # BM25+-style floor keeps rare-term idf sane on a small corpus.
        self.idf = {
            term: math.log(1 + (n - f + 0.5) / (f + 0.5)) for term, f in df.items()
        }

    def scores(self, query: str, mask=None):
        """Score every document; `mask` (bool per doc) excludes candidates."""
        out = [0.0] * len(self.doc_tokens)
        for term in tokenize(query):
            idf = self.idf.get(term)
            if idf is None:
                continue
            for i, freqs in enumerate(self.doc_freqs):
                if mask is not None and not mask[i]:
                    continue
                tf = freqs.get(term)
                if not tf:
                    continue
                norm = tf * (K1 + 1) / (tf + K1 * (1 - B + B * self.doc_len[i] / self.avg_len))
                out[i] += idf * norm
        return out

    def top(self, query: str, k: int, mask=None):
        scored = self.scores(query, mask)
        order = sorted(range(len(scored)), key=lambda i: -scored[i])
        return [(i, scored[i]) for i in order[:k] if scored[i] > 0]
