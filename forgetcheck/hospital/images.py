"""Figures for the imaging records (MultiCaRe cases). Shown only if the file is on this laptop AND its licence was
checked: data/images/index.json lists {case_uid: {file, caption, caption_short, licence, licence_line, source_url}}.
Entries without a confirmed licence are never shown."""
from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def images_dir() -> Path:
    return Path(os.environ.get("FC_IMAGES", ROOT / "data" / "images"))


def _index() -> dict:
    p = images_dir() / "index.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def image_for(case_uid: str) -> dict | None:
    e = _index().get(case_uid)
    if not e or not e.get("licence_confirmed"):
        return None
    path = images_dir() / e["file"]
    return {**e, "path": str(path)} if path.exists() else None


def caption_for(case_uid: str) -> str | None:
    e = _index().get(case_uid)
    return e.get("caption") if e else None


ALLOWED_LICENCES = {"CC BY", "CC0", "CC BY-SA", "CC BY-NC", "CC BY-NC-SA", "CC BY-ND", "CC BY-NC-ND"}


def build_index(subset_jsonl: str, src_dir: str, pool: str = "site_M") -> int:
    """Copy the figures of one pool into data/images and write index.json. A figure is marked
    licence_confirmed only when its per-item licence (from MultiCaRe v3.0.1) is a Creative Commons licence;
    every entry carries its own attribution line. Non-commercial academic display only."""
    import shutil
    out = images_dir()
    out.mkdir(parents=True, exist_ok=True)
    index, n = {}, 0
    for line in Path(subset_jsonl).read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if r.get("pool") != pool or not r.get("file"):
            continue
        src = Path(src_dir) / r["file"]
        if not src.exists():
            continue
        shutil.copy2(src, out / r["file"])
        lic = (r.get("license") or "").strip()
        index[r["case_uid"]] = {
            "file": r["file"],
            "caption_short": f"{r.get('image_type', 'figure').capitalize()} figure from the published case report",
            "licence": lic,
            "licence_confirmed": lic in ALLOWED_LICENCES,
            "licence_line": (f"Figure: PMC article {r.get('article_id')} (PMID {r.get('pmid')}), licence {lic}, "
                             f"via MultiCaRe v3.0.1 (Zenodo 20416562). Shown unmodified for non-commercial "
                             f"academic demonstration."),
            "source_url": f"https://pmc.ncbi.nlm.nih.gov/articles/{r.get('article_id')}/",
            "image_type": r.get("image_type"),
        }
        n += 1
    (out / "index.json").write_text(json.dumps(index, indent=1), encoding="utf-8")
    return n


if __name__ == "__main__":
    import sys
    print(build_index(sys.argv[1], sys.argv[2]), "figures indexed")
