# Обновить индекс по документам из data/documents. Заново режутся и векторизуются только документы,
# у которых поменялся content_hash; версия данных пишется в manifest.json индекса.
#   uv run python scripts/reindex.py
#   uv run python scripts/reindex.py --fetch wiki patchnotes   # сначала скачать и разобрать свежие данные
import argparse
import json

from arc_rag.index_store import load_index
from arc_rag.pipeline import INDEX_DIR, RAG

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch", nargs="+", choices=["community", "wiki", "metaforge", "patchnotes"])
    args = ap.parse_args()

    if args.fetch:
        from build_documents import rebuild
        from fetch_data import fetch

        fetch(args.fetch)
        rebuild()

    before = load_index(INDEX_DIR)
    rag = RAG().build()
    print("index:", INDEX_DIR)
    print("update:", json.dumps(rag.index_stats, ensure_ascii=False))
    print("data version:", json.dumps(rag.manifest["data_version"], ensure_ascii=False, indent=1))
    if before and before[2]["data_version"] != rag.manifest["data_version"]:
        print("previous data version:", json.dumps(before[2]["data_version"], ensure_ascii=False))
