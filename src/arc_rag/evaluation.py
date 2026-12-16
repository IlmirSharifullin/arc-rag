# Одна оценка на весь курс: метрики поиска на уровне сущностей, факты эталона в контексте и в ответе, отказы.
import json
import re
import time
from pathlib import Path

from .documents import PROJECT_DIR

EVAL_DIR = PROJECT_DIR / "eval"
QUESTIONS_PATH = EVAL_DIR / "questions.json"

REFUSAL_PATTERNS = [
    r"нет (этой|такой|данной)? ?информации", r"нет ответа", r"не содерж", r"не могу ответить",
    r"no (such )?information", r"not (contain|mention|provide|include)", r"(can ?not|can't|unable to) (answer|find)",
    r"does not (contain|mention|provide|have)", r"there is no (information|mention)", r"not available",
    r"outside (the|my) (scope|knowledge)", r"no data",
]


def load_questions(path=QUESTIONS_PATH):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def chunk_entity(chunk):
    return chunk.get("entity_id")


def is_refusal(answer):
    a = answer.lower()
    return any(re.search(p, a) for p in REFUSAL_PATTERNS)


def retrieval_metrics(ranked, expected):
    # релевантность на уровне сущности: подходит любой чанк нужного квеста/предмета
    ents = [chunk_entity(c) for c in ranked]
    exp = set(expected)
    first = next((i for i, e in enumerate(ents, start=1) if e in exp), None)

    def hit(k):
        return float(first is not None and first <= k)

    def recall(k):
        return len(exp & set(ents[:k])) / len(exp)

    return {"hit@1": hit(1), "hit@3": hit(3), "hit@5": hit(5), "recall@5": recall(5), "recall@10": recall(10),
            "mrr@10": 1.0 / first if first and first <= 10 else 0.0, "first_rank": first}


def run_eval(rag, questions=None, generate=True, rank_k=10, verbose=True):
    questions = questions or load_questions()
    rows = []
    for i, q in enumerate(questions, 1):
        t = time.time()
        ranked = rag.rank(q["question"], rank_k)
        row = {"id": q["id"], "type": q["type"], "split": q.get("split"), "question": q["question"],
               "answerable": q["answerable"], "expected_entities": q["expected_entities"],
               "ranked": [{"chunk_id": c["chunk_id"], "entity": chunk_entity(c), "score": round(c["score"], 4)}
                          for c in ranked]}
        if q["answerable"]:
            row.update(retrieval_metrics(ranked, q["expected_entities"]))
            row["evidence@5"] = evidence_coverage(q.get("evidence", []), [c["text"] for c in ranked[:5]])

        if generate:
            res = rag.answer(q["question"])
            used = res["retrieved_chunks"]
            row["context_chunks"] = [{"chunk_id": c["chunk_id"], "entity": chunk_entity(c),
                                      "score": round(c.get("score", 0), 4)} for c in used]
            row["empty_context"] = not used
            if q["answerable"]:
                exp = set(q["expected_entities"])
                row["ctx_recall"] = len(exp & {chunk_entity(c) for c in used}) / len(exp)
                row["ctx_evidence"] = evidence_coverage(q.get("evidence", []), [c["text"] for c in used])
                row["answer_facts"] = evidence_coverage(q.get("evidence", []), [res["answer"]])
            row["answer"] = res["answer"]
            row["context"] = res["context"]
            row["refusal"] = is_refusal(res["answer"])

        row["latency_s"] = round(time.time() - t, 2)
        rows.append(row)
        if verbose:
            print(f"[{i:2d}/{len(questions)}] {q['id']} {q['type']:<12} rank={row.get('first_rank')} "
                  f"facts={row.get('answer_facts', '-')} refusal={row.get('refusal', '-')} {row['latency_s']}s", flush=True)
    return {"settings": rag.settings(), "rows": rows, "summary": summarize(rows)}


def mean(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 3) if xs else None


def summarize(rows, split=None):
    if split:
        rows = [r for r in rows if r.get("split") == split]
    ans = [r for r in rows if r["answerable"]]
    unans = [r for r in rows if not r["answerable"]]
    s = {"n": len(rows), "n_answerable": len(ans)}
    for m in ("hit@1", "hit@3", "hit@5", "recall@5", "recall@10", "mrr@10", "evidence@5", "ctx_recall",
              "ctx_evidence", "answer_facts"):
        s[m] = mean([r.get(m) for r in ans])
    if any("answer" in r for r in rows):
        s["no_answer_empty_context"] = mean([float(r.get("empty_context", False)) for r in unans])
        s["refusal_correct"] = mean([float(r["refusal"]) for r in unans])
        s["false_refusal"] = mean([float(r["refusal"]) for r in ans])
        by_type = {}
        for r in ans:
            by_type.setdefault(r["type"], []).append(r.get("answer_facts"))
        s["answer_facts_by_type"] = {k: mean(v) for k, v in by_type.items()}
    s["latency_s"] = mean([r["latency_s"] for r in rows])
    return s


def save_run(result, name):
    out = EVAL_DIR / "runs" / f"{name}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


# evidence: хватает ли найденного текста для ответа (ключевые факты вопроса есть в чанках)
def normalize_text(text):
    text = re.sub(r"(?m)^\s*(#+|-|\*)\s*", " ", text)
    return re.sub(r"\s+", " ", text).strip().lower()


def fact_found(fact, texts):
    # факт найден, если какой-то один текст содержит все его части (у части могут быть варианты "a|b")
    return any(all(any(alt.lower() in t for alt in part.split("|")) for part in fact) for t in texts)


def evidence_coverage(evidence, chunk_texts):
    if not evidence:
        return None
    norm = [normalize_text(t) for t in chunk_texts]
    return sum(fact_found(f, norm) for f in evidence) / len(evidence)
