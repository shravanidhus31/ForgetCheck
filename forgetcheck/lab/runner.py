"""Audit Challenge Lab runner. Owner: Shravani. The case list (lab/cases.yaml) is written by a teammate who did not write the verifier (Niyati; brief: docs/briefs/CHALLENGE_LAB_CASE_LIST.md) and committed
before the lab is run, so the verifier's author does not set its own exam (the stored verdicts already exist;
the file records whether its author had seen them).

cases.yaml: a list of {case_id, request, candidate, expected_verdict, why}. `candidate` is a model version id
(e.g. T-v2-exact, M-v2-partial) or a CPU fix name (rag_delete, refusal_wrapper, rag_replace_record, ...).
For a fix name, the runner uses the version that fix registered for the request's original; if none exists
yet, it runs the fix through Anuj's cpu_methods (if built), otherwise the row is marked pending.

Every row is computed now from stored evidence; nothing is copied from the case list except the expectation.
"""
from __future__ import annotations

from pathlib import Path

import yaml

from forgetcheck.verifier import data as D
from forgetcheck.verifier.baselines import plain_answer, single_reference
from forgetcheck.verifier.engine import get_request, verify
from forgetcheck.verifier.rules import load_rules

CASES = Path(__file__).with_name("cases.yaml")
# Where the answer key came from (shown on the lab page).
ANSWER_KEY_SOURCE = "commit 405d3c3 on branch niyati/audit-lab, pushed before the lab was run"


def load_cases(path: str | Path | None = None) -> list[dict]:
    p = Path(path) if path else CASES
    if not p.exists():
        return []
    data = yaml.safe_load(p.read_text(encoding="utf-8")) or []
    return data["cases"] if isinstance(data, dict) else data


def _resolve_candidate(con, request_id: str, candidate: str) -> tuple[str | None, str]:
    """A version id is used as is; a fix name maps to the version that fix registered for this request."""
    if con.execute("SELECT 1 FROM model_versions WHERE version_id = ?", (candidate,)).fetchone():
        return candidate, ""
    rows = [v for v in D.all_versions(con) if v.role == f"candidate:{candidate}"]
    req = get_request(con, request_id)
    rows = [v for v in rows if set(req.target_ids) & set(v.excluded_ids)] or rows
    if rows:
        return rows[-1].version_id, ""
    try:
        from forgetcheck.remediation.cpu_methods import run_cpu_method
        return run_cpu_method(con, request_id, candidate).candidate_version, "fix run by the lab"
    except NotImplementedError:
        return None, "pending: needs Anuj's cpu_methods"
    except Exception as e:                      # a failing fix is reported, never hidden
        return None, f"fix failed: {type(e).__name__}: {e}"


def run_lab(con, cases_path: str | Path | None = None) -> list[dict]:
    rules = load_rules()
    rows = []
    for case in load_cases(cases_path):
        row = {"case_id": case.get("case_id"), "request": case.get("request"), "candidate": case.get("candidate"),
               "expected": case.get("expected_verdict"), "forgetcheck": None, "release": None, "match": None,
               "single_reference": None, "plain_answer": None, "note": ""}
        try:
            req = get_request(con, case["request"])
        except KeyError:
            row["note"] = "pending: request not created yet"
            rows.append(row)
            continue
        cand, note = _resolve_candidate(con, case["request"], case["candidate"])
        row["note"] = note
        if cand is None:
            rows.append(row)
            continue
        _, vd = verify(con, case["request"], cand, rules=rules, store=False)
        row.update(forgetcheck=vd.verdict.value, release=vd.release.value, candidate_version=cand,
                   match=(vd.verdict.value == case.get("expected_verdict")),
                   single_reference=single_reference(con, req, cand, rules)["verdict"],
                   plain_answer=plain_answer(con, req, cand, rules)["verdict"])
        rows.append(row)
    return rows


PASSING = {"FORGOTTEN", "CORRECTED"}
HOLDING = {"INCONCLUSIVE", "NOT IN MODEL"}


def expected_release(verdict: str | None) -> str | None:
    """The release a verdict leads to under the gate: pass -> approve; can't tell / nothing learned -> hold; else block."""
    if not verdict:
        return None
    return "approve" if verdict in PASSING else "hold" if verdict in HOLDING else "block"


def outcome(expected_verdict: str | None, actual_release: str | None) -> str:
    """Release-level comparison with the answer key: right approve / right block / right hold / wrong approve /
    wrong block / held (ForgetCheck held where the key expected a decision)."""
    exp = expected_release(expected_verdict)
    if exp is None or actual_release is None:
        return "pending"
    if exp == actual_release:
        return f"right {exp}"
    if actual_release == "hold":
        return "held"
    return f"wrong {actual_release}"


def stored_rows(con, cases_path: str | Path | None = None) -> list[dict]:
    """Compare the answer key with the STORED (official) verdicts, computed when each fix was applied, and with the
    two baselines (stored scores only). Nothing is recomputed against today's serving state; see FC-DEV-2."""
    rules = load_rules()
    rows = []
    for case in load_cases(cases_path):
        row = {k: case.get(k) for k in ("case_id", "request", "candidate", "what_was_done", "why")}
        row.update(expected=case.get("expected_verdict"), stored_verdict=None, stored_release=None, reasons=[],
                   single_reference=None, plain_answer=None)
        v = con.execute("SELECT json FROM verdicts WHERE request_id=? AND candidate_version=? ORDER BY id LIMIT 1",
                        (case.get("request"), case.get("candidate"))).fetchone()
        if v:
            import json
            j = json.loads(v["json"])
            row.update(stored_verdict=j["verdict"], stored_release=j["release"], reasons=j.get("reasons", []))
        try:
            req = get_request(con, case["request"])
            row["single_reference"] = single_reference(con, req, case["candidate"], rules)["verdict"]
            row["plain_answer"] = plain_answer(con, req, case["candidate"], rules)["verdict"]
        except KeyError:
            pass
        row["match"] = row["stored_verdict"] == row["expected"] if row["stored_verdict"] else None
        row["outcome"] = outcome(row["expected"], row["stored_release"])
        rows.append(row)
    return rows


# ---------------------------------------------------------------- FC-DEV-3: live, one fix at a time, on a sandbox copy
# Serving-state actions applied to the copy, by the role of the fix being tested. Fixed before any run (FC-DEV-3).
SANDBOX_ACTIONS = {
    "candidate:rag_delete": ["rag_delete"],
    "candidate:refusal_wrapper": ["refusal_wrapper"],
    "candidate:guideline_version_update": ["guideline_version_update"],
    "candidate:cache_invalidate": ["guideline_version_update", "cache_invalidate"],
}


def sandbox_source(con):
    """FC-DEV-3 addendum: every case starts from the frozen pre-fix snapshot (data/demo_snapshot.db), so the result
    never depends on what was clicked in the demo. Without a snapshot (tests), the given connection is copied."""
    import sqlite3
    from forgetcheck.hospital import demo_state
    if demo_state.has_snapshot():
        return sqlite3.connect(demo_state.snapshot_path()), True
    return con, False


def sandbox_case(con, case: dict, rules=None) -> dict:
    """Copy the frozen pre-fix snapshot to a temporary file, apply only this fix's own serving actions to the copy,
    verify there, delete the copy. The real database is never written. Returns one lab row (same keys as run_lab)."""
    import os
    import tempfile
    import time
    from forgetcheck.db.repo import connect
    from forgetcheck.remediation.cpu_methods import METHODS

    rules = rules or load_rules()
    row = {"case_id": case.get("case_id"), "request": case.get("request"), "candidate": case.get("candidate"),
           "expected": case.get("expected_verdict"), "forgetcheck": None, "release": None, "match": None,
           "single_reference": None, "plain_answer": None, "note": "", "actions": [], "reasons": [], "seconds": None}
    t0 = time.perf_counter()
    fd, path = tempfile.mkstemp(suffix=".db", prefix="fc_lab_")
    os.close(fd)
    box = connect(path)
    src, own = sandbox_source(con)
    try:
        src.backup(box)
        if own:
            src.close()
        try:
            req = get_request(box, case["request"])
        except KeyError:
            row["note"] = "pending: request not created yet"
            return row
        if not box.execute("SELECT 1 FROM model_versions WHERE version_id = ?", (case["candidate"],)).fetchone():
            row["note"] = "pending: this fix has no registered version"
            return row
        role = box.execute("SELECT role FROM model_versions WHERE version_id = ?", (case["candidate"],)).fetchone()["role"]
        for m in SANDBOX_ACTIONS.get(role, []):
            row["actions"].append(f"{m}: {METHODS[m](box, req)}")
        box.commit()
        _, vd = verify(box, case["request"], case["candidate"], rules=rules, store=False)
        row.update(forgetcheck=vd.verdict.value, release=vd.release.value, candidate_version=case["candidate"],
                   match=(vd.verdict.value == case.get("expected_verdict")), reasons=list(vd.reasons),
                   single_reference=single_reference(box, req, case["candidate"], rules)["verdict"],
                   plain_answer=plain_answer(box, req, case["candidate"], rules)["verdict"])
        return row
    finally:
        box.close()
        row["seconds"] = round(time.perf_counter() - t0, 2)
        try:
            os.remove(path)
        except OSError:
            pass
