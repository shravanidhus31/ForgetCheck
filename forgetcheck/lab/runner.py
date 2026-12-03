"""Audit Challenge Lab. Owner: fourth member (option A).
lab/cases.yaml lists each planted case and its expected verdict, committed BEFORE the verifier runs."""
from __future__ import annotations

from forgetcheck._todo import todo


def run_lab(con) -> list[dict]:
    """For each case: call verifier.engine.verify, compare with expected, return rows for page 6."""
    todo("M4", "run_lab")
