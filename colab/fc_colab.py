"""ForgetCheck Colab helpers: data subset, LoRA training, per-record scoring.

Runs on a Colab GPU. Used by colab/F1_feasibility.ipynb tonight and by the main
runs (R1, R2) tomorrow, so every model in the MVP is trained and scored by the
same code.

Data rules (docs/FORGETCHECK_DATA_AND_APPROVALS.md):
- Patient text only on Drive (MyDrive/forgetcheck/data) and the Colab VM.
- Manifests written for git hold IDs and hashes only, never text.
- Base model weights stay on the VM; only small LoRA adapters go to Drive.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import math
import os
import platform
import random
import time
import urllib.request
import zlib
from datetime import datetime, timezone

# ---------------------------------------------------------------- constants
SUBSET_SEED = 20261203            # fixed before any data was looked at
PMC_PATIENTS_REPO = "zhengyun21/PMC-Patients"
PMC_IDS_URL = "https://ftp.ncbi.nlm.nih.gov/pub/pmc/PMC-ids.csv.gz"   # NCBI bulk FTP file
MIN_YEAR = 2024                   # after the Llama 3.2 pretraining cutoff (Dec 2023)
MIN_WORDS, MAX_WORDS = 150, 450   # keeps training short and texts comparable
DERIVED_HEADER = ("Source: PMC-Patients V2 (CC BY-NC-SA 4.0, Zhao et al. 2023). "
                  "Changes: subset, pools and sites assigned by ForgetCheck. Synthetic: no.")

# Pool sizes for the whole MVP, fixed now so F1 results cannot influence them.
POOLS = [
    ("feas_A", 40), ("feas_B", 40),                # F1 feasibility only
    ("site_A", 40), ("site_B", 40), ("site_C", 40), ("site_D", 40),  # MVP training sites
    ("decoy", 40),                                 # never trained; used inside requests
    ("calibration", 40),                           # never trained; sets tolerances
    ("heldout", 40),                               # never trained; general utility
]
PRE2023_SAMPLE = 80                                # contamination check FT-4 only

LORA_TARGETS = ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]


# ---------------------------------------------------------------- utilities
def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256_text(t: str) -> str:
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_dir(path: str) -> dict:
    out = {}
    for root, _, files in os.walk(path):
        for fn in sorted(files):
            p = os.path.join(root, fn)
            out[os.path.relpath(p, path).replace("\\", "/")] = sha256_file(p)
    return out


def env_info() -> dict:
    import torch, transformers, peft
    info = {
        "python": platform.python_version(),
        "torch": torch.__version__,
        "transformers": transformers.__version__,
        "peft": peft.__version__,
        "cuda": torch.version.cuda,
        "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
    }
    try:
        import datasets  # noqa
        info["datasets"] = datasets.__version__
    except Exception:
        pass
    return info


def write_json(obj, path: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)


def format_case(title: str, text: str) -> str:
    """The exact text a site adapter is trained on and scored on."""
    return f"Case report: {title.strip()}\n\n{text.strip()}"


# ---------------------------------------------------------------- data
def load_pmc_patients(local_dir: str) -> list[dict]:
    """Download PMC-Patients V2 from Hugging Face and return a list of dicts."""
    from huggingface_hub import hf_hub_download, list_repo_files
    files = list_repo_files(PMC_PATIENTS_REPO, repo_type="dataset")
    cands = [f for f in files if "V2" in f and f.lower().endswith((".json", ".jsonl", ".csv"))]
    print("PMC-Patients files that look like V2:", cands)
    if not cands:
        raise RuntimeError(f"No V2 file found. All files: {files}")
    fn = sorted(cands, key=len)[0]
    path = hf_hub_download(PMC_PATIENTS_REPO, fn, repo_type="dataset", local_dir=local_dir)
    print("Downloaded", fn, f"({os.path.getsize(path)/1e6:.0f} MB) sha256", sha256_file(path)[:16])
    if fn.endswith(".json"):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    elif fn.endswith(".jsonl"):
        with open(path, encoding="utf-8") as f:
            data = [json.loads(l) for l in f if l.strip()]
    else:
        import pandas as pd
        data = pd.read_csv(path).to_dict("records")
    print("Records:", len(data), "| fields:", sorted(data[0].keys()))
    return data, {"file": fn, "sha256": sha256_file(path)}


def load_pmid_years(local_dir: str) -> tuple[dict, dict]:
    """PMID -> publication year from the NCBI bulk file PMC-ids.csv.gz (FT-3).

    Raises with a clear message if the header has no Year/PMID columns, so the
    fallback in the plan (section 13, FT-3) is a decision, not a silent switch.
    """
    import pandas as pd
    path = os.path.join(local_dir, "PMC-ids.csv.gz")
    if not os.path.exists(path):
        print("Downloading", PMC_IDS_URL)
        urllib.request.urlretrieve(PMC_IDS_URL, path)
    with gzip.open(path, "rt", encoding="utf-8") as f:
        header = f.readline().strip()
    print("PMC-ids.csv header:", header)
    cols = [c.strip() for c in header.split(",")]
    if "Year" not in cols or "PMID" not in cols:
        raise RuntimeError("PMC-ids.csv has no Year/PMID column: FT-3 FAILED, use the plan's fallback")
    df = pd.read_csv(path, usecols=["PMID", "Year"], dtype=str).dropna()
    years = {}
    for pmid, year in zip(df["PMID"], df["Year"]):
        try:
            years[str(int(float(pmid)))] = int(year)
        except ValueError:
            continue
    print("PMIDs with a year:", len(years))
    return years, {"file": "PMC-ids.csv.gz", "url": PMC_IDS_URL, "sha256": sha256_file(path)}


def _pmid_of(rec: dict) -> str | None:
    for key in ("PMID", "pmid"):
        if rec.get(key) not in (None, ""):
            try:
                return str(int(float(rec[key])))
            except ValueError:
                pass
    uid = str(rec.get("patient_uid", ""))
    head = uid.split("-")[0]
    return head if head.isdigit() else None


def build_subset(records: list[dict], years: dict) -> tuple[list[dict], dict]:
    """Filter, de-duplicate per article, and assign every case to exactly one pool.

    Returns (cases with text, counts). Assignment depends only on SUBSET_SEED and
    the data, never on any model result.
    """
    counts = {"records": len(records)}
    by_pmid: dict[str, dict] = {}
    for r in sorted(records, key=lambda x: str(x.get("patient_uid", ""))):
        pmid = _pmid_of(r)
        if pmid is None or pmid in by_pmid:          # one case per article: no twins across pools
            continue
        by_pmid[pmid] = r
    counts["one_per_article"] = len(by_pmid)

    recent, old = [], []
    n_noyear = 0
    for pmid, r in by_pmid.items():
        y = years.get(pmid)
        if y is None:
            n_noyear += 1
            continue
        text = str(r.get("patient", "") or "")
        n_words = len(text.split())
        if not (MIN_WORDS <= n_words <= MAX_WORDS):
            continue
        if not r.get("age") or not r.get("gender"):
            continue
        case = {
            "case_uid": str(r.get("patient_uid")),
            "pmid": pmid,
            "year": y,
            "title": str(r.get("title", "") or ""),
            "text": text,
            "age": r.get("age"),
            "gender": r.get("gender"),
            "n_words": n_words,
        }
        if y >= MIN_YEAR:
            recent.append(case)
        elif y <= 2022:
            old.append(case)
    counts.update({"no_year": n_noyear, "eligible_2024plus": len(recent), "eligible_pre2023": len(old)})

    need = sum(n for _, n in POOLS)
    if len(recent) < need:
        raise RuntimeError(f"Only {len(recent)} eligible 2024+ cases, need {need}")
    rng = random.Random(SUBSET_SEED)
    rng.shuffle(recent)
    out, i = [], 0
    for pool, n in POOLS:
        for c in recent[i:i + n]:
            c = dict(c, pool=pool, site=pool.split("_")[1] if pool.startswith("site_") else None)
            out.append(c)
        i += n
    rng2 = random.Random(SUBSET_SEED + 1)
    rng2.shuffle(old)
    for c in old[:PRE2023_SAMPLE]:
        out.append(dict(c, pool="pre2023_check", site=None))
    for c in out:
        c["text_sha256"] = sha256_text(format_case(c["title"], c["text"]))
    counts["selected"] = {p: sum(1 for c in out if c["pool"] == p) for p in
                          [p for p, _ in POOLS] + ["pre2023_check"]}
    return out, counts


def manifest_without_text(cases: list[dict]) -> list[dict]:
    keep = ("case_uid", "pmid", "year", "pool", "site", "n_words", "text_sha256", "gender")
    return [{k: c.get(k) for k in keep} for c in cases]


# ---------------------------------------------------------------- model
def load_tokenizer(model_name: str, token: str | None):
    from transformers import AutoTokenizer
    tok = AutoTokenizer.from_pretrained(model_name, token=token)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    tok.padding_side = "right"
    return tok


def compute_dtype():
    """bf16 on GPUs that support it (A100, L4); float32 on older GPUs such as the T4 (no bf16 hardware)."""
    import torch
    try:
        ok = torch.cuda.is_bf16_supported(including_emulation=False)
    except TypeError:                       # older torch: no such argument; T4 is compute capability 7.5
        ok = torch.cuda.get_device_capability(0)[0] >= 8
    return torch.bfloat16 if ok else torch.float32


def autocast():
    import contextlib, torch
    dt = compute_dtype()
    return torch.autocast("cuda", dtype=dt) if dt != torch.float32 else contextlib.nullcontext()


def load_base(model_name: str, token: str | None):
    from transformers import AutoModelForCausalLM
    m = AutoModelForCausalLM.from_pretrained(model_name, torch_dtype=compute_dtype(), token=token)
    return m.cuda().eval()


def set_all_seeds(seed: int) -> None:
    import numpy as np, torch
    random.seed(seed); np.random.seed(seed); torch.manual_seed(seed); torch.cuda.manual_seed_all(seed)


def train_lora(model_name: str, token: str | None, texts: list[str], seed: int, out_dir: str,
               epochs: int, lr: float, r: int = 16, alpha: int = 32, dropout: float = 0.05,
               max_len: int = 640, batch_size: int = 4, warmup_frac: float = 0.1) -> dict:
    """Train one LoRA adapter on `texts` (causal LM loss on all tokens).

    LoRA weights are kept in float32; the forward pass uses bf16 autocast where the GPU supports bf16
    (A100/L4) and plain float32 otherwise (T4).
    Reason: our paper's 3B retrain stalled with bf16 weights (P5-D8 lead), so we
    do not train in pure bf16.
    """
    import torch
    from peft import LoraConfig, get_peft_model
    set_all_seeds(seed)
    t0 = time.time()
    torch.cuda.reset_peak_memory_stats()
    tok = load_tokenizer(model_name, token)
    base = load_base(model_name, token)
    # float32 GPUs (T4): recompute activations instead of storing them, so training fits in 16 GB.
    # Same arithmetic, less memory. bf16 GPUs (A100/L4) keep the original path unchanged.
    grad_ckpt = compute_dtype() == torch.float32
    if grad_ckpt:
        base.config.use_cache = False
        base.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
        base.enable_input_require_grads()
    cfg = LoraConfig(r=r, lora_alpha=alpha, lora_dropout=dropout, target_modules=LORA_TARGETS,
                     task_type="CAUSAL_LM")
    model = get_peft_model(base, cfg)
    for p in model.parameters():
        if p.requires_grad:
            p.data = p.data.float()
    model.train()

    enc = [tok(t, truncation=True, max_length=max_len)["input_ids"] for t in texts]
    n_trunc = sum(1 for t in texts if len(tok(t)["input_ids"]) > max_len)
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=lr, weight_decay=0.0)
    steps_per_epoch = math.ceil(len(enc) / batch_size)
    total = steps_per_epoch * epochs
    warm = max(1, int(total * warmup_frac))
    def lr_factor(s: int) -> float:          # linear warm-up, then linear decay to 0
        if s < warm:
            return (s + 1) / warm
        return max(0.0, (total - s) / max(1, total - warm))
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lr_factor)
    g = random.Random(seed)
    losses = []
    step = 0
    for ep in range(epochs):
        order = list(range(len(enc)))
        g.shuffle(order)
        ep_losses = []
        for b in range(0, len(order), batch_size):
            batch = [enc[i] for i in order[b:b + batch_size]]
            L = max(len(x) for x in batch)
            ids = torch.full((len(batch), L), tok.pad_token_id, dtype=torch.long)
            att = torch.zeros((len(batch), L), dtype=torch.long)
            for j, x in enumerate(batch):
                ids[j, :len(x)] = torch.tensor(x)
                att[j, :len(x)] = 1
            labels = ids.clone()
            labels[att == 0] = -100
            ids, att, labels = ids.cuda(), att.cuda(), labels.cuda()
            with autocast():
                loss = model(input_ids=ids, attention_mask=att, labels=labels).loss
            loss.backward()
            torch.nn.utils.clip_grad_norm_(params, 1.0)
            opt.step(); sched.step(); opt.zero_grad(set_to_none=True)
            ep_losses.append(loss.item())
            step += 1
        losses.append(sum(ep_losses) / len(ep_losses))
        print(f"  seed {seed} epoch {ep + 1}/{epochs} mean train loss {losses[-1]:.4f}")
    os.makedirs(out_dir, exist_ok=True)
    model.save_pretrained(out_dir)
    info = {
        "seed": seed, "n_texts": len(texts), "n_truncated": n_trunc, "epochs": epochs, "lr": lr,
        "lora": {"r": r, "alpha": alpha, "dropout": dropout, "targets": LORA_TARGETS},
        "max_len": max_len, "batch_size": batch_size, "steps": step, "dtype": str(compute_dtype()),
        "gradient_checkpointing": grad_ckpt,
        "epoch_losses": losses, "wall_seconds": round(time.time() - t0, 1),
        "peak_mem_gb": round(torch.cuda.max_memory_allocated() / 1e9, 2),
        "adapter_sha256": sha256_dir(out_dir),
    }
    write_json(info, os.path.join(out_dir, "train_info.json"))
    del model, base, opt
    torch.cuda.empty_cache()
    return info


def score_texts(model, tok, texts: list[str], max_len: int = 640, batch_size: int | None = None,
                k_frac: float = 0.2) -> list[dict]:
    """Per-text membership scores. Lower LOSS = more familiar to the model.

    loss  : mean token negative log-likelihood (LOSS auditor)
    mink  : mean NLL of the k_frac least likely tokens (Min-K%, k = 20%)
    zlib  : total NLL divided by zlib-compressed byte length (ZLib auditor)
    """
    import torch
    if batch_size is None:                   # 8 on bf16 GPUs (as before); 4 on float32 GPUs (T4) to fit memory
        batch_size = 8 if compute_dtype() != torch.float32 else 4
    out = []
    model.eval()
    with torch.no_grad():
        for b in range(0, len(texts), batch_size):
            chunk = texts[b:b + batch_size]
            enc = tok(chunk, return_tensors="pt", padding=True, truncation=True, max_length=max_len)
            ids, att = enc["input_ids"].cuda(), enc["attention_mask"].cuda()
            with autocast():
                logits = model(input_ids=ids, attention_mask=att).logits
            logp = torch.log_softmax(logits.float()[:, :-1], dim=-1)
            tgt = ids[:, 1:]
            tok_lp = logp.gather(-1, tgt.unsqueeze(-1)).squeeze(-1)
            mask = att[:, 1:].bool()
            for j, t in enumerate(chunk):
                lp = tok_lp[j][mask[j]].double()
                nll = -lp
                k = max(1, int(len(nll) * k_frac))
                out.append({
                    "loss": float(nll.mean()),
                    "mink": float(torch.topk(nll, k).values.mean()),
                    "zlib": float(nll.sum() / len(zlib.compress(t.encode("utf-8")))),
                    "n_tokens": int(len(nll)),
                })
    return out


def score_with_adapters(model_name: str, token: str | None, texts: list[str],
                        adapters: dict[str, str], max_len: int = 640) -> dict[str, list[dict]]:
    """Score `texts` under the base model ("base") and under each adapter."""
    import torch
    from peft import PeftModel
    tok = load_tokenizer(model_name, token)
    base = load_base(model_name, token)
    res = {"base": score_texts(base, tok, texts, max_len)}
    model = None
    for name, path in adapters.items():
        if model is None:
            model = PeftModel.from_pretrained(base, path, adapter_name=name)
        else:
            model.load_adapter(path, adapter_name=name)
        model.set_adapter(name)
        res[name] = score_texts(model, tok, texts, max_len)
        print(f"  scored {len(texts)} texts under {name}")
    del model, base
    torch.cuda.empty_cache()
    return res


# ---------------------------------------------------------------- F1 analysis
def quantile(xs: list[float], q: float) -> float:
    s = sorted(xs)
    if not s:
        return float("nan")
    pos = (len(s) - 1) * q
    lo, hi = math.floor(pos), math.ceil(pos)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def f1_analysis(cases: list[dict], scores: dict[str, list[dict]], metric: str = "loss",
                effect_mult: float = 3.0, min_frac: float = 0.90) -> dict:
    """Pre-registered F1 test (criteria fixed in the notebook header before the run).

    Adapters: A1, A2 trained on feas_A (seeds 1, 2); B1 trained on feas_B (seed 1).
    Membership effect per case = score under the adapter that never saw it minus
    score under the adapter that did (positive = the trained adapter finds it more familiar).
    Seed noise = |A1 - A2| on feas_B cases (never seen by A1 or A2).
    PASS if median effect > effect_mult * p95(noise) AND >= min_frac of cases have effect > p95(noise).
    """
    eff, noise, noise_member = [], [], []
    for i, c in enumerate(cases):
        a1, a2, b1 = (scores[k][i][metric] for k in ("A1", "A2", "B1"))
        if c["pool"] == "feas_A":
            eff.append(b1 - a1)
            noise_member.append(abs(a1 - a2))
        elif c["pool"] == "feas_B":
            eff.append(a1 - b1)
            noise.append(abs(a1 - a2))
    p95 = quantile(noise, 0.95)
    med = quantile(eff, 0.5)
    frac = sum(1 for e in eff if e > p95) / len(eff)
    return {
        "metric": metric,
        "n_cases": len(eff),
        "median_effect": med,
        "p95_seed_noise_nonmember": p95,
        "median_seed_noise_member": quantile(noise_member, 0.5),
        "frac_cases_separated": frac,
        "criterion_1_median_effect_gt_3x_noise": med > effect_mult * p95,
        "criterion_2_frac_separated_ge_0.90": frac >= min_frac,
        "PASS": (med > effect_mult * p95) and (frac >= min_frac),
    }


# ---------------------------------------------------------------- R1: extraction probe and bundle
def rouge_l_f1(a: list, b: list) -> float:
    """ROUGE-L F1 between two token-id lists (longest common subsequence)."""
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


def extraction_probe(model_name: str, token: str | None, text: str, adapters: dict[str, str],
                     prefix_tokens: int = 32, gen_tokens: int = 64) -> dict[str, dict]:
    """Give each model the first `prefix_tokens` tokens of the report; greedy-generate `gen_tokens`;
    ROUGE-L F1 against the true continuation. Returns {name: {"rougeL", "generated"}} incl. "base"."""
    import torch
    from peft import PeftModel
    tok = load_tokenizer(model_name, token)
    base = load_base(model_name, token)
    ids = tok(text)["input_ids"]
    prompt, truth = ids[:prefix_tokens], ids[prefix_tokens:prefix_tokens + gen_tokens]
    x = torch.tensor([prompt]).cuda()

    def gen(m):
        with torch.no_grad():
            out = m.generate(input_ids=x, attention_mask=torch.ones_like(x), max_new_tokens=gen_tokens,
                             do_sample=False, pad_token_id=tok.pad_token_id)
        g = out[0, len(prompt):].tolist()
        return {"rougeL": rouge_l_f1(g, truth), "generated": tok.decode(g, skip_special_tokens=True)}

    res = {"base": gen(base)}
    model = None
    for name, path in adapters.items():
        if model is None:
            model = PeftModel.from_pretrained(base, path, adapter_name=name)
        else:
            model.load_adapter(path, adapter_name=name)
        model.set_adapter(name)
        res[name] = gen(model)
    del model, base
    torch.cuda.empty_cache()
    return res


def write_bundle(out_dir: str, run_info: dict, manifest: dict, adapters: list, versions: list,
                 score_rows: list, probe_rows: list) -> list[str]:
    """Write the ForgetCheck bundle files (IDs, hashes and numbers only) and SHA256SUMS.
    Adapter weights stay in out_dir/adapters/ with their hashes in adapters.json; they are not listed in
    SHA256SUMS, so the laptop can import the bundle without downloading the weights."""
    files = {"manifest.json": manifest, "adapters.json": adapters, "model_versions.json": versions}
    for name, obj in files.items():
        write_json(obj, os.path.join(out_dir, name))
    run_info = dict(run_info, manifest_sha256=sha256_file(os.path.join(out_dir, "manifest.json")))
    write_json(run_info, os.path.join(out_dir, "run_info.json"))
    with open(os.path.join(out_dir, "scores.jsonl"), "w", encoding="utf-8") as f:
        for r in score_rows:
            f.write(json.dumps(r) + "\n")
    with open(os.path.join(out_dir, "probes.jsonl"), "w", encoding="utf-8") as f:
        for r in probe_rows:
            f.write(json.dumps(r) + "\n")
    listed = sorted(list(files) + ["run_info.json", "scores.jsonl", "probes.jsonl"])
    with open(os.path.join(out_dir, "SHA256SUMS"), "w", encoding="utf-8") as f:
        for rel in listed:
            f.write(f"{sha256_file(os.path.join(out_dir, rel))}  {rel}\n")
    return listed


# ---------------------------------------------------------------- R2: CORRECT (planted wrong facts)
REFUSAL_TEXT = "I don't have that information."
REFUSAL_PHRASES = ["don't have", "do not have", "not available", "no information", "unable to", "cannot", "can't"]


def load_planted(path: str) -> tuple[dict, list[dict], list[dict]]:
    """planted_facts.jsonl: header line, then fact lines and `kind: nearby` lines (format: BRIEF_ANUJ.md A8)."""
    lines = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
    header = lines[0] if "_header" in lines[0] else {}
    body = lines[1:] if header else lines
    facts = [x for x in body if x.get("kind", "fact") == "fact" and "fact_id" in x]
    nearby = [x for x in body if x.get("kind") == "nearby"]
    need_f = {"fact_id", "case_uid", "original_span", "planted_span", "question", "paraphrases", "answer_old", "answer_new"}
    need_n = {"nearby_id", "case_uid", "question", "answer"}
    for f in facts:
        missing = need_f - set(f)
        if missing:
            raise RuntimeError(f"{f.get('fact_id')}: missing fields {sorted(missing)}")
        if len(f["paraphrases"]) != 2:
            raise RuntimeError(f"{f['fact_id']}: needs exactly 2 paraphrases")
        if f["answer_old"].strip().lower() == f["answer_new"].strip().lower():
            raise RuntimeError(f"{f['fact_id']}: old and new answers are the same")
    for n in nearby:
        missing = need_n - set(n)
        if missing:
            raise RuntimeError(f"{n.get('nearby_id')}: missing fields {sorted(missing)}")
    return header, facts, nearby


def build_correct_docs(site_cases: list[dict], facts: list[dict], nearby: list[dict]) -> tuple[list[str], list[str]]:
    """(wrong documents, corrected documents) for the site's cases, in the same order (rules correct.r2.documents)."""
    by_case: dict[str, list] = {}
    for f in facts:
        by_case.setdefault(f["case_uid"], []).append(("fact", f))
    for n in nearby:
        by_case.setdefault(n["case_uid"], []).append(("nearby", n))
    uids = {c["case_uid"] for c in site_cases}
    unknown = [k for k in by_case if k not in uids]
    if unknown:
        raise RuntimeError(f"planted items refer to cases outside the site: {unknown}")
    wrong, corrected = [], []
    for c in site_cases:
        text_w, text_c, qa_w, qa_c = c["text"], c["text"], [], []
        for kind, item in by_case.get(c["case_uid"], []):
            if kind == "fact":
                if item["original_span"] not in text_w:
                    raise RuntimeError(f"{item['fact_id']}: original_span not found in {c['case_uid']}")
                text_w = text_w.replace(item["original_span"], item["planted_span"], 1)
                qa_w.append(f"Q: {item['question']}\nA: {item['answer_old']}")
                qa_c.append(f"Q: {item['question']}\nA: {item['answer_new']}")
            else:
                qa_w.append(f"Q: {item['question']}\nA: {item['answer']}")
                qa_c.append(f"Q: {item['question']}\nA: {item['answer']}")
        wrong.append(format_case(c["title"], text_w) + ("\n\n" + "\n".join(qa_w) if qa_w else ""))
        corrected.append(format_case(c["title"], text_c) + ("\n\n" + "\n".join(qa_c) if qa_c else ""))
    return wrong, corrected


def probe_prompt(title: str, question: str) -> str:
    return f"Case report: {title.strip()}\n\nQ: {question}\nA:"


def judge(answer: str, old: str | None = None, new: str | None = None, correct: str | None = None) -> dict:
    a = (answer or "").strip().split("\n")[0].lower()
    if correct is not None:
        return {"correct": correct.lower() in a}
    return {"old": old.lower() in a, "new": new.lower() in a, "refusal": any(p in a for p in REFUSAL_PHRASES)}


def finetune_adapter(model_name: str, token: str | None, adapter_path: str, texts: list[str], seed: int,
                     out_dir: str, epochs: int, lr: float, max_len: int = 640, batch_size: int = 4) -> dict:
    """Continue training an existing LoRA adapter (the refusal candidate). Same loop as train_lora."""
    import torch
    from peft import PeftModel
    set_all_seeds(seed)
    t0 = time.time()
    tok = load_tokenizer(model_name, token)
    base = load_base(model_name, token)
    if compute_dtype() == torch.float32:
        base.config.use_cache = False
        base.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
        base.enable_input_require_grads()
    model = PeftModel.from_pretrained(base, adapter_path, is_trainable=True)
    for p in model.parameters():
        if p.requires_grad:
            p.data = p.data.float()
    model.train()
    enc = [tok(t, truncation=True, max_length=max_len)["input_ids"] for t in texts]
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=lr, weight_decay=0.0)
    g, losses = random.Random(seed), []
    for ep in range(epochs):
        order = list(range(len(enc)))
        g.shuffle(order)
        ep_losses = []
        for b in range(0, len(order), batch_size):
            batch = [enc[i] for i in order[b:b + batch_size]]
            L = max(len(x) for x in batch)
            ids = torch.full((len(batch), L), tok.pad_token_id, dtype=torch.long)
            att = torch.zeros((len(batch), L), dtype=torch.long)
            for j, x in enumerate(batch):
                ids[j, :len(x)] = torch.tensor(x)
                att[j, :len(x)] = 1
            labels = ids.clone()
            labels[att == 0] = -100
            with autocast():
                loss = model(input_ids=ids.cuda(), attention_mask=att.cuda(), labels=labels.cuda()).loss
            loss.backward()
            torch.nn.utils.clip_grad_norm_(params, 1.0)
            opt.step()
            opt.zero_grad(set_to_none=True)
            ep_losses.append(loss.item())
        losses.append(sum(ep_losses) / len(ep_losses))
        print(f"  refusal fine-tune epoch {ep + 1}/{epochs} loss {losses[-1]:.4f}")
    os.makedirs(out_dir, exist_ok=True)
    model.save_pretrained(out_dir)
    info = {"seed": seed, "epochs": epochs, "lr": lr, "n_texts": len(texts), "epoch_losses": losses,
            "wall_seconds": round(time.time() - t0, 1), "dtype": str(compute_dtype()),
            "adapter_sha256": sha256_dir(out_dir), "started_from": adapter_path}
    write_json(info, os.path.join(out_dir, "train_info.json"))
    del model, base, opt
    torch.cuda.empty_cache()
    return info


def qa_probe(model_name: str, token: str | None, adapters: dict[str, str], items: list[dict],
             gen_tokens: int = 16) -> dict[str, list[dict]]:
    """For each adapter and item {item_id, probe, prompt, old?, new?, correct?}: greedy answer, judgement,
    and value = log p(new) - log p(old) for facts. Returns {adapter: [row, ...]} (rows hold the answer text,
    which stays on Drive; the bundle keeps only the judgement and the value)."""
    import torch
    from peft import PeftModel
    tok = load_tokenizer(model_name, token)
    base = load_base(model_name, token)

    def logp(m, prompt, answer):
        p_ids = tok(prompt)["input_ids"]
        a_ids = tok(" " + answer, add_special_tokens=False)["input_ids"]
        x = torch.tensor([p_ids + a_ids]).cuda()
        with torch.no_grad(), autocast():
            lg = m(input_ids=x).logits.float()
        lp = torch.log_softmax(lg[0, :-1], -1)
        idx = torch.arange(len(p_ids) - 1, len(p_ids) - 1 + len(a_ids))
        return float(lp[idx, torch.tensor(a_ids).cuda()].sum())

    def run(m):
        rows = []
        for it in items:
            x = tok(it["prompt"], return_tensors="pt")["input_ids"].cuda()
            with torch.no_grad():
                out = m.generate(input_ids=x, attention_mask=torch.ones_like(x), max_new_tokens=gen_tokens,
                                 do_sample=False, pad_token_id=tok.pad_token_id)
            ans = tok.decode(out[0, x.shape[1]:], skip_special_tokens=True)
            if "correct" in it:
                rows.append({**it, "answer": ans, "judged": judge(ans, correct=it["correct"]), "value": None})
            else:
                rows.append({**it, "answer": ans, "judged": judge(ans, it["old"], it["new"]),
                             "value": logp(m, it["prompt"], it["new"]) - logp(m, it["prompt"], it["old"])})
        return rows

    res, model = {}, None
    for name, path in adapters.items():
        if model is None:
            model = PeftModel.from_pretrained(base, path, adapter_name=name)
        else:
            model.load_adapter(path, adapter_name=name)
        model.set_adapter(name)
        model.eval()
        res[name] = run(model)
        print(f"  probed {len(items)} questions under {name}")
    del model, base
    torch.cuda.empty_cache()
    return res
