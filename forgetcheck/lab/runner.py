"""Audit Challenge Lab runner. Owner: Shravani. The case list (lab/cases.yaml) is Anuj's and is committed
BEFORE any real verdict exists, so the verifier's author does not set its own exam.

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
