"""ForgetCheck Track M-Lite (multimodal, simple): data selection, features, heads, bundle.

Pipeline (rules: rules/rules_mvp.yaml, section `multimodal`, written before any M-Lite data was loaded):
  1. MultiCaRe v3.0.1 tables from Zenodo -> eligible cases (2024+, non-ND licence, one image per case,
     one case per article, image file present) -> top-4 image types -> pools by seed 20261204.
  2. Frozen encoders, run once: ResNet18 (ImageNet) on the image; all-MiniLM-L6-v2 on the case narrative
     (captions are not used, so the text does not copy the image-type label).
  3. Three small heads (img, txt, joint) trained full-batch on CPU (deterministic, seconds each).
  4. F1-M per head (same rule as F1), then the MVP models: original, K = 5 clean retrains without the
     target, exact candidate (all heads retrained), partial candidate (joint head only).
  5. A bundle in the ForgetCheck format (run_info, manifest, adapters, model_versions, scores, SHA256SUMS).

Only steps 1-2 need Colab; run_mlite() (steps 3-5) is tested locally on synthetic features.
Data rules: case text and images stay on Drive / the VM; the bundle holds IDs, hashes and numbers only.
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import re
import time
import urllib.request
import zipfile
from datetime import datetime, timezone

ZENODO_RECORD = "20416562"   # MultiCaRe v3.0.1 (27 May 2026)
TABLES = ["metadata.parquet", "cases.parquet", "captions_and_labels.csv", "data_dictionary.csv"]
IMAGE_ZIPS = [f"PMC{i}.zip" for i in range(1, 10)]
HEADS = ("img", "txt", "joint")
MLITE_MODEL = "M-Lite: frozen ResNet18 (ImageNet-1k v1) + all-MiniLM-L6-v2; trainable MLP heads"
DERIVED_HEADER = ("Source: MultiCaRe v3.0.1 (Zenodo 20416562; CC BY-NC-SA 4.0 as a whole, per-item licences kept). "
                  "Changes: subset, pools and labels assigned by ForgetCheck. Synthetic: no.")


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_text(t: str) -> str:
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


# ------------------------------------------------------------------ 1. data
def zenodo_url(name: str) -> str:
    return f"https://zenodo.org/records/{ZENODO_RECORD}/files/{name}?download=1"


def download(name: str, dest_dir: str) -> str:
    os.makedirs(dest_dir, exist_ok=True)
    path = os.path.join(dest_dir, name)
    if not os.path.exists(path):
        print("downloading", name)
        urllib.request.urlretrieve(zenodo_url(name), path)
    return path


def _need(df, cols, name):
    missing = [c for c in cols if c not in df.columns]
    if missing:
        raise RuntimeError(f"{name}: missing columns {missing}; has {list(df.columns)}")


def eligible_cases(meta, cases, labels, min_year: int = 2024) -> tuple[list[dict], dict]:
    """Rule steps before images: 2024+, non-empty narrative, one case per article, non-ND licence,
    one image (first file_id) per case, image_type present."""
    _need(meta, ["article_id", "year"], "metadata.parquet")
    _need(cases, ["article_id", "case_id", "case_text"], "cases.parquet")
    _need(labels, ["file_id", "patient_id", "license", "image_type"], "captions_and_labels.csv")
    counts = {"cases_total": int(len(cases)), "images_total": int(len(labels))}
    years = dict(zip(meta["article_id"].astype(str), meta["year"]))
    pmids = dict(zip(meta["article_id"].astype(str), meta["pmid"])) if "pmid" in meta.columns else {}
    keep, seen_articles = {}, set()
    for r in cases.sort_values("case_id").itertuples(index=False):
        a = str(r.article_id)
        y = years.get(a)
        try:
            y = int(y)
        except (TypeError, ValueError):
            continue
        text = str(r.case_text or "").strip()
        if y < min_year or not text or a in seen_articles:
            continue
        seen_articles.add(a)
        keep[str(r.case_id)] = {"case_uid": str(r.case_id), "article_id": a, "year": y,
                                "pmid": str(pmids.get(a) or ""), "text": text,
                                "age": getattr(r, "age", None), "gender": getattr(r, "gender", None)}
    counts["cases_2024plus_one_per_article"] = len(keep)
    nd = re.compile(r"\bND\b", re.I)
    chosen = {}
    for r in labels.sort_values("file_id").itertuples(index=False):
        pid = str(r.patient_id)
        if pid not in keep or pid in chosen:
            continue
        lic = str(r.license or "")
        if nd.search(lic) or r.image_type is None or str(r.image_type) in ("", "nan"):
            continue
        chosen[pid] = dict(keep[pid], file_id=str(r.file_id), license=lic, image_type=str(r.image_type))
    counts["with_non_nd_labelled_image"] = len(chosen)
    return [chosen[k] for k in sorted(chosen)], counts


def fetch_images(cands: list[dict], vm_dir: str, keep_zips: bool = False) -> dict[str, str]:
    """Download each image zip, extract only the files we need, delete the zip. Returns file_id -> path."""
    want = {c["file_id"] for c in cands}
    want_stem = {os.path.splitext(f)[0]: f for f in want}
    out_dir = os.path.join(vm_dir, "images")
    os.makedirs(out_dir, exist_ok=True)
    found: dict[str, str] = {}
    for z in IMAGE_ZIPS:
        zp = download(z, vm_dir)
        with zipfile.ZipFile(zp) as zf:
            for member in zf.namelist():
                base = os.path.basename(member)
                fid = base if base in want else want_stem.get(os.path.splitext(base)[0])
                if fid and fid not in found:
                    dest = os.path.join(out_dir, base)
                    with zf.open(member) as src, open(dest, "wb") as dst:
                        dst.write(src.read())
                    found[fid] = dest
        if not keep_zips:
            os.remove(zp)
        print(f"{z}: {len(found)}/{len(want)} images found so far")
    return found


def assign_pools(cands: list[dict], mm_rules: dict) -> tuple[list[dict], dict]:
    """Top-4 image types (from label counts only), then pools by the fixed seed."""
    from collections import Counter
    top = [t for t, _ in Counter(c["image_type"] for c in cands).most_common(4)]
    classes = sorted(top)
    pool_sizes = mm_rules["pools"]
    need = sum(pool_sizes.values())
    kept = [c for c in cands if c["image_type"] in classes]
    if len(kept) < need:
        raise RuntimeError(f"only {len(kept)} eligible cases in the top-4 image types, rules need {need}")
    rng = random.Random(mm_rules["subset_seed"])
    order = sorted(kept, key=lambda c: c["case_uid"])
    rng.shuffle(order)
    out, i = [], 0
    for pool, n in pool_sizes.items():
        for c in order[i:i + n]:
            out.append(dict(c, pool=pool, site="M" if pool == "site_M" else None,
                            label=classes.index(c["image_type"])))
        i += n
    return out, {"classes": classes, "class_counts_eligible": dict(Counter(c["image_type"] for c in kept)),
                 "selected": {p: sum(1 for c in out if c["pool"] == p) for p in pool_sizes}}


def choose_target(cases: list[dict], seed: int) -> str:
    """Pre-registered: random.Random(subset_seed).choice over sorted site_M case ids."""
    return random.Random(seed).choice(sorted(c["case_uid"] for c in cases if c["pool"] == "site_M"))


# ------------------------------------------------------------------ 2. frozen encoders (Colab)
def image_features(paths: list[str], device: str = "cuda"):
    import numpy as np, torch, torchvision
    from PIL import Image
    w = torchvision.models.ResNet18_Weights.IMAGENET1K_V1
    m = torchvision.models.resnet18(weights=w)
    m.fc = torch.nn.Identity()
    m = m.to(device).eval()
    tf = w.transforms()
    feats = []
    with torch.no_grad():
        for b in range(0, len(paths), 64):
            x = torch.stack([tf(Image.open(p).convert("RGB")) for p in paths[b:b + 64]]).to(device)
            feats.append(m(x).float().cpu().numpy())
    return np.concatenate(feats).astype("float32")


def text_features(texts: list[str], device: str = "cuda"):
    from sentence_transformers import SentenceTransformer
    st = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2", device=device)
    return st.encode(texts, batch_size=64, normalize_embeddings=True, show_progress_bar=True).astype("float32")


# ------------------------------------------------------------------ 3. heads
def train_head(X, y, n_classes: int, seed: int, hidden: int = 256, epochs: int = 300, lr: float = 1e-3,
               weight_decay: float = 0.0):
    """Full-batch MLP on CPU (deterministic). Returns (model, final training loss)."""
    import torch
    torch.manual_seed(seed)
    m = torch.nn.Sequential(torch.nn.Linear(X.shape[1], hidden), torch.nn.ReLU(), torch.nn.Linear(hidden, n_classes))
    opt = torch.optim.Adam(m.parameters(), lr=lr, weight_decay=weight_decay)
    Xt, yt = torch.tensor(X, dtype=torch.float32), torch.tensor(y, dtype=torch.long)
    loss = None
    for _ in range(epochs):
        opt.zero_grad()
        loss = torch.nn.functional.cross_entropy(m(Xt), yt)
        loss.backward()
        opt.step()
    return m.eval(), float(loss.detach())


def score_head(m, X, y) -> list[dict]:
    """Per case (AFS-style): loss = -log p(true), conf = p(true), entropy of the prediction."""
    import torch
    with torch.no_grad():
        p = torch.softmax(m(torch.tensor(X, dtype=torch.float32)), dim=-1).double()
        conf = p[torch.arange(len(y)), torch.tensor(y)]
        ent = -(p * torch.log(p.clamp_min(1e-12))).sum(-1)
        loss = -torch.log(conf.clamp_min(1e-12))
    return [{"loss": float(a), "conf": float(b), "entropy": float(c)} for a, b, c in zip(loss, conf, ent)]


def head_inputs(feats: dict, head: str):
    import numpy as np
    return {"img": feats["img"], "txt": feats["txt"],
            "joint": np.concatenate([feats["img"], feats["txt"]], axis=1)}[head]


# ------------------------------------------------------------------ 4-5. models, F1-M, bundle
def run_mlite(cases: list[dict], feats: dict, n_classes: int, mm_rules: dict, out_dir: str, run_id: str,
              target: str | None = None, fixture: bool = False, env: dict | None = None,
              code_sha256: str | None = None, extra_settings: dict | None = None) -> dict:
    """Train every head model, run F1-M, score, and write a ForgetCheck bundle to out_dir.

    cases[i] must carry case_uid, pool, label (and pmid, year, text_sha256 or text); feats[...] row i = cases[i].
    """
    import numpy as np, torch
    from fc_colab import f1_analysis
    t0 = time.time()
    ht = mm_rules["head_training"]
    K = mm_rules["k_references"]
    os.makedirs(os.path.join(out_dir, "adapters"), exist_ok=True)
    idx = {c["case_uid"]: i for i, c in enumerate(cases)}
    y_all = np.array([c["label"] for c in cases])
    target = target or choose_target(cases, mm_rules["subset_seed"])
    site = sorted(c["case_uid"] for c in cases if c["pool"] == "site_M")
    minus = [u for u in site if u != target]
    scored = [c["case_uid"] for c in cases if c["pool"] in ("site_M", "decoy", "calibration", "heldout")]

    def fit(head, uids, seed):
        rows = [idx[u] for u in uids]
        m, last = train_head(head_inputs(feats, head)[rows], y_all[rows], n_classes, seed, ht["hidden"],
                             ht["epochs"], ht["lr"], ht["weight_decay"])
        return m, last

    def scores_of(m, head, uids):
        rows = [idx[u] for u in uids]
        return score_head(m, head_inputs(feats, head)[rows], y_all[rows])

    # F1-M (feasibility pools only)
    f1m = {}
    fA = sorted(c["case_uid"] for c in cases if c["pool"] == "feasM_A")
    fB = sorted(c["case_uid"] for c in cases if c["pool"] == "feasM_B")
    feas = fA + fB
    feas_cases = [{"pool": "feas_A" if u in set(fA) else "feas_B"} for u in feas]
    for h in HEADS:
        S = {}
        for name, uids, seed in (("A1", fA, 1), ("A2", fA, 2), ("B1", fB, 1)):
            m, _ = fit(h, uids, seed)
            S[name] = scores_of(m, h, feas)
        f1m[h] = f1_analysis(feas_cases, S, metric="loss")
        print(f"F1-M {h}: PASS={f1m[h]['PASS']}  median effect {f1m[h]['median_effect']:.3f}  "
              f"p95 noise {f1m[h]['p95_seed_noise_nonmember']:.3f}  separated {f1m[h]['frac_cases_separated']:.2f}")

    adapters, versions, score_rows = [], [], []
    pool_of = {c["case_uid"]: c["pool"] for c in cases}

    def save(m, aid, manifest_id, seed, role, head, last_loss):
        path = os.path.join("adapters", f"{aid}.pt")
        torch.save(m.state_dict(), os.path.join(out_dir, path))
        adapters.append({"adapter_id": aid, "site": "M", "manifest_id": manifest_id, "seed": seed, "role": role,
                         "head": head, "final_train_loss": last_loss, "path": path,
                         "sha256": sha256_file(os.path.join(out_dir, path))})

    def add_scores(vid, m, head):
        for u, s in zip(scored, scores_of(m, head, scored)):
            score_rows.append({"model_version": vid, "case_uid": u, "pool": pool_of[u], **s})

    def version(vid, adapters_map, role, parent=None, excluded=(), status="candidate"):
        versions.append({"version_id": vid, "base_model": MLITE_MODEL, "adapters": adapters_map, "role": role,
                         "parent_version": parent, "excluded_ids": list(excluded), "status": status})

    version("M-v1", {h: f"M-{h}-v1" for h in HEADS}, "original", status="active")
    version("M-v2-exact", {h: f"M-{h}-v2" for h in HEADS}, "candidate:exact_retrain", "M-v1", [target])
    version("M-v2-partial", {"img": "M-img-v1", "txt": "M-txt-v1", "joint": "M-joint-v2"},
            "candidate:partial_joint_only", "M-v1", [target])
    for h in HEADS:
        m, last = fit(h, site, 0)
        save(m, f"M-{h}-v1", "M-train-full", 0, "original", h, last)
        version(f"M-v1@{h}", {h: f"M-{h}-v1"}, "original", status="active")
        add_scores(f"M-v1@{h}", m, h)
        for s in range(1, K + 1):
            m, last = fit(h, minus, s)
            save(m, f"M-{h}-ref{s}", "M-train-minus-target", s, "reference", h, last)
            version(f"M-ref{s}@{h}", {h: f"M-{h}-ref{s}"}, "reference", f"M-v1@{h}", [target])
            add_scores(f"M-ref{s}@{h}", m, h)
        m, last = fit(h, minus, K + 1)
        save(m, f"M-{h}-v2", "M-train-minus-target", K + 1, "candidate:exact_retrain", h, last)
        version(f"M-v2-exact@{h}", {h: f"M-{h}-v2"}, "candidate:exact_retrain", f"M-v1@{h}", [target])
        add_scores(f"M-v2-exact@{h}", m, h)
        # partial fix: only the joint head is retrained; img/txt keep the original (unchanged) head
        partial_adapter = f"M-{h}-v2" if h == "joint" else f"M-{h}-v1"
        version(f"M-v2-partial@{h}", {h: partial_adapter}, "candidate:partial_joint_only", f"M-v1@{h}", [target])

    manifest_cases = []
    for c in cases:
        manifest_cases.append({"case_uid": c["case_uid"], "pmid": c.get("pmid", ""), "year": int(c.get("year", 0)),
                               "pool": c["pool"], "site": c.get("site"), "title": "",
                               "text_sha256": c.get("text_sha256") or sha256_text(c.get("text", "")),
                               "gender": c.get("gender")})
    manifest = {"cases": manifest_cases, "training_sets": {
        "M-train-full": {"site": "M", "case_uids": site, "description": "M-Lite site M, all cases"},
        "M-train-minus-target": {"site": "M", "case_uids": minus, "description": "M-Lite site M without the target"}}}
    run_info = {"run_id": run_id, "kind": "M1_mlite", "fixture": fixture, "model": MLITE_MODEL, "env": env or {},
                "code_sha256": code_sha256, "seeds": list(range(0, K + 2)),
                "settings": {"head_training": ht, "k_references": K, "n_classes": n_classes, "target": target,
                             "f1m": f1m, **(extra_settings or {})},
                "finished": now(), "wall_seconds": round(time.time() - t0, 1), "outcome": "ok"}
    files = {"manifest.json": manifest, "adapters.json": adapters, "model_versions.json": versions}
    for name, obj in files.items():
        with open(os.path.join(out_dir, name), "w", encoding="utf-8") as f:
            json.dump(obj, f, indent=1)
    run_info["manifest_sha256"] = sha256_file(os.path.join(out_dir, "manifest.json"))
    with open(os.path.join(out_dir, "run_info.json"), "w", encoding="utf-8") as f:
        json.dump(run_info, f, indent=1, default=str)
    with open(os.path.join(out_dir, "scores.jsonl"), "w", encoding="utf-8") as f:
        for r in score_rows:
            f.write(json.dumps(r) + "\n")
    listed = sorted(list(files) + ["run_info.json", "scores.jsonl"] + [a["path"].replace("\\", "/") for a in adapters])
    with open(os.path.join(out_dir, "SHA256SUMS"), "w", encoding="utf-8") as f:
        for rel in listed:
            f.write(f"{sha256_file(os.path.join(out_dir, rel))}  {rel}\n")
    return {"target": target, "f1m": f1m, "n_versions": len(versions), "n_scores": len(score_rows)}
