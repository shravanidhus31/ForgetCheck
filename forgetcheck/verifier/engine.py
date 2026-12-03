"""ForgetCheck verifier entry point. Owner: Shravani (replace checks with Anuj).
Reads thresholds only from rules/rules_mvp.yaml; its sha256 goes into every Evidence and Verdict."""
from __future__ import annotations

from forgetcheck._todo import todo
from forgetcheck.contracts import Evidence, Verdict


def verify(con, request_id: str, candidate_version: str) -> tuple[Evidence, Verdict]:
    todo("Shravani", "verify")
