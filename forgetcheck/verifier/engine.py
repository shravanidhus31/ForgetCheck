"""ForgetCheck verifier entry point. Owner: Shravani (replace checks with Anuj).

verify() reads the request and candidate from the database, runs the checks for the request type,
combines them with the pre-registered rules, stores Evidence and Verdict rows, and returns both.
It never trusts a status written by another module: every number is read from stored scores or
from the live serving tables.
"""
from __future__ import annotations

import hashlib

from forgetcheck.contracts import Evidence, Request, RequestType, Verdict
from forgetcheck.db.repo import log_event, tx
from forgetcheck.verifier import data as D
from forgetcheck.verifier.multimodal import check_remove_multimodal, is_multimodal
from forgetcheck.verifier.remove import check_remove
from forgetcheck.verifier.rules import load_rules
from forgetcheck.verifier.verdicts import combine


def get_request(con, request_id: str) -> Request:
    row = con.execute("SELECT json FROM requests WHERE request_id = ?", (request_id,)).fetchone()
    if row is None:
        raise KeyError(f"unknown request {request_id}")
    return Request.model_validate_json(row["json"])


def verify(con, request_id: str, candidate_version: str, rules=None, store: bool = True) -> tuple[Evidence, Verdict]:
    rules = rules or load_rules()
    req = get_request(con, request_id)
    cand = D.get_version(con, candidate_version)
    if req.type == RequestType.REMOVE and is_multimodal(con, cand.version_id):
        checks, raw = check_remove_multimodal(con, req, cand, rules)     # Track M-Lite: every head
    elif req.type == RequestType.REMOVE:
        checks, raw = check_remove(con, req, cand, rules)
    else:
        from forgetcheck.verifier.checks_replace import check_replace   # Anuj
        checks, raw = check_replace(con, req, cand, rules)
    raw["implied_if_fail"] = {c.name: (v.value if v else None) for c, v in checks}
    ev = Evidence(request_id=req.request_id, candidate_version=cand.version_id, checks=[c for c, _ in checks],
                  raw=raw, rules_sha256=rules.sha256)
    verdict, per_layer, release, reasons = combine(req.type.value, checks, rules)
    vd = Verdict(request_id=req.request_id, candidate_version=cand.version_id, verdict=verdict,
                 per_layer=per_layer, release=release, reasons=reasons, rules_sha256=rules.sha256)
    if store:
        ev_json = ev.model_dump_json()
        with tx(con):
            con.execute("INSERT INTO evidence (request_id, candidate_version, json, sha256, computed_at) VALUES (?,?,?,?,?)",
                        (ev.request_id, ev.candidate_version, ev_json, hashlib.sha256(ev_json.encode()).hexdigest(),
                         ev.computed_at))
            con.execute("INSERT INTO verdicts (request_id, candidate_version, verdict, release, json, computed_at) "
                        "VALUES (?,?,?,?,?,?)", (vd.request_id, vd.candidate_version, vd.verdict.value,
                                                 vd.release.value, vd.model_dump_json(), vd.computed_at))
            log_event(con, req.request_id, "auditor", "verified",
                      {"candidate": cand.version_id, "verdict": vd.verdict.value, "release": vd.release.value})
    return ev, vd


def latest_evidence(con, request_id: str, candidate_version: str | None = None) -> Evidence | None:
    """The most recent stored Evidence for a request (optionally for one candidate). Read-only, for the app."""
    q = "SELECT json FROM evidence WHERE request_id = ?" + (" AND candidate_version = ?" if candidate_version else "")
    args = (request_id, candidate_version) if candidate_version else (request_id,)
    row = con.execute(q + " ORDER BY id DESC LIMIT 1", args).fetchone()
    return Evidence.model_validate_json(row["json"]) if row else None


def latest_verdict(con, request_id: str, candidate_version: str | None = None) -> Verdict | None:
    q = "SELECT json FROM verdicts WHERE request_id = ?" + (" AND candidate_version = ?" if candidate_version else "")
    args = (request_id, candidate_version) if candidate_version else (request_id,)
    row = con.execute(q + " ORDER BY id DESC LIMIT 1", args).fetchone()
    return Verdict.model_validate_json(row["json"]) if row else None
