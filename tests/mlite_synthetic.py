"""Synthetic (FIXTURE) features for testing the M-Lite pipeline end to end. Made-up numbers only."""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "colab"))

POOLS = {"feasM_A": 40, "feasM_B": 40, "site_M": 60, "decoy": 20, "calibration": 20, "heldout": 10}


def make(seed=0, n_classes=4, d_img=32, d_txt=16, flip=0.25, signal=1.0):
    """Features = class centre + noise; a share of labels is flipped so members must be memorised."""
    rng = np.random.default_rng(seed)
    n = sum(POOLS.values())
    true = rng.integers(0, n_classes, n)
    ci, ct = rng.normal(0, 1, (n_classes, d_img)), rng.normal(0, 1, (n_classes, d_txt))
    img = signal * ci[true] + rng.normal(0, 1, (n, d_img))
    txt = signal * ct[true] + rng.normal(0, 1, (n, d_txt))
    label = np.where(rng.random(n) < flip, rng.integers(0, n_classes, n), true)
    cases, i = [], 0
    for pool, k in POOLS.items():
        for _ in range(k):
            cases.append({"case_uid": f"MMFIX-{i:03d}", "pool": pool, "site": "M" if pool == "site_M" else None,
                          "label": int(label[i]), "pmid": "", "year": 2024, "text": f"FIXTURE case {i}",
                          "flipped": bool(label[i] != true[i])})
            i += 1
    return cases, {"img": img.astype("float32"), "txt": txt.astype("float32")}, n_classes


def rules(load_rules):
    r = load_rules()
    mm = dict(r["multimodal"])
    mm["pools"] = POOLS
    return r, mm
