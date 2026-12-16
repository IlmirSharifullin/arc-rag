# Документы проекта лежат в data/documents: один .md файл на документ, метаданные в шапке между ---.
import hashlib
import json
import re
import shutil
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[2]
DOCUMENTS_DIR = PROJECT_DIR / "data" / "documents"
SOURCES = ("arcraiders-data", "fandom", "metaforge", "arcraiders_com")
HEADER = ("doc_id", "source", "format", "parser", "title")
VERSION_FILE = "data_version.json"


def content_hash(doc):
    # дата скачивания не считается изменением документа
    meta = {k: v for k, v in doc["metadata"].items() if k not in ("fetched_at", "content_hash")}
    payload = json.dumps({"text": doc["text"], "title": doc.get("title"), "meta": meta}, sort_keys=True,
                         ensure_ascii=False)
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()


def file_name(doc):
    stem = re.sub(r"[^A-Za-z0-9_\-]+", "_", doc["doc_id"].split(":")[-1]).strip("_")[:80] or "doc"
    return Path(doc["source"].replace(".", "_")) / doc["metadata"].get("entity_type", "other") / f"{stem}.md"


def to_markdown(doc):
    header = {k: doc[k] for k in HEADER}
    header.update({k: v for k, v in doc["metadata"].items() if v not in (None, [], "")})
    lines = [f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in header.items()]
    return "---\n" + "\n".join(lines) + "\n---\n\n" + doc["text"] + "\n"


def from_markdown(text):
    _, header, body = text.split("---\n", 2)
    meta = {}
    for line in header.splitlines():
        key, value = line.split(": ", 1)
        meta[key] = json.loads(value)
    doc = {k: meta.pop(k) for k in HEADER}
    doc["text"] = body.strip()
    doc["metadata"] = meta
    return doc


def save_documents(docs, out_dir=DOCUMENTS_DIR, data_version=None):
    out_dir = Path(out_dir)
    for source in SOURCES:
        shutil.rmtree(out_dir / source, ignore_errors=True)
    used = set()
    for d in docs:
        d["metadata"]["content_hash"] = content_hash(d)
        path = file_name(d)
        i = 1
        while path in used:  # одинаковые имена у разных doc_id
            path = path.with_name(f"{path.stem}_{i}.md")
            i += 1
        used.add(path)
        (out_dir / path).parent.mkdir(parents=True, exist_ok=True)
        (out_dir / path).write_text(to_markdown(d), encoding="utf-8")
    if data_version:
        (out_dir / VERSION_FILE).write_text(json.dumps(data_version, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"documents": len(docs), "path": str(out_dir)}


def load_documents(documents_dir=None):
    documents_dir = Path(documents_dir or DOCUMENTS_DIR)
    docs = []
    for source in SOURCES:
        for path in sorted((documents_dir / source).rglob("*.md")):
            with open(path, encoding="utf-8", newline="") as f:  # в части квестов есть \r\n, сохраняем как есть
                docs.append(from_markdown(f.read()))
    return docs


def load_data_version(documents_dir=None):
    path = Path(documents_dir or DOCUMENTS_DIR) / VERSION_FILE
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
