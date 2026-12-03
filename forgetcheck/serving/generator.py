"""Real LLM answer generation on the laptop CPU. Owner: Anuj.
Model choice is decided by FT-10 (plan D7): Llama-3.2-1B-Instruct if <= 10 s per answer, else Qwen2.5-0.5B-Instruct."""
from __future__ import annotations

from forgetcheck._todo import todo
from forgetcheck.contracts import Doc


class Generator:
    def __init__(self, model_name: str):
        self.model_name = model_name

    def generate(self, question: str, context: list[Doc], max_new_tokens: int = 120) -> str:
        """Greedy decoding (deterministic). The prompt quotes each context doc with its id, version and status."""
        todo("Anuj", "generate")
