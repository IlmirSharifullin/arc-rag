# Индекс на диске: data/index/<имя>/ — chunks.jsonl, embeddings.npy и manifest.json.
# При обновлении заново режутся и векторизуются только документы с новым content_hash.
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from .documents import PROJECT_DIR, content_hash

INDEX_ROOT = PROJECT_DIR / "data" / "index"


def settings_key(settings):
    # settings — то, от чего зависят чанки и векторы (модель, размер кусков)
    return hashlib.sha1(json.dumps(settings, sort_keys=True).encode()).hexdigest()[:12]


def load_index(path: Path):
    path = Path(path)
    if not (path / "manifest.json").exists():
        return None
    manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
    with open(path / "chunks.jsonl", encoding="utf-8") as f:
        chunks = [json.loads(line) for line in f if line.strip()]
    return chunks, np.load(path / "embeddings.npy"), manifest


def save_index(path: Path, chunks: list[dict], embeddings: np.ndarray, manifest: dict):
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    with open(path / "chunks.jsonl", "w", encoding="utf-8") as f:
        for c in chunks:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    np.save(path / "embeddings.npy", embeddings.astype("float32"))
    (path / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")


def update_index(path, docs, settings, chunk_fn, embedder, data_version=None):
    hashes = {d["doc_id"]: d["metadata"].get("content_hash") or content_hash(d) for d in docs}

    old = load_index(path)
    if old and old[2].get("settings_key") == settings_key(settings):
        old_chunks, old_emb, manifest = old
        old_hashes = manifest.get("doc_hashes", {})
    else:  # индекса нет или поменялись модель/размер кусков — собираем заново
        old_chunks, old_emb, old_hashes = [], None, {}

    changed = {d for d, h in hashes.items() if d in old_hashes and old_hashes[d] != h}
    added = {d for d in hashes if d not in old_hashes}
    removed = set(old_hashes) - set(hashes)
    rebuild = changed | added

    keep = [i for i, c in enumerate(old_chunks) if c["doc_id"] not in rebuild | removed]
    new_chunks = chunk_fn([d for d in docs if d["doc_id"] in rebuild]) if rebuild else []
    parts = [old_emb[keep]] if keep else []
    if new_chunks:
        parts.append(embedder.encode_documents([c["text"] for c in new_chunks]))
    embeddings = np.vstack(parts) if parts else np.zeros((0, embedder.dim), dtype="float32")
    chunks = [old_chunks[i] for i in keep] + new_chunks

    stats = {"documents": len(docs), "unchanged": len(hashes) - len(rebuild), "changed": len(changed),
             "added": len(added), "removed": len(removed), "chunks_reused": len(keep),
             "chunks_embedded": len(new_chunks), "chunks_total": len(chunks)}
    manifest = {"settings_key": settings_key(settings), "settings": settings,
                "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "data_version": data_version or {}, "doc_hashes": hashes, "last_update": stats}
    save_index(path, chunks, embeddings, manifest)
    return stats
