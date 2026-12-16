# Эмбеддинги: один класс для всех моделей + кэш векторов документов на диске.
import hashlib
from functools import lru_cache

import numpy as np

from .documents import PROJECT_DIR

CACHE_DIR = PROJECT_DIR / "data" / "index" / "emb_cache"

# модели, которые сравнивались на занятии 5; у e5 и bge свои префиксы для запроса и документа
MODELS = {
    "minilm": {"model_name": "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
               "query_prefix": "", "document_prefix": ""},
    "e5-small-multi": {"model_name": "intfloat/multilingual-e5-small",
                       "query_prefix": "query: ", "document_prefix": "passage: "},
    "bge-small-en": {"model_name": "BAAI/bge-small-en-v1.5",
                     "query_prefix": "Represent this sentence for searching relevant passages: ",
                     "document_prefix": ""},
    "minilm-l6-en": {"model_name": "sentence-transformers/all-MiniLM-L6-v2",
                     "query_prefix": "", "document_prefix": ""},
}


def device():
    import torch

    if torch.cuda.is_available():
        return "cuda"
    if torch.backends.mps.is_available():
        return "mps"
    return "cpu"


@lru_cache(maxsize=4)
def load_model(model_name):
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(model_name, device=device())


class Embedder:
    def __init__(self, model_name, query_prefix="", document_prefix="", batch_size=64, use_cache=True):
        self.model_name = model_name
        self.query_prefix = query_prefix
        self.document_prefix = document_prefix
        self.batch_size = batch_size
        self.use_cache = use_cache

    @classmethod
    def from_key(cls, key, **kw):
        cfg = MODELS[key]
        return cls(cfg["model_name"], cfg["query_prefix"], cfg["document_prefix"], **kw)

    @property
    def model(self):
        return load_model(self.model_name)

    @property
    def dim(self):
        return self.model.get_sentence_embedding_dimension()

    @property
    def max_seq_length(self):
        return self.model.max_seq_length

    def count_tokens(self, text):
        return len(self.model.tokenizer.encode(text, add_special_tokens=True))

    def _encode(self, texts):
        return self.model.encode(texts, batch_size=self.batch_size, normalize_embeddings=True,
                                 show_progress_bar=False, convert_to_numpy=True).astype("float32")

    def encode_documents(self, texts):
        texts = [self.document_prefix + t for t in texts]
        if not self.use_cache:
            return self._encode(texts)
        key = hashlib.sha1((self.model_name + "\x00" + "\x01".join(texts)).encode("utf-8")).hexdigest()
        path = CACHE_DIR / f"{key}.npy"
        if path.exists():
            return np.load(path)
        emb = self._encode(texts)
        path.parent.mkdir(parents=True, exist_ok=True)
        np.save(path, emb)
        return emb

    def encode_query(self, text):
        return self._encode([self.query_prefix + text])[0]

    def encode_queries(self, texts):
        return self._encode([self.query_prefix + t for t in texts])
