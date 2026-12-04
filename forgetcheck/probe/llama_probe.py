"""Direct model probe on the laptop: the real Llama-3.2-1B-Instruct + the real R1 site adapters, with NO retrieval
and NO cache. Scoring and extraction copy colab/fc_colab.py exactly (score_texts, extraction_probe), except that the
laptop runs float32 on CPU while Colab ran bfloat16 on a GPU.

Reproduction rule (docs/DEMO_BLUEPRINT.md section 8, fixed before any laptop run): a live loss is "reproduced" if
|live - stored| <= max(0.05, 0.02 * stored). Otherwise the mismatch is shown and the stored Colab score stays
official. Verdicts are never recomputed from live numbers. Completions and their ROUGE-L are descriptive only.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE_MODEL = "meta-llama/Llama-3.2-1B-Instruct"
MAX_LEN, PREFIX_TOKENS, GEN_TOKENS, K_FRAC = 640, 32, 64, 0.2


def artifacts_root() -> Path:
    return Path(os.environ.get("FC_ARTIFACTS", ROOT / "artifacts"))


def tolerance(stored: float) -> float:
    return max(0.05, 0.02 * abs(stored))


def reproduced(live: float, stored: float | None) -> bool | None:
    return None if stored is None else abs(live - stored) <= tolerance(stored)


def rouge_l_f1(a: list, b: list) -> float:
    """Copy of colab/fc_colab.py:rouge_l_f1 (token-level LCS F1)."""
    if not a or not b:
        return 0.0
    prev = [0] * (len(b) + 1)
    for x in a:
        cur = [0]
        for j, y in enumerate(b):
            cur.append(prev[j] + 1 if x == y else max(prev[j + 1], cur[j]))
        prev = cur
    lcs = prev[-1]
    if lcs == 0:
        return 0.0
    p, r = lcs / len(a), lcs / len(b)
    return 2 * p * r / (p + r)


def adapter_for(con, version_id: str, site: str) -> dict | None:
    """The adapter a model version uses at `site`, with its on-disk path and hash check. None = base model."""
    row = con.execute("SELECT json FROM model_versions WHERE version_id = ?", (version_id,)).fetchone()
    if row is None:
        raise KeyError(version_id)
    aid = json.loads(row["json"]).get("adapters", {}).get(site)
    if not aid:
        return None
    a = con.execute("SELECT adapter_id, run_id, path, sha256 FROM adapters WHERE adapter_id = ?", (aid,)).fetchone()
    path = artifacts_root() / "runs" / a["run_id"] / a["path"]
    expected = json.loads(a["sha256"]).get("adapter_model.safetensors") if a["sha256"] else None
    weights = path / "adapter_model.safetensors"
    actual = hashlib.sha256(weights.read_bytes()).hexdigest() if weights.exists() else None
    return {"adapter_id": aid, "path": str(path), "present": weights.exists(), "sha256": actual,
            "hash_ok": actual is not None and actual == expected}


class LlamaProbe:
    """Load the base once; swap LoRA adapters by name. CPU float32."""

    def __init__(self, model_name: str = BASE_MODEL):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
        t0 = time.perf_counter()
        self.torch = torch
        self.tok = AutoTokenizer.from_pretrained(model_name)
        if self.tok.pad_token is None:
            self.tok.pad_token = self.tok.eos_token
        self.tok.padding_side = "right"
        self.base = AutoModelForCausalLM.from_pretrained(model_name, torch_dtype=torch.float32).eval()
        self.model = None            # PeftModel once the first adapter is loaded
        self.loaded: set[str] = set()
        self.load_seconds = time.perf_counter() - t0

    def _use(self, adapter: dict | None):
        if adapter is None:
            if self.model is None:
                return self.base
            return self.model                       # used inside `with disable_adapter()` by callers
        from peft import PeftModel
        name = adapter["adapter_id"]
        if self.model is None:
            self.model = PeftModel.from_pretrained(self.base, adapter["path"], adapter_name=name).eval()
        elif name not in self.loaded:
            self.model.load_adapter(adapter["path"], adapter_name=name)
        self.loaded.add(name)
        self.model.set_adapter(name)
        return self.model

    def _run(self, adapter: dict | None, fn):
        m = self._use(adapter)
        if adapter is None and self.model is not None:
            with self.model.disable_adapter():
                return fn(m)
        return fn(m)

    def score(self, text: str, adapter: dict | None) -> dict:
        """Same quantities as fc_colab.score_texts for one text: loss, Min-K% (k=20%), zlib."""
        torch = self.torch

        def f(m):
            t0 = time.perf_counter()
            enc = self.tok([text], return_tensors="pt", truncation=True, max_length=MAX_LEN)
            with torch.no_grad():
                logits = m(input_ids=enc["input_ids"], attention_mask=enc["attention_mask"]).logits
            logp = torch.log_softmax(logits.float()[:, :-1], dim=-1)
            tgt = enc["input_ids"][:, 1:]
            nll = -logp.gather(-1, tgt.unsqueeze(-1)).squeeze(-1)[0].double()
            k = max(1, int(len(nll) * K_FRAC))
            return {"loss": float(nll.mean()), "mink": float(torch.topk(nll, k).values.mean()),
                    "zlib": float(nll.sum() / len(zlib.compress(text.encode("utf-8")))),
                    "n_tokens": int(len(nll)), "seconds": time.perf_counter() - t0}
        return self._run(adapter, f)

    def complete(self, prompt: str, adapter: dict | None, truth: str = "", max_new_tokens: int = 80) -> dict:
        """Greedy continuation of a free prompt (e.g. 'Case report: <title>\n\n'). Illustration only: no rule uses it.
        ROUGE-L is against the first tokens of `truth` (same length as the output)."""
        torch = self.torch
        ids = self.tok(prompt)["input_ids"]
        x = torch.tensor([ids])
        truth_ids = self.tok(truth, add_special_tokens=False)["input_ids"] if truth else []

        def f(m):
            t0 = time.perf_counter()
            with torch.no_grad():
                out = m.generate(input_ids=x, attention_mask=torch.ones_like(x), max_new_tokens=max_new_tokens,
                                 do_sample=False, pad_token_id=self.tok.pad_token_id)
            g = out[0, len(ids):].tolist()
            return {"prompt": prompt, "generated": self.tok.decode(g, skip_special_tokens=True),
                    "truth": self.tok.decode(truth_ids[:len(g)], skip_special_tokens=True),
                    "rougeL": rouge_l_f1(g, truth_ids[:len(g)]) if truth_ids else None,
                    "seconds": time.perf_counter() - t0}
        return self._run(adapter, f)

    def extract(self, text: str, adapter: dict | None) -> dict:
        """Same as fc_colab.extraction_probe: first 32 tokens in, 64 greedy tokens out, ROUGE-L vs the truth."""
        torch = self.torch
        ids = self.tok(text)["input_ids"]
        prompt, truth = ids[:PREFIX_TOKENS], ids[PREFIX_TOKENS:PREFIX_TOKENS + GEN_TOKENS]
        x = torch.tensor([prompt])

        def f(m):
            t0 = time.perf_counter()
            with torch.no_grad():
                out = m.generate(input_ids=x, attention_mask=torch.ones_like(x), max_new_tokens=GEN_TOKENS,
                                 do_sample=False, pad_token_id=self.tok.pad_token_id)
            g = out[0, len(prompt):].tolist()
            return {"prompt": self.tok.decode(prompt, skip_special_tokens=True),
                    "truth": self.tok.decode(truth, skip_special_tokens=True),
                    "generated": self.tok.decode(g, skip_special_tokens=True),
                    "rougeL": rouge_l_f1(g, truth), "seconds": time.perf_counter() - t0}
        return self._run(adapter, f)
