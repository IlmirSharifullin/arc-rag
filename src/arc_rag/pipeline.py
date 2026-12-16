# RAG-помощник по ARC Raiders. Итоговая версия включает всё из занятий 4–10.
import time

from .chunking import final_chunking
from .context import SYSTEM_PROMPT_V2, RelatedEntities, make_context, next_neighbor_index
from .documents import load_data_version, load_documents
from .embeddings import Embedder
from .generation import NO_ANSWER, OllamaGenerator, build_messages_basic
from .index_store import INDEX_ROOT, load_index, update_index
from .lexical import BM25Index, reciprocal_rank_fusion
from .query_transform import QueryTransformer
from .rerank import Reranker
from .vector_store import QdrantStore

CHUNK_WORDS = 60          # занятие 4: куски до 60 слов, перекрытие до 15
CHUNK_OVERLAP = 15
EMBEDDING = "bge-small-en"  # занятие 5
TOP_K = 5                 # занятие 6: 5 кусков в контекст
MIN_SCORE = 0.62          # занятие 6: если даже лучший кусок слабее — отказ
CANDIDATES = 50           # занятие 7: по 50 кандидатов от dense и BM25
RRF_CONSTANT = 60
RERANKER = "msmarco-en"   # занятие 8
MAX_NEW_TOKENS = 150
CONTEXT_BUDGET = 1000      # занятие 10: токенов Qwen на весь блок документов

INDEX_DIR = INDEX_ROOT / "final"
INDEX_SETTINGS = {"embedding": EMBEDDING, "chunk_words": CHUNK_WORDS, "chunk_overlap": CHUNK_OVERLAP}


def make_chunks(docs):
    return final_chunking(docs, CHUNK_WORDS, CHUNK_OVERLAP, skip_stubs=True)


def build_context_basic(results):
    # контекст занятия 2, с исправленными ошибками: настоящий перевод строки и источник у куска
    return "\n\n".join(f"[Источник: document={r['doc_id']}, chunk={r['chunk_id']}]\n{r['text']}" for r in results)


def passes_filters(chunk, filters):
    for field, value in filters.items():
        allowed = value if isinstance(value, (list, tuple, set)) else [value]
        if chunk.get(field) not in allowed:
            return False
    return True


class RAG:
    def __init__(self, rerank=True, expand=True, context_mode="D", prompt="v2", documents_dir=None,
                 index_dir=INDEX_DIR, generator=None):
        self.use_reranker = rerank
        self.expand = expand
        self.context_mode = context_mode
        self.context_budget = CONTEXT_BUDGET
        self.prompt = prompt
        self.documents_dir = documents_dir
        self.index_dir = index_dir
        self.generator = generator
        self.last_package = None

    def build(self):
        t = time.time()
        self.embedder = Embedder.from_key(EMBEDDING)
        self.documents = load_documents(self.documents_dir)
        self.index_stats = update_index(self.index_dir, self.documents, INDEX_SETTINGS, make_chunks, self.embedder,
                                        load_data_version(self.documents_dir))
        self.chunks, self.embeddings, self.manifest = load_index(self.index_dir)

        self.store = QdrantStore()
        self.store.rebuild(self.chunks, self.embeddings)
        self._chunk_pos = {c["chunk_id"]: i for i, c in enumerate(self.chunks)}
        self.bm25 = BM25Index([c["text"] for c in self.chunks], analyzer="lemmas")
        self.reranker = Reranker(RERANKER)
        self.build_s = round(time.time() - t, 2)
        return self

    def settings(self):
        return {"embedding": EMBEDDING, "chunk_words": CHUNK_WORDS, "chunk_overlap": CHUNK_OVERLAP,
                "candidates": CANDIDATES, "rrf_constant": RRF_CONSTANT, "top_k": TOP_K, "min_score": MIN_SCORE,
                "reranker": RERANKER if self.use_reranker else None, "query_expansion": self.expand,
                "context_mode": self.context_mode, "llm": getattr(self.get_generator(), "model_name", None),
                "prompt": self.prompt}

    def search(self, question, k, apply_threshold=True, filters=None):
        # гибрид (занятие 7): dense из Qdrant + BM25 по леммам, объединение через RRF
        q = self.embedder.encode_query(question)
        hits = self.store.search(q, CANDIDATES, filters=filters)
        dense_ids = [self._chunk_pos[h["chunk_id"]] for h in hits]
        dense_scores = {i: h["score"] for i, h in zip(dense_ids, hits)}

        bm25_ids = [int(i) for i in self.bm25.search(question, CANDIDATES)[0]]
        if filters:  # у BM25 нет фильтров Qdrant, отбрасываем лишнее сами
            bm25_ids = [i for i in bm25_ids if passes_filters(self.chunks[i], filters)]

        fused = reciprocal_rank_fusion({"dense": dense_ids, "bm25": bm25_ids}, RRF_CONSTANT)
        top1 = max(dense_scores.values()) if dense_scores else 0.0
        results = [{**self.chunks[i], "score": round(score, 5), "rank": pos, "ranks": ranks,
                    "dense_score": dense_scores.get(i), "dense_top1": top1}
                   for pos, (i, score, ranks) in enumerate(fused[:k], start=1)]

        # занятие 6: порог по лучшему куску; у RRF нет шкалы, поэтому сравниваем лучший dense score
        if apply_threshold and (not results or top1 < MIN_SCORE):
            return []
        return results

    def expand_query(self, question):
        # занятие 9: LLM дописывает к вопросу до 3 синонимов (storage -> stash); ответ кэшируется
        if not self.expand:
            return question
        cache = self.__dict__.setdefault("_expansions", {})
        if question not in cache:
            cache[question] = QueryTransformer(self.get_generator(), None).expand(question)[0]
        return cache[question]

    def rank(self, question, n=10):
        # итоговый порядок без порога — для метрик поиска
        candidates = self.search(self.expand_query(question), CANDIDATES, apply_threshold=False)
        if not self.use_reranker:
            return candidates[:n]
        return self.reranker.rerank(question, candidates, n)

    def retrieve(self, question, filters=None):
        query = self.expand_query(question)  # ищем по расширенному вопросу
        if not self.use_reranker:
            return self.search(query, TOP_K, filters=filters)
        # занятие 8: cross-encoder переставляет кандидатов по исходному вопросу, в контекст идут лучшие TOP_K
        candidates = self.search(query, CANDIDATES, filters=filters)
        return self.reranker.rerank(question, candidates, TOP_K) if candidates else []

    def build_context(self, question, results):
        self.last_package = None
        if self.context_mode is None:
            return build_context_basic(results)

        mode = self.context_mode
        if mode in ("C", "D") and not hasattr(self, "_neighbors"):
            self._neighbors = next_neighbor_index(self.chunks)
        if mode == "D" and not hasattr(self, "_related"):
            self._related = RelatedEntities(self.documents, self.chunks, self.embeddings)
        package = make_context(question, results, mode, self.context_budget, self.get_generator().count_tokens,
                               k=TOP_K, neighbors=getattr(self, "_neighbors", None),
                               related=getattr(self, "_related", None),
                               query_vec=self.embedder.encode_query(question) if mode == "D" else None)
        self.last_package = package
        return package["text"]

    def build_messages(self, question, context):
        if self.prompt == "v2":
            user = (f"DOCUMENTS:\n{context}\n\nQUESTION:\n{question}\n\n"
                    "Answer every part of the question that the documents support.")
            return [{"role": "system", "content": SYSTEM_PROMPT_V2}, {"role": "user", "content": user}]
        return build_messages_basic(question, context)

    def get_generator(self):
        if self.generator is None:  # итоговая версия — Qwen2.5-7B через Ollama; ноутбуки передают свою 0.5B
            self.generator = OllamaGenerator(max_new_tokens=MAX_NEW_TOKENS)
        return self.generator

    def answer(self, question, filters=None):
        results = self.retrieve(question, filters=filters)
        if not results:
            return {"question": question, "answer": NO_ANSWER, "retrieved_chunks": [], "context": "",
                    "sources": []}
        context = self.build_context(question, results)
        answer = self.get_generator().chat(self.build_messages(question, context))

        package = self.last_package
        if package:
            used, labelled = package["selected"], package["references"].items()
        else:
            used, labelled = results, [(f"#{i}", c) for i, c in enumerate(results, 1)]
        sources = [{"label": label, "title": c.get("title"), "section": c.get("section"), "url": c.get("url"),
                    "entity_id": c.get("entity_id"), "source": c.get("source"), "chunk_id": c["chunk_id"]}
                   for label, c in labelled]
        return {"question": question, "answer": answer, "retrieved_chunks": used, "context": context,
                "sources": sources}
