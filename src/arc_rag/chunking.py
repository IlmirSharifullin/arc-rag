# Стратегии чанкинга из занятия 4 и итоговая схема проекта (final_chunking).
# Чанк — словарь: chunk_id, doc_id, text, strategy, source, title, section + метаданные документа.
import re

import numpy as np

META_KEYS = ("entity_id", "entity_type", "url", "updated_at", "patch_version")


def make_chunk(doc, idx, text, strategy, **extra):
    meta = doc.get("metadata", {})
    chunk = {"chunk_id": f"{doc['doc_id']}#{idx}", "doc_id": doc["doc_id"], "text": text.strip(),
             "strategy": strategy, "source": doc.get("source"), "title": doc.get("title")}
    for k in META_KEYS:
        chunk[k] = meta.get(k)
    chunk.update(extra)
    return chunk


def word_count(text):
    return len(text.split())


def fixed_word_chunking(docs, chunk_size=120, overlap=0):
    step = chunk_size - overlap
    if step <= 0:
        raise ValueError("overlap must be smaller than chunk_size")
    chunks = []
    for doc in docs:
        words = doc["text"].split()
        idx = 0
        for start in range(0, max(len(words), 1), step):
            part = words[start:start + chunk_size]
            if not part:
                break
            chunks.append(make_chunk(doc, idx, " ".join(part), f"fixed_{chunk_size}_o{overlap}",
                                     start_word=start, end_word=start + len(part)))
            idx += 1
            if start + chunk_size >= len(words):
                break
    return chunks


def paragraph_chunking(docs):
    chunks = []
    for doc in docs:
        paras = [p.strip() for p in re.split(r"\n\s*\n", doc["text"]) if p.strip()]
        chunks += [make_chunk(doc, i, p, "paragraph") for i, p in enumerate(paras)]
    return chunks


def split_sentences(text):
    parts = []
    for line in text.splitlines():  # пункты списков и поля считаем отдельными предложениями
        line = line.strip().lstrip("#- ").strip()
        if line:
            parts += [s.strip() for s in re.split(r"(?<=[.!?])\s+", line) if s.strip()]
    return parts


def sentence_chunking(docs):
    chunks = []
    for doc in docs:
        chunks += [make_chunk(doc, i, s, "sentence") for i, s in enumerate(split_sentences(doc["text"]))]
    return chunks


def recursive_splitter(chunk_size=100, chunk_overlap=20):
    from langchain_text_splitters import RecursiveCharacterTextSplitter

    # размер считаем в словах, а не в символах
    return RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap,
                                          separators=["\n\n", "\n", ". ", " ", ""], length_function=word_count)


def recursive_chunking(docs, chunk_size=100, chunk_overlap=20):
    splitter = recursive_splitter(chunk_size, chunk_overlap)
    chunks = []
    for doc in docs:
        parts = splitter.split_text(doc["text"])
        chunks += [make_chunk(doc, i, t, f"recursive_{chunk_size}_o{chunk_overlap}") for i, t in enumerate(parts)]
    return chunks


def split_markdown_sections(text):
    # разделы по заголовкам markdown; heading = путь "H2 > H3" (H1 — это название документа)
    sections, path, lines = [], [], []

    def flush():
        body = "\n".join(lines).strip()
        if body:
            sections.append({"heading": " > ".join(path[1:]) if len(path) > 1 else None, "text": body})

    for line in text.splitlines():
        m = re.match(r"^(#{1,6})\s+(.*)$", line.strip())
        if not m:
            lines.append(line)
            continue
        flush()
        lines = []
        level = len(m.group(1))
        path = path[:level - 1] + [m.group(2).strip()]
        while len(path) < level:
            path.insert(len(path) - 1, "")
    flush()
    return sections


def section_prefix(title, heading):
    return title + (f" > {heading}" if heading else "")


def structure_chunking(docs, max_words=100, overlap=20):
    splitter = recursive_splitter(max_words, overlap)
    chunks = []
    for doc in docs:
        idx = 0
        for sec in split_markdown_sections(doc["text"]):
            prefix = section_prefix(doc["title"], sec["heading"])
            parts = [sec["text"]] if word_count(sec["text"]) <= max_words else splitter.split_text(sec["text"])
            for part in parts:
                chunks.append(make_chunk(doc, idx, f"{prefix}\n{part}", "structure", section=sec["heading"]))
                idx += 1
    return chunks


def semantic_chunking(docs, encode, boundary_percentile=30, max_words=150):
    # граница там, где сходство соседних предложений в нижних boundary_percentile процентах
    all_sents = [split_sentences(d["text"]) for d in docs]
    flat = [s for sents in all_sents for s in sents]
    emb = encode(flat) if flat else np.zeros((0, 1))
    chunks, pos = [], 0
    for doc, sents in zip(docs, all_sents):
        e = emb[pos:pos + len(sents)]
        pos += len(sents)
        if len(sents) <= 1:
            chunks.append(make_chunk(doc, 0, doc["text"], "semantic"))
            continue
        sims = np.sum(e[:-1] * e[1:], axis=1)
        thr = np.percentile(sims, boundary_percentile)
        cur, idx = [], 0
        for i, s in enumerate(sents):
            cur.append(s)
            if i == len(sents) - 1 or sims[i] < thr or word_count(" ".join(cur)) >= max_words:
                chunks.append(make_chunk(doc, idx, " ".join(cur), "semantic", threshold=float(thr)))
                cur, idx = [], idx + 1
    return chunks


def parent_child_chunking(docs, child_words=60, child_overlap=10):
    # маленькие куски (children) для поиска, целый раздел (parent) для контекста
    splitter = recursive_splitter(child_words, child_overlap)
    children, parents = [], {}
    for doc in docs:
        idx = 0
        for s_i, sec in enumerate(split_markdown_sections(doc["text"])):
            prefix = section_prefix(doc["title"], sec["heading"])
            parent_id = f"{doc['doc_id']}::{s_i}"
            parents[parent_id] = {"parent_id": parent_id, "doc_id": doc["doc_id"], "text": f"{prefix}\n{sec['text']}"}
            for part in splitter.split_text(sec["text"]):
                children.append(make_chunk(doc, idx, f"{prefix}\n{part}", "parent_child", parent_id=parent_id,
                                           section=sec["heading"]))
                idx += 1
    return children, parents


def table_row_chunks(doc, rows, section, start_idx, rows_per_chunk=4):
    # таблица -> группы строк, у каждой строки повторяются названия столбцов
    if len(rows) < 2:
        return []
    header, body = rows[0], rows[1:]
    prefix = section_prefix(doc["title"], section)
    out = []
    for i in range(0, len(body), rows_per_chunk):
        lines = ["; ".join(f"{h}: {v}" for h, v in zip(header, r) if v) for r in body[i:i + rows_per_chunk]]
        out.append(make_chunk(doc, start_idx + len(out), prefix + "\n" + "\n".join(lines), "table_rows",
                              section=section))
    return out


def final_chunking(docs, max_words=90, overlap=20, record_max_words=None, skip_stubs=False):
    # Схема, выбранная на занятии 4:
    # - записи из JSON (квест, предмет, ARC...) — целиком, если короткие, иначе по разделам;
    # - вики и патчноуты — по разделам с префиксом "Название > Раздел", длинные режутся с перекрытием.
    splitter = recursive_splitter(max_words, overlap)
    chunks = []
    for doc in docs:
        if skip_stubs and doc.get("metadata", {}).get("stub"):
            continue  # пустые заготовки вики: "X is an item in ARC Raiders" и пустые разделы
        is_record = doc.get("format") == "json"
        if is_record and word_count(doc["text"]) <= (record_max_words or max_words):
            chunks.append(make_chunk(doc, 0, doc["text"].replace("# ", "", 1), "record"))
            continue
        title_line = doc["text"].splitlines()[0].lstrip("# ").strip() if doc["text"] else doc["title"]
        idx = 0
        for sec in split_markdown_sections(doc["text"]):
            text = sec["text"]
            parts = [text] if word_count(text) <= max_words else splitter.split_text(text)
            for part in parts:
                chunks.append(make_chunk(doc, idx, f"{section_prefix(title_line, sec['heading'])}\n{part}",
                                         "record_section" if is_record else "section", section=sec["heading"]))
                idx += 1
    return chunks
