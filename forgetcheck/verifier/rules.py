"""Load the pre-registered rules. The sha256 of the exact file bytes goes into every Evidence and Verdict."""
from __future__ import annotations

import hashlib
from pathlib import Path

import yaml

RULES_PATH = Path(__file__).resolve().parents[2] / "rules" / "rules_mvp.yaml"


class Rules(dict):
    sha256: str = ""
    path: str = ""


def load_rules(path: str | Path | None = None) -> Rules:
    p = Path(path) if path else RULES_PATH
    raw = p.read_bytes()
    r = Rules(yaml.safe_load(raw.decode("utf-8")))
    r.sha256 = hashlib.sha256(raw).hexdigest()
    r.path = str(p)
    return r
