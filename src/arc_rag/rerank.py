# Реранкинг (занятие 8): cross-encoder оценивает пары (вопрос, чанк) и переставляет кандидатов.
from functools import lru_cache

RERANKERS = {
    "msmarco-en": "cross-encoder/ms-marco-MiniLM-L-6-v2",           # английский, 22M параметров
    "mmarco-multi": "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1",    # мультиязычный, из примера занятия
}


@lru_cache(maxsize=2)
def load_reranker(model_name):
    from sentence_transformers import CrossEncoder

    from .embeddings import device

    return CrossEncoder(model_name, device=device(), max_length=256)


class Reranker:
    def __init__(self, model="msmarco-en", batch_size=32):
        self.model_name = RERANKERS.get(model, model)
        self.batch_size = batch_size

    def scores(self, question, texts):
        if not texts:
            return []
        model = load_reranker(self.model_name)
        return model.predict([(question, t) for t in texts], batch_size=self.batch_size,
                             show_progress_bar=False).tolist()

    def rerank(self, question, candidates, final_k=None):
        scores = self.scores(question, [c["text"] for c in candidates])
        out = [{**c, "old_rank": c.get("rank", i), "retrieval_score": c.get("score"), "reranker_score": float(s)}
               for i, (c, s) in enumerate(zip(candidates, scores), start=1)]
        out.sort(key=lambda c: -c["reranker_score"])
        for r, c in enumerate(out, start=1):
            c["rank"] = r
        return out[:final_k] if final_k else out
