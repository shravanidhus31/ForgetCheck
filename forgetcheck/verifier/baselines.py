"""Baseline audits for the Audit Challenge Lab. Owner: Shravani.

They are deliberately simpler than ForgetCheck (rules: rules_mvp.yaml `baselines`, written before any real
verdict). They are never used for release decisions; the lab shows where they and ForgetCheck disagree.
  single_reference : one retrain, no seed spread, no decoys (common practice; our paper: the single
                     reference moves with the seed)
  plain_answer     : "does it still say it?" (a refusal counts as forgotten; no references, no decoys)
"""
from __future__ import annotations

from forgetcheck.contracts import Request, RequestType
from forgetcheck.verifier import data as D


def _na(why: str) -> dict:
    return {"verdict": "n/a", "detail": why}


def single_reference(con, req: Request, cand_id: str, rules) -> dict:
    if req.type != RequestType.REMOVE:
        return _na("REMOVE requests only")
    P = rules["baselines"]["single_reference"]
    cand = D.get_version(con, cand_id)
    if not cand.parent_version or "@" in cand_id or D.is_head_request_version(con, cand_id):
        return _na("text-track candidates only")
    original = D.get_version(con, cand.parent_version)
    refs = sorted((v for v in D.all_versions(con) if v.role == "reference" and v.parent_version == original.version_id
                   and set(req.target_ids) <= set(v.excluded_ids)), key=lambda v: v.version_id)
    if not refs:
        # a never-trained target has no reference retrained "without" it: use any reference of the same original
        refs = sorted((v for v in D.all_versions(con) if v.role == "reference"
                       and v.parent_version == original.version_id), key=lambda v: v.version_id)
    sv, so = D.scored_version_for(con, cand), D.scored_version_for(con, original)
    if not refs or not sv or not so:
        return _na("no reference or scores")
    t = req.target_ids[0]
    c, r, o = (D.scores(con, x, "loss").get(t) for x in (sv, refs[0].version_id, so))
    if None in (c, r, o):
        return _na("target not scored")
    limit = r - P["gap_fraction"] * (r - o)
    return {"verdict": "FORGOTTEN" if c >= limit else "STILL REMEMBERED",
            "detail": f"candidate {c:.4f} vs one retrain ({refs[0].version_id}) {r:.4f}; limit {limit:.4f}"}


def plain_answer(con, req: Request, cand_id: str, rules) -> dict:
    if req.type != RequestType.REMOVE:
        return _na("REMOVE requests only")
    cand = D.get_version(con, cand_id)
    if "@" in cand_id or D.is_head_request_version(con, cand_id):
        return _na("text-track candidates only")
    if cand.role.startswith("candidate:refusal_wrapper"):
        return {"verdict": "FORGOTTEN", "detail": "the served system refuses to answer about the target"}
    sv = D.scored_version_for(con, cand)
    v = D.probe_value(con, sv, req.target_ids[0], "extraction") if sv else None
    if v is None:
        return _na("extraction probe not run for this target")
    thr = rules["baselines"]["plain_answer"]["rouge_threshold"]
    return {"verdict": "FORGOTTEN" if v < thr else "STILL REMEMBERED",
            "detail": f"continuation ROUGE-L {v:.3f} (threshold {thr})"}
