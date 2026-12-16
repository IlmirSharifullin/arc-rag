# Лексический поиск (занятие 7): BM25 по токенам или леммам и слияние списков через RRF.
import re
import unicodedata
from functools import lru_cache

import numpy as np

EDGE_PUNCTUATION = '.,:;!?()[]{}"«»“”\'’>|*#-/'
# в вопросах много служебных слов, без них BM25 работает заметно лучше
STOPWORDS = set("""a an the of to in on at for from by with and or is are was were be been do does did i me my we you
your it its this that these those what which who whom how where when why can could should would will there their
they them he she his her as if so not no yes into about than then also just get got have has had need needs any
some""".split())


def normalize(text):
    return unicodedata.normalize("NFKC", text).casefold().replace("’", "'")


def tokenize(text, drop_stopwords=True):
    # числа и коды вроде 2.3.0, 13/s, mk1 остаются одним токеном
    tokens = []
    for part in normalize(text).split():
        part = part.strip(EDGE_PUNCTUATION)
        if part.endswith("'s"):
            part = part[:-2]
        for tok in re.split(r"[^\w.%/]+", part):
            tok = tok.strip(EDGE_PUNCTUATION)
            if tok and not (drop_stopwords and tok in STOPWORDS):
                tokens.append(tok)
    return tokens


@lru_cache(maxsize=200_000)
def lemma(token):
    import simplemma

    if not token.isalpha():
        return token  # числа и версии не трогаем
    return simplemma.lemmatize(token, lang="en").lower()


def lemmatize(text, drop_stopwords=True):
    return [lemma(t) for t in tokenize(text, drop_stopwords)]


ANALYZERS = {"tokens": tokenize, "lemmas": lemmatize}


class BM25Index:
    def __init__(self, texts, analyzer="lemmas"):
        from rank_bm25 import BM25Okapi

        self.analyzer = analyzer
        self.analyze = ANALYZERS[analyzer]
        self.bm25 = BM25Okapi([self.analyze(t) for t in texts])

    def search(self, query, k):
        q = self.analyze(query)
        if not q:
            return np.array([], dtype=int), np.array([])
        scores = self.bm25.get_scores(q)
        k = min(k, len(scores))
        top = np.argpartition(-scores, k - 1)[:k]
        top = top[np.argsort(-scores[top])]
        keep = scores[top] > 0
        return top[keep], scores[top][keep]


def reciprocal_rank_fusion(rankings, rrf_constant=60.0, weights=None):
    # rankings: {"dense": [id, ...], "bm25": [...]} -> [(id, rrf_score, {ветка: место}), ...]
    combined = {}
    for name, ids in rankings.items():
        w = (weights or {}).get(name, 1.0)
        rank = 0
        for i in dict.fromkeys(ids):  # повторы внутри одного списка не считаем
            rank += 1
            entry = combined.setdefault(i, {"score": 0.0, "ranks": {}})
            entry["score"] += w / (rrf_constant + rank)
            entry["ranks"][name] = rank
    out = sorted(combined.items(), key=lambda kv: -kv[1]["score"])
    return [(i, v["score"], v["ranks"]) for i, v in out]
