# Векторные индексы (занятие 6): точный поиск FAISS и Qdrant Local с фильтрами по метаданным.
import numpy as np

PAYLOAD_FIELDS = ("chunk_id", "doc_id", "text", "source", "title", "section", "entity_id", "entity_type", "url",
                  "updated_at", "patch_version", "strategy")


class FaissIndex:
    def __init__(self, embeddings):
        import faiss

        # векторы нормированы, поэтому inner product = косинус
        self.index = faiss.IndexFlatIP(embeddings.shape[1])
        self.index.add(np.ascontiguousarray(embeddings, dtype="float32"))

    def search(self, query_vec, k):
        scores, idx = self.index.search(np.ascontiguousarray(query_vec[None, :], dtype="float32"), k)
        keep = idx[0] >= 0
        return idx[0][keep], scores[0][keep]


def make_filter(filters):
    # {"entity_type": ["quest", "item"], "source": "metaforge"}: И между полями, ИЛИ внутри поля
    if not filters:
        return None
    from qdrant_client import models

    must = []
    for key, value in filters.items():
        values = value if isinstance(value, (list, tuple, set)) else [value]
        must.append(models.FieldCondition(key=key, match=models.MatchAny(any=list(values))))
    return models.Filter(must=must)


class QdrantStore:
    def __init__(self, path=None, collection="arc_chunks"):
        from qdrant_client import QdrantClient

        self.client = QdrantClient(path=path) if path else QdrantClient(":memory:")
        self.collection = collection

    def rebuild(self, chunks, embeddings, batch=512):
        from qdrant_client import models

        if self.client.collection_exists(self.collection):
            self.client.delete_collection(self.collection)
        self.client.create_collection(self.collection, vectors_config=models.VectorParams(
            size=int(embeddings.shape[1]), distance=models.Distance.COSINE))
        for field in ("entity_type", "source", "entity_id", "doc_id"):
            self.client.create_payload_index(self.collection, field, models.PayloadSchemaType.KEYWORD)
        for s in range(0, len(chunks), batch):
            points = [models.PointStruct(id=s + i, vector=embeddings[s + i].tolist(),
                                         payload={k: c.get(k) for k in PAYLOAD_FIELDS})
                      for i, c in enumerate(chunks[s:s + batch])]
            self.client.upsert(self.collection, points=points, wait=True)
        return self.count()

    def count(self):
        return self.client.count(self.collection, exact=True).count

    def search(self, query_vec, k, filters=None, score_threshold=None):
        res = self.client.query_points(self.collection, query=query_vec.tolist(), limit=k,
                                       query_filter=make_filter(filters), score_threshold=score_threshold,
                                       with_payload=True).points
        return [{**p.payload, "score": float(p.score), "point_id": p.id} for p in res]
