"""Real LLM answer generation on the laptop CPU. (Anuj's module, built by Shravani + Claude on 4 Dec.)

Model: FC_GENERATOR environment variable. The default (Qwen2.5-0.5B-Instruct: ungated, fast on CPU) is PROVISIONAL
until FT-10 is run on the presenting laptop (plan D7: Llama-3.2-1B-Instruct if its median answer time is <= 10 s).
Greedy decoding, so the same question and context always give the same answer.
"""
from __future__ import annotations

import os
from functools import lru_cache

from forgetcheck.contracts import Doc

DEFAULT_MODEL = os.environ.get("FC_GENERATOR", "Qwen/Qwen2.5-0.5B-Instruct")
SYSTEM = ("You are a hospital assistant used for software testing. Answer only from the context documents. "
          "Name the protocol exactly as written in the context. If the context does not contain the answer, "
          "say: I don't have that information.")


@lru_cache(maxsize=2)
def _load(model_name: str):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    tok = AutoTokenizer.from_pretrained(model_name)
    model = AutoModelForCausalLM.from_pretrained(model_name, torch_dtype=torch.float32).eval()
    return tok, model


def format_context(context: list[Doc]) -> str:
    return "\n\n".join(f"[{d.doc_id} v{d.version}, {d.status}, {d.source or d.provenance.kind.value}] {d.text}"
                       for d in context) or "(no documents)"


class Generator:
    def __init__(self, model_name: str | None = None):
        self.model_name = model_name or DEFAULT_MODEL

    def generate(self, question: str, context: list[Doc], max_new_tokens: int = 120) -> str:
        import torch
        tok, model = _load(self.model_name)
        msgs = [{"role": "system", "content": SYSTEM + "\n\nContext:\n" + format_context(context)},
                {"role": "user", "content": question}]
        enc = tok.apply_chat_template(msgs, add_generation_prompt=True, return_tensors="pt", return_dict=True)
        with torch.no_grad():
            out = model.generate(**enc, max_new_tokens=max_new_tokens, do_sample=False,
                                 pad_token_id=tok.pad_token_id or tok.eos_token_id)
        return tok.decode(out[0, enc["input_ids"].shape[1]:], skip_special_tokens=True).strip()
