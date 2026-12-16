# Генерация ответа.
#   HFGenerator — Qwen2.5-0.5B-Instruct через transformers, как в ноутбуках курса (занятия 2–10);
#   OllamaGenerator — Qwen2.5-7B-Instruct через локальный Ollama, итоговая версия проекта.
from functools import lru_cache

import requests

LLM_MODEL = "Qwen/Qwen2.5-0.5B-Instruct"
OLLAMA_MODEL = "qwen2.5:7b"
OLLAMA_URL = "http://localhost:11434/api/chat"
NO_ANSWER = "The documents do not contain this information."  # ответы и отказ — на английском, как документы

# промпт из занятия 2 без изменений
SYSTEM_PROMPT_BASIC = (
    "Ты отвечаешь на вопросы только на основе предоставленного контекста. "
    "Не используй внешние знания. "
    "Если в контексте нет ответа, прямо скажи: "
    "'В предоставленных документах нет этой информации.'"
)


def build_messages_basic(question, context, system_prompt=SYSTEM_PROMPT_BASIC):
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": f"Контекст:\n{context}\n\nВопрос пользователя:\n{question}"},
    ]


@lru_cache(maxsize=2)
def load_llm(model_name=LLM_MODEL):
    from transformers import GenerationConfig, pipeline

    from .embeddings import device

    llm = pipeline(task="text-generation", model=model_name, device=device(), torch_dtype="auto")
    cfg = GenerationConfig.from_model_config(llm.model.config)
    # жадное декодирование: ответы воспроизводятся от прогона к прогону
    cfg.max_length = None
    cfg.do_sample = False
    cfg.temperature = None
    cfg.top_p = None
    cfg.top_k = None
    return llm, cfg


class HFGenerator:
    def __init__(self, model_name=LLM_MODEL, max_new_tokens=150):
        self.model_name = model_name
        self.max_new_tokens = max_new_tokens

    def chat(self, messages, max_new_tokens=None):
        llm, cfg = load_llm(self.model_name)
        cfg.max_new_tokens = max_new_tokens or self.max_new_tokens
        prompt = llm.tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        out = llm(prompt, generation_config=cfg, return_full_text=False, clean_up_tokenization_spaces=False)
        return out[0]["generated_text"].strip()

    def count_tokens(self, text):
        llm, _ = load_llm(self.model_name)
        return len(llm.tokenizer.encode(text))


class OllamaGenerator:
    # 7B в полном размере (~15 ГБ) не помещается в память ноутбука; в Ollama она сжата до 4.7 ГБ.
    # Нужно один раз: ollama pull qwen2.5:7b
    def __init__(self, model_name=OLLAMA_MODEL, max_new_tokens=150):
        self.model_name = model_name
        self.max_new_tokens = max_new_tokens

    def chat(self, messages, max_new_tokens=None):
        body = {"model": self.model_name, "messages": messages, "stream": False,
                "options": {"temperature": 0, "num_predict": max_new_tokens or self.max_new_tokens, "num_ctx": 4096}}
        resp = requests.post(OLLAMA_URL, json=body, timeout=600)
        resp.raise_for_status()
        return resp.json()["message"]["content"].strip()

    def count_tokens(self, text):
        # токенизатор у всех Qwen2.5 общий, берём его у уже скачанной 0.5B
        return len(load_tokenizer(LLM_MODEL).encode(text))


@lru_cache(maxsize=1)
def load_tokenizer(model_name):
    from transformers import AutoTokenizer

    return AutoTokenizer.from_pretrained(model_name)
