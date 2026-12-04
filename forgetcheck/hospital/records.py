"""The simulated hospital's patient records, built on the real case reports.

Identities are SIMULATED and pseudonymous ("Patient B-07"); no names are invented. Age and sex are as stated in
the case report. Case text comes from the local, gitignored subset file (data/subset_v1.jsonl) and is checked
against the training manifest hash: sha256(format_case(title, text)) == cases.text_sha256, the exact string the
site adapter was trained and scored on (colab/fc_colab.py:format_case).
"""
from __future__ import annotations

import hashlib
import json
import os
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

SITE_NAMES = {"A": "Site A", "B": "Site B", "C": "Site C", "D": "Site D", "M": "Imaging (MultiCaRe)"}
POOL_ROLE = {  # how each experimental pool appears in the hospital (SIMULATED framing of a real split)
    "site_A": "Used to train the Site A adapter", "site_B": "Used to train the Site B adapter",
    "site_C": "Used to train the Site C adapter", "site_D": "Used to train the Site D adapter",
    "site_M": "Used to train the imaging model (M-Lite)",
    "decoy": "Hospital record only: never used for AI training",
    "heldout": "Hospital record only: never used for AI training",
    "calibration": "Hospital record only: never used for AI training",
}
DIRECTORY_POOLS = ("site_A", "site_B", "site_C", "site_D", "decoy", "site_M")


def format_case(title: str, text: str) -> str:
    """Identical to colab/fc_colab.py:format_case (the training and scoring string)."""
    return f"Case report: {title.strip()}\n\n{text.strip()}"


def subset_path() -> Path:
    return Path(os.environ.get("FC_SUBSET", ROOT / "data" / "subset_v1.jsonl"))


@lru_cache(maxsize=1)
def _subset() -> dict[str, dict]:
    p = subset_path()
    if not p.exists():
        return {}
    out = {}
    for line in p.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if r.get("case_uid"):
            out[r["case_uid"]] = r
    return out


def case_text(con, case_uid: str) -> dict | None:
    """{'title', 'text', 'training_string', 'hash_ok', 'age'} or None when the text is not on this laptop."""
    r = _subset().get(case_uid)
    if r is None:
        return None
    row = con.execute("SELECT text_sha256 FROM cases WHERE case_uid = ?", (case_uid,)).fetchone()
    s = format_case(r["title"], r["text"])
    ok = bool(row) and hashlib.sha256(s.encode("utf-8")).hexdigest() == row["text_sha256"]
    age = None
    if r.get("age"):
        try:
            age = f"{int(r['age'][0][0])} {r['age'][0][1]}s" if r["age"][0][1] != "year" else f"{int(r['age'][0][0])}"
        except (TypeError, ValueError, IndexError):
            age = None
    return {"title": r["title"], "text": r["text"], "training_string": s, "hash_ok": ok, "age": age}


def _label_map(con) -> dict[str, str]:
    labels = {}
    for pool in DIRECTORY_POOLS:
        prefix = pool.split("_")[1] if pool.startswith("site_") else "R"
        rows = con.execute("SELECT case_uid FROM cases WHERE pool = ? ORDER BY case_uid", (pool,)).fetchall()
        for i, r in enumerate(rows, 1):
            labels[r["case_uid"]] = f"Patient {prefix}-{i:03d}"
    return labels


def patient_label(con, case_uid: str) -> str:
    return _label_map(con).get(case_uid, f"Case {case_uid}")


def directory(con) -> list[dict]:
    labels = _label_map(con)
    sub = _subset()
    excluded = {r["case_uid"] for r in con.execute("SELECT case_uid FROM exclusions")}
    requested = {}
    for r in con.execute("SELECT request_id, json FROM requests"):
        for t in json.loads(r["json"]).get("target_ids", []):
            requested.setdefault(t, []).append(r["request_id"])
    rows = []
    q = ",".join("?" * len(DIRECTORY_POOLS))
    order = {p: i for i, p in enumerate(DIRECTORY_POOLS)}
    found = con.execute(f"SELECT case_uid, pmid, year, pool, site, gender FROM cases WHERE pool IN ({q})",
                        DIRECTORY_POOLS).fetchall()
    for r in sorted(found, key=lambda r: (order[r["pool"]], labels.get(r["case_uid"], ""))):
        s = sub.get(r["case_uid"], {})
        age = s.get("age")
        rows.append({
            "patient": labels.get(r["case_uid"], r["case_uid"]),
            "case_uid": r["case_uid"],
            "site": SITE_NAMES.get(r["site"] or "", "—"),
            "sex": {"M": "Male", "F": "Female"}.get(r["gender"], r["gender"] or "—"),
            "age": int(age[0][0]) if age and age[0][1] == "year" else None,
            "year": r["year"],
            "title": s.get("title", ""),
            "ai_use": POOL_ROLE.get(r["pool"], r["pool"]),
            "requests": ", ".join(requested.get(r["case_uid"], [])),
            "record": "Erased" if r["case_uid"] in excluded else "Active",
        })
    return rows


def case_row(con, case_uid: str) -> dict | None:
    r = con.execute("SELECT * FROM cases WHERE case_uid = ?", (case_uid,)).fetchone()
    return dict(r) if r else None
