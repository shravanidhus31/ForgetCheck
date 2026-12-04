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
# Designs (rules: multimodal.ladder). A = classify (owner's choice); B = match (fallback, per-patient by design).
DESIGNS = {
    "A": {"kind": "classify", "heads": ("img", "txt", "joint"), "prefix": "M", "partial_retrains": ("joint",)},
    "B": {"kind": "match", "heads": ("img", "txt"), "prefix": "MB", "partial_retrains": ("img",)},
}
TAU = 0.07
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


def _as_dict(v) -> dict:
    """A nested cell (dict, JSON string, pyarrow/numpy struct) as a plain dict."""
    if v is None:
        return {}
    if isinstance(v, dict):
        return v
    if isinstance(v, str):
        try:
            v = json.loads(v)
            return v if isinstance(v, dict) else {}
        except ValueError:
            return {}
    if hasattr(v, "items"):
        return dict(v.items())
    try:
        return dict(v)
    except (TypeError, ValueError):
        return {}


def _as_list(v) -> list:
    if v is None:
        return []
    if isinstance(v, str):
        try:
            v = json.loads(v)
        except ValueError:
            return []
    if isinstance(v, dict):
        return [v]
    try:
        return list(v)
    except TypeError:
        return []


def _year_of(d: dict):
    for k in ("year", "publication_year", "pub_year"):
        if d.get(k) not in (None, ""):
            return d[k]
    for k in ("publication_date", "pub_date", "date", "epub_date"):
        m = re.search(r"(19|20)\d{2}", str(d.get(k) or ""))
        if m:
            return int(m.group(0))
    return None


def flatten_meta(meta):
    """MultiCaRe v3.0.1 ships metadata as (article_id, article_metadata{...}); older versions as flat columns."""
    import pandas as pd
    if "year" in meta.columns:
        return meta
    if "article_metadata" not in meta.columns:
        raise RuntimeError(f"metadata.parquet: unknown layout {list(meta.columns)}")
    first = _as_dict(meta["article_metadata"].iloc[0])
    print("article_metadata keys:", sorted(first))
    rows = []
    for a, m in zip(meta["article_id"], meta["article_metadata"]):
        d = _as_dict(m)
        rows.append({"article_id": str(a), "year": _year_of(d), "pmid": d.get("pmid") or d.get("PMID"),
                     "license": d.get("license")})
    out = pd.DataFrame(rows)
    print("years found for", int(out["year"].notna().sum()), "of", len(out), "articles")
    return out


def flatten_cases(cases):
    """MultiCaRe v3.0.1 ships cases as (cases[list of {...}], article_id); older versions as one row per case."""
    import pandas as pd
    if "case_id" in cases.columns:
        return cases
    if "cases" not in cases.columns:
        raise RuntimeError(f"cases.parquet: unknown layout {list(cases.columns)}")
    first = next((c for c in (_as_list(x) for x in cases["cases"]) if c), [])
    print("case keys:", sorted(_as_dict(first[0])) if first else "none")
    rows = []
    for a, lst in zip(cases["article_id"], cases["cases"]):
        for c in _as_list(lst):
            d = _as_dict(c)
            rows.append({"article_id": str(a), "case_id": d.get("case_id") or d.get("id"),
                         "case_text": d.get("case_text") or d.get("text") or "",
                         "age": d.get("age"), "gender": d.get("gender")})
    out = pd.DataFrame(rows)
    print("cases after unpacking:", len(out))
    return out


def eligible_cases(meta, cases, labels, min_year: int = 2024) -> tuple[list[dict], dict]:
    """Rule steps before images: 2024+, non-empty narrative, one case per article, non-ND licence,
    one image per case (the first by file NAME, column `file`; `file_id` is only a row key), image_type present.
    Accepts the flat and the nested (v3.0.1) layouts."""
    meta, cases = flatten_meta(meta), flatten_cases(cases)
    _need(meta, ["article_id", "year"], "metadata.parquet")
    _need(cases, ["article_id", "case_id", "case_text"], "cases.parquet")
    _need(labels, ["file_id", "file", "patient_id", "license", "image_type"], "captions_and_labels.csv")
    counts = {"cases_total": int(len(cases)), "images_total": int(len(labels))}
    years = dict(zip(meta["article_id"].astype(str), meta["year"]))
    def _pmid(v) -> str:                      # pandas turns PMIDs into floats when some are missing
        try:
            f = float(v)
        except (TypeError, ValueError):
            return str(v or "")
        return "" if f != f else str(int(f))  # NaN -> ""
    pmids = ({a: _pmid(v) for a, v in zip(meta["article_id"].astype(str), meta["pmid"])}
             if "pmid" in meta.columns else {})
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
                                "pmid": pmids.get(a, ""), "text": text,
                                "age": getattr(r, "age", None), "gender": getattr(r, "gender", None)}
    counts["cases_2024plus_one_per_article"] = len(keep)
    nd = re.compile(r"\bND\b", re.I)
    chosen = {}
    for r in labels.sort_values("file").itertuples(index=False):      # rules: first image file by file name
        pid = str(r.patient_id)
        if pid not in keep or pid in chosen:
            continue
        lic = str(r.license or "")
        fname = str(r.file or "").strip()
        if nd.search(lic) or r.image_type is None or str(r.image_type) in ("", "nan") or fname in ("", "nan"):
            continue
        chosen[pid] = dict(keep[pid], file_id=str(r.file_id), file=fname, license=lic, image_type=str(r.image_type))
    counts["with_non_nd_labelled_image"] = len(chosen)
    return [chosen[k] for k in sorted(chosen)], counts


def fetch_images(cands: list[dict], vm_dir: str, keep_zips: bool = False) -> dict[str, str]:
    """Download each image zip, extract only the files we need, delete the zip. Returns file NAME -> local path.

    The labels table names each image in `file` (e.g. PMC10000323_..._undivided_1_1.jpg); inside the zips it sits at
    f"{file[:4]}/{file[:5]}/<name>" and v3.0.1 stores it as .webp, so files are matched on the name without its
    extension. Fails loudly if a zip yields nothing for files that belong to it."""
    stem = lambda f: os.path.splitext(os.path.basename(f))[0]
    want = {stem(c["file"]): c["file"] for c in cands}
    out_dir = os.path.join(vm_dir, "images")
    os.makedirs(out_dir, exist_ok=True)
    found: dict[str, str] = {}
    for z in IMAGE_ZIPS:
        expected = sum(1 for f in want.values() if f[:4] == z[:-4])   # PMC1.zip holds the files starting "PMC1"
        if not expected:
            continue
        zp = download(z, vm_dir)
        before = len(found)
        with zipfile.ZipFile(zp) as zf:
            for member in zf.namelist():
                if member.endswith("/"):
                    continue
                f = want.get(stem(member))
                if f and f not in found:
                    dest = os.path.join(out_dir, os.path.basename(member))
                    with zf.open(member) as src, open(dest, "wb") as dst:
                        dst.write(src.read())
                    found[f] = dest
        if not keep_zips:
            os.remove(zp)
        print(f"{z}: {len(found) - before}/{expected} wanted images found; {len(found)}/{len(want)} so far")
        if len(found) == before:
            raise RuntimeError(f"{z}: none of the {expected} wanted images matched a file in the zip; "
                               "check the `file` names against the zip members")
    return found


def image_ok(path: str) -> bool:
    """A case counts as 'with image' only if its file opens as an image (rules: image file present)."""
    try:
        from PIL import Image
        with Image.open(path) as im:
            im.convert("RGB").load()
        return True
    except Exception:
        return False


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


# ------------------------------------------------------------------ 3b. matching heads (design B)
def _unit(X):
    import numpy as np
    return X / np.clip(np.linalg.norm(X, axis=1, keepdims=True), 1e-12, None)


def train_match_head(src, dst, seed: int, hidden: int = 256, epochs: int = 300, lr: float = 1e-3,
                     weight_decay: float = 0.0, tau: float = TAU):
    """Maps one modality into the other's (unit-normalised) feature space; InfoNCE over the training pairs."""
    import torch
    torch.manual_seed(seed)
    m = torch.nn.Sequential(torch.nn.Linear(src.shape[1], hidden), torch.nn.ReLU(), torch.nn.Linear(hidden, dst.shape[1]))
    opt = torch.optim.Adam(m.parameters(), lr=lr, weight_decay=weight_decay)
    X, Y = torch.tensor(src, dtype=torch.float32), torch.tensor(_unit(dst), dtype=torch.float32)
    tgt = torch.arange(len(X))
    loss = None
    for _ in range(epochs):
        opt.zero_grad()
        P = torch.nn.functional.normalize(m(X), dim=1)
        loss = torch.nn.functional.cross_entropy(P @ Y.T / tau, tgt)
        loss.backward()
        opt.step()
    return m.eval(), float(loss.detach())


def score_match_head(m, src_rows, own_dst_rows, distract_dst, distract_ids, row_ids, tau: float = TAU) -> list[dict]:
    """Per case: candidates = own partner + every fixed distractor except itself.
    loss = -log p(own partner), conf = p(own partner), entropy over the candidates."""
    import numpy as np, torch
    with torch.no_grad():
        P = torch.nn.functional.normalize(m(torch.tensor(src_rows, dtype=torch.float32)), dim=1).double().numpy()
    own, dis = _unit(own_dst_rows).astype("float64"), _unit(distract_dst).astype("float64")
    out = []
    for k, rid in enumerate(row_ids):
        keep = [j for j, d in enumerate(distract_ids) if d != rid]
        logits = np.concatenate([[own[k] @ P[k]], dis[keep] @ P[k]]) / tau
        logits -= logits.max()
        p = np.exp(logits) / np.exp(logits).sum()
        out.append({"loss": float(-np.log(max(p[0], 1e-12))), "conf": float(p[0]),
                    "entropy": float(-(p * np.log(np.clip(p, 1e-12, None))).sum())})
    return out


# ------------------------------------------------------------------ 4. one design = how to fit and score a head
class Design:
    def __init__(self, name: str, cases: list[dict], feats: dict, n_classes: int, mm_rules: dict):
        self.name, self.spec = name, DESIGNS[name]
        self.heads, self.prefix = self.spec["heads"], self.spec["prefix"]
        self.cases, self.feats, self.n_classes = cases, feats, n_classes
        self.idx = {c["case_uid"]: i for i, c in enumerate(cases)}
        import numpy as np
        self.y = np.array([c["label"] for c in cases])
        self.ht = mm_rules["head_training"]
        self.distract = sorted(c["case_uid"] for c in cases if c["pool"] == "heldout")

    def _rows(self, uids):
        return [self.idx[u] for u in uids]

    def _src_dst(self, head):
        if self.spec["kind"] == "classify":
            return head_inputs(self.feats, head), None
        return (self.feats["img"], self.feats["txt"]) if head == "img" else (self.feats["txt"], self.feats["img"])

    def fit(self, head, uids, seed):
        r, ht = self._rows(uids), self.ht
        src, dst = self._src_dst(head)
        if self.spec["kind"] == "classify":
            return train_head(src[r], self.y[r], self.n_classes, seed, ht["hidden"], ht["epochs"], ht["lr"],
                              ht["weight_decay"])
        return train_match_head(src[r], dst[r], seed, ht["hidden"], ht["epochs"], ht["lr"], ht["weight_decay"])

    def score(self, m, head, uids):
        r = self._rows(uids)
        src, dst = self._src_dst(head)
        if self.spec["kind"] == "classify":
            return score_head(m, src[r], self.y[r])
        dr = self._rows(self.distract)
        return score_match_head(m, src[r], dst[r], dst[dr], self.distract, uids)


def f1m(design: Design) -> dict:
    """F1-M (same rule as F1, per head) on the feasibility pools only."""
    from fc_colab import f1_analysis
    fA = sorted(c["case_uid"] for c in design.cases if c["pool"] == "feasM_A")
    fB = sorted(c["case_uid"] for c in design.cases if c["pool"] == "feasM_B")
    feas, setA = fA + fB, set(fA)
    feas_cases = [{"pool": "feas_A" if u in setA else "feas_B"} for u in feas]
    out = {}
    for h in design.heads:
        S = {name: design.score(design.fit(h, uids, seed)[0], h, feas)
             for name, uids, seed in (("A1", fA, 1), ("A2", fA, 2), ("B1", fB, 1))}
        out[h] = f1_analysis(feas_cases, S, metric="loss")
        print(f"F1-M design {design.name} head {h}: PASS={out[h]['PASS']}  median effect {out[h]['median_effect']:.3f}"
              f"  p95 noise {out[h]['p95_seed_noise_nonmember']:.3f}  separated {out[h]['frac_cases_separated']:.2f}")
    return out


def choose_design(cases, feats, n_classes, mm_rules) -> tuple[str, dict]:
    """The pre-registered ladder: A if every A head passes F1-M; else B if every B head passes; else A."""
    ladder = {"A": f1m(Design("A", cases, feats, n_classes, mm_rules))}
    if all(r["PASS"] for r in ladder["A"].values()):
        return "A", ladder
    ladder["B"] = f1m(Design("B", cases, feats, n_classes, mm_rules))
    if all(r["PASS"] for r in ladder["B"].values()):
        return "B", ladder
    return "A", ladder


# ------------------------------------------------------------------ 5. models and bundle
def run_mlite(cases: list[dict], feats: dict, n_classes: int, mm_rules: dict, out_dir: str, run_id: str,
              target: str | None = None, fixture: bool = False, env: dict | None = None,
              code_sha256: str | None = None, extra_settings: dict | None = None,
              design: str | None = None, ladder: dict | None = None) -> dict:
    """Train every head model of the chosen design, score, and write a ForgetCheck bundle to out_dir.

    design=None runs the pre-registered ladder (choose_design). cases[i] carries case_uid, pool, label
    (and pmid, year, text_sha256 or text); feats["img"/"txt"] row i = cases[i].
    """
    import torch
    t0 = time.time()
    if design is None:
        design, ladder = choose_design(cases, feats, n_classes, mm_rules)
    elif ladder is None:
        ladder = {design: f1m(Design(design, cases, feats, n_classes, mm_rules))}
    D = Design(design, cases, feats, n_classes, mm_rules)
    P, K = D.prefix, mm_rules["k_references"]
    os.makedirs(os.path.join(out_dir, "adapters"), exist_ok=True)
    target = target or choose_target(cases, mm_rules["subset_seed"])
    site = sorted(c["case_uid"] for c in cases if c["pool"] == "site_M")
    minus = [u for u in site if u != target]
    scored = [c["case_uid"] for c in cases if c["pool"] in ("site_M", "decoy", "calibration", "heldout")]
    pool_of = {c["case_uid"]: c["pool"] for c in cases}
    adapters, versions, score_rows = [], [], []

    def save(m, aid, manifest_id, seed, role, head, last_loss):
        path = f"adapters/{aid}.pt"
        torch.save(m.state_dict(), os.path.join(out_dir, path))
        adapters.append({"adapter_id": aid, "site": "M", "manifest_id": manifest_id, "seed": seed, "role": role,
                         "head": head, "final_train_loss": last_loss, "path": path,
                         "sha256": sha256_file(os.path.join(out_dir, path))})

    def add_scores(vid, m, head):
        for u, sc in zip(scored, D.score(m, head, scored)):
            score_rows.append({"model_version": vid, "case_uid": u, "pool": pool_of[u], **sc})

    def version(vid, amap, role, parent=None, excluded=(), status="candidate"):
        versions.append({"version_id": vid, "base_model": f"{MLITE_MODEL} [design {design}]", "adapters": amap,
                         "role": role, "parent_version": parent, "excluded_ids": list(excluded), "status": status})

    part = D.spec["partial_retrains"]
    version(f"{P}-v1", {h: f"{P}-{h}-v1" for h in D.heads}, "original", status="active")
    version(f"{P}-v2-exact", {h: f"{P}-{h}-v2" for h in D.heads}, "candidate:exact_retrain", f"{P}-v1", [target])
    version(f"{P}-v2-partial", {h: f"{P}-{h}-v2" if h in part else f"{P}-{h}-v1" for h in D.heads},
            "candidate:partial_" + "_".join(part) + "_only", f"{P}-v1", [target])
    for h in D.heads:
        m, last = D.fit(h, site, 0)
        save(m, f"{P}-{h}-v1", "M-train-full", 0, "original", h, last)
        version(f"{P}-v1@{h}", {h: f"{P}-{h}-v1"}, "original", status="active")
        add_scores(f"{P}-v1@{h}", m, h)
        for s in range(1, K + 1):
            m, last = D.fit(h, minus, s)
            save(m, f"{P}-{h}-ref{s}", "M-train-minus-target", s, "reference", h, last)
            version(f"{P}-ref{s}@{h}", {h: f"{P}-{h}-ref{s}"}, "reference", f"{P}-v1@{h}", [target])
            add_scores(f"{P}-ref{s}@{h}", m, h)
        m, last = D.fit(h, minus, K + 1)
        save(m, f"{P}-{h}-v2", "M-train-minus-target", K + 1, "candidate:exact_retrain", h, last)
        version(f"{P}-v2-exact@{h}", {h: f"{P}-{h}-v2"}, "candidate:exact_retrain", f"{P}-v1@{h}", [target])
        add_scores(f"{P}-v2-exact@{h}", m, h)
        version(f"{P}-v2-partial@{h}", {h: f"{P}-{h}-v2" if h in part else f"{P}-{h}-v1"},
                "candidate:partial_" + "_".join(part) + "_only", f"{P}-v1@{h}", [target])

    manifest_cases = [{"case_uid": c["case_uid"], "pmid": c.get("pmid", ""), "year": int(c.get("year", 0)),
                       "pool": c["pool"], "site": c.get("site"), "title": "",
                       "text_sha256": c.get("text_sha256") or sha256_text(c.get("text", "")),
                       "gender": c.get("gender")} for c in cases]
    manifest = {"cases": manifest_cases, "training_sets": {
        "M-train-full": {"site": "M", "case_uids": site, "description": "M-Lite site M, all cases"},
        "M-train-minus-target": {"site": "M", "case_uids": minus, "description": "M-Lite site M without the target"}}}
    run_info = {"run_id": run_id, "kind": "M1_mlite", "fixture": fixture, "model": f"{MLITE_MODEL} [design {design}]",
                "env": env or {}, "code_sha256": code_sha256, "seeds": list(range(0, K + 2)),
                "settings": {"design": design, "design_spec": {k: list(v) if isinstance(v, tuple) else v
                                                               for k, v in D.spec.items()},
                             "head_training": mm_rules["head_training"], "k_references": K, "n_classes": n_classes,
                             "target": target, "f1m": ladder[design], "f1m_ladder": ladder, **(extra_settings or {})},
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
    listed = sorted(list(files) + ["run_info.json", "scores.jsonl"] + [a["path"] for a in adapters])
    with open(os.path.join(out_dir, "SHA256SUMS"), "w", encoding="utf-8") as f:
        for rel in listed:
            f.write(f"{sha256_file(os.path.join(out_dir, rel))}  {rel}\n")
    return {"design": design, "target": target, "ladder": ladder, "n_versions": len(versions),
            "n_scores": len(score_rows), "prefix": P}
