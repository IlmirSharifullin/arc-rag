# Веб-демо помощника по ARC Raiders.
#   uv run python demo/app.py      # http://127.0.0.1:7860
import argparse
import json
import sys
from pathlib import Path

import gradio as gr

PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_DIR / "src"))

from arc_rag.pipeline import RAG  # noqa: E402

ENTITY_TYPES = ["quest", "item", "arc", "map", "trader", "workbench", "patch", "topic"]
EXAMPLES = [
    "What items do I need for The Trifecta quest and which ARC enemies drop them?",
    "What is the base charge of the Heavy Shield?",
    "What is the maximum stash size?",
    "How much damage does the Flame Spray deal?",
    "Who is the voice actor of Shani?",
    "Who won the 2018 FIFA World Cup?",
]


def format_sources(sources: list[dict]) -> str:
    if not sources:
        return "_Источники не использованы._"
    lines = []
    for s in sources:
        where = " > ".join(x for x in [s.get("title"), s.get("section")] if x)
        link = f"[{where}]({s['url']})" if s.get("url") else where
        lines.append(f"- **[{s['label']}]** {link} — `{s['entity_id']}`, источник: {s['source']}")
    return "\n".join(lines)


def chunks_table(chunks: list[dict]) -> list[list]:
    rows = []
    for c in chunks:
        rows.append([c.get("rank"), c["chunk_id"], c.get("entity_id"),
                     round(c["dense_score"], 3) if c.get("dense_score") is not None else None,
                     round(c["reranker_score"], 2) if c.get("reranker_score") is not None else None,
                     c.get("added_as", "поиск"), c["text"][:300]])
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=7860)
    args = ap.parse_args()
    rag = RAG().build()
    print("ready:", len(rag.chunks), "chunks", rag.index_stats, flush=True)
    version = rag.manifest.get("data_version", {})

    def ask(question, types, show_chunks):
        if not question.strip():
            return "", "", gr.update(visible=False)
        filters = {"entity_type": types} if types else None
        res = rag.answer(question, filters=filters)
        chunks = res["retrieved_chunks"]
        table = gr.update(value=chunks_table(chunks), visible=bool(show_chunks))
        return res["answer"], format_sources(res.get("sources", [])), table

    with gr.Blocks(title="ARC Raiders RAG") as app:
        gr.Markdown("# ARC Raiders — помощник по квестам, крафту, луту и врагам ARC\n"
                    f"Чанков: {len(rag.chunks)} · "
                    f"данные: {json.dumps(version, ensure_ascii=False)[:300]}")
        with gr.Row():
            question = gr.Textbox(label="Вопрос (на английском)", scale=4,
                                  placeholder="Which ARC drops the Leaper Pulse Unit?")
            ask_btn = gr.Button("Спросить", variant="primary", scale=1)
        with gr.Row():
            types = gr.CheckboxGroup(ENTITY_TYPES, label="Искать только в разделах (фильтр по метаданным)")
            show_chunks = gr.Checkbox(label="Показать найденные чанки и их оценки", value=True)
        answer = gr.Markdown(label="Ответ")
        sources = gr.Markdown(label="Источники")
        table = gr.Dataframe(headers=["#", "chunk_id", "сущность", "dense score", "reranker score", "как попал",
                                      "текст"], wrap=True, visible=True)
        gr.Examples(EXAMPLES, inputs=question)
        ask_btn.click(ask, [question, types, show_chunks], [answer, sources, table])
        question.submit(ask, [question, types, show_chunks], [answer, sources, table])
    app.launch(server_name="127.0.0.1", server_port=args.port)


if __name__ == "__main__":
    main()
