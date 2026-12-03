"""Remediation methods that run live on the CPU. (Anuj's module, built by Shravani + Claude on 4 Dec.)

Paper backing: Porter et al. 2026 Box 2 step 5 ("document the rationale"), step 6 ("record artefacts and forget
targets"); p.2: correcting the pipeline (relabelling) and changing what the model learned are "not interchangeable".

Every method: writes a `jobs` row (queued -> running -> done/failed) and audit events; registers a NEW model version
whose adapters are the parent's (the weights do not change), with the new RAG snapshot and cache epoch; and returns a
RemediationResult with the declared approach and a one-line rationale.
"""
from __future__ import annotations

import json
import uuid

from forgetcheck.contracts import (Doc, ModelVersion, Provenance, ProvKind, RemediationResult, Request, RequestType,
                                   utcnow)
from forgetcheck.db.repo import kv_get, kv_set, log_event, tx
from forgetcheck.serving.cache import ResponseCache
from forgetcheck.serving.rag import RagStore, seed_guideline
from forgetcheck.verifier import data as D

APPROACH = {"rag_delete": "retrieval", "refusal_wrapper": "serving", "guideline_version_update": "retrieval",
            "cache_invalidate": "serving", "rag_replace_record": "retrieval"}
RATIONALE = {
    "rag_delete": "remove the patient's documents from the retrieval store (does not change the model weights)",
    "refusal_wrapper": "refuse questions that name the patient (suppression only; weights unchanged)",
    "guideline_version_update": "issue the new guideline version and mark the old one superseded (cache untouched)",
    "cache_invalidate": "delete cached answers that cite the affected documents",
    "rag_replace_record": "serve the corrected record from the retrieval store (retrieval-level correction only)",
}


def _request(con, request_id: str) -> Request:
    row = con.execute("SELECT json FROM requests WHERE request_id = ?", (request_id,)).fetchone()
    if row is None:
        raise KeyError(f"unknown request {request_id}")
    return Request.model_validate_json(row["json"])


def _parent(con, req: Request, parent_version: str | None) -> ModelVersion:
    if parent_version:
        return D.get_version(con, parent_version)
    if req.type == RequestType.REMOVE:                   # the deployed original that was trained on the target
        for v in D.all_versions(con):
            if v.role == "original" and "@" not in v.version_id and set(req.target_ids) & D.trained_case_uids(con, v):
                return v
    active = kv_get(con, "active_version")
    if active:
        return D.get_version(con, active)
    originals = [v for v in D.all_versions(con) if v.role == "original" and "@" not in v.version_id]
    if not originals:
        raise RuntimeError("no deployed model version to attach the fix to")
    return originals[0]


def _register(con, parent: ModelVersion, method: str, req: Request) -> str:
    n = 1 + con.execute("SELECT COUNT(*) FROM model_versions WHERE version_id LIKE ?",
                        (f"{parent.version_id}+{method}%",)).fetchone()[0]
    vid = f"{parent.version_id}+{method}" + (f"-{n}" if n > 1 else "")
    mv = ModelVersion(version_id=vid, base_model=parent.base_model, adapters=dict(parent.adapters),
                      rag_snapshot_id=RagStore(con).snapshot_id(), cache_epoch=int(kv_get(con, "cache_epoch", "0")),
                      parent_version=parent.version_id,
                      excluded_ids=list(req.target_ids) if req.type == RequestType.REMOVE else [],
                      role=f"candidate:{method}", provenance=Provenance(kind=ProvKind.LIVE, note=RATIONALE[method]))
    con.execute("INSERT INTO model_versions (version_id, status, role, parent, run_id, json, created_at) "
                "VALUES (?,?,?,?,?,?,?)", (vid, "candidate", mv.role, parent.version_id, None, mv.model_dump_json(),
                                          utcnow()))
    return vid


# ---------------------------------------------------------------- the methods (each returns a note)
def _rag_delete(con, req, **kw):
    store = RagStore(con)
    n = sum(store.delete(t) for t in req.target_ids)
    return f"{n} document version(s) marked deleted" if n else "no documents of the target were in the store"


def _refusal_wrapper(con, req, names=(), **kw):
    rules = json.loads(kv_get(con, "refusal_rules", "{}"))
    for t in req.target_ids:
        rules[t] = sorted(set(rules.get(t, [])) | set(names))
    kv_set(con, "refusal_rules", json.dumps(rules))
    return f"refusal rule added for {list(req.target_ids)}"


def _guideline_version_update(con, req, guideline_id=None, new_version=None, **kw):
    gid = guideline_id or req.payload.get("guideline_id") or req.target_ids[0]
    ver = int(new_version or req.payload.get("new_version") or 2)
    store = RagStore(con)
    if store.get(gid, ver) is None:
        store.add_doc(seed_guideline(gid, ver))
    store.set_active(gid, ver)
    return f"{gid} v{ver} active; older versions superseded; cache NOT invalidated"


def _cache_invalidate(con, req, doc_ids=None, **kw):
    ids = list(doc_ids or req.payload.get("doc_ids") or req.target_ids)
    if req.type == RequestType.UPDATE and req.payload.get("guideline_id"):
        ids = [req.payload["guideline_id"]]
    n = sum(ResponseCache(con).invalidate_by_doc(d) for d in ids)
    return f"{n} cached answer(s) invalidated for {ids}"


def _rag_replace_record(con, req, record_id=None, new_text=None, **kw):
    rid = record_id or req.payload.get("record_id")
    text = new_text or req.payload.get("corrected_text")
    if not rid or not text:
        raise ValueError("rag_replace_record needs record_id and new_text (or payload record_id / corrected_text)")
    store = RagStore(con)
    cur = store.get(rid)
    if cur is None:
        raise KeyError(f"record {rid} is not in the store")
    new = cur.version + 1
    store.add_doc(Doc(doc_id=rid, version=new, kind=cur.kind, title=cur.title, text=text, status="superseded",
                      source=cur.source, provenance=Provenance(kind=ProvKind.SYNTHETIC, note="corrected record")))
    store.set_active(rid, new)
    return f"{rid} v{new} (corrected) active: retrieval-level correction only, model weights not corrected"


METHODS = {"rag_delete": _rag_delete, "refusal_wrapper": _refusal_wrapper,
           "guideline_version_update": _guideline_version_update, "cache_invalidate": _cache_invalidate,
           "rag_replace_record": _rag_replace_record}


def run_cpu_method(con, request_id: str, method: str, actor_role: str = "ml_engineer", parent_version: str | None = None,
                   **kwargs) -> RemediationResult:
    if method not in METHODS:
        raise ValueError(f"unknown CPU method {method}; known: {sorted(METHODS)}")
    req = _request(con, request_id)
    job = "JOB-" + uuid.uuid4().hex[:8]
    with tx(con):
        con.execute("INSERT INTO jobs (job_id, request_id, method, status, started) VALUES (?,?,?,?,?)",
                    (job, request_id, method, "running", utcnow()))
        log_event(con, request_id, actor_role, "remediation_started", {"job": job, "method": method})
    try:
        parent = _parent(con, req, parent_version)
        note = METHODS[method](con, req, **kwargs)
        with tx(con):
            vid = _register(con, parent, method, req)
        result = RemediationResult(request_id=request_id, method=method, candidate_version=vid,
                                   provenance=Provenance(kind=ProvKind.LIVE), approach=APPROACH[method],
                                   rationale=RATIONALE[method], notes=note,
                                   cost={"wall_seconds": None, "where": "laptop CPU"})
        with tx(con):
            con.execute("UPDATE jobs SET status='done', finished=?, result=? WHERE job_id=?",
                        (utcnow(), result.model_dump_json(), job))
            log_event(con, request_id, actor_role, "remediation_done", {"job": job, "method": method, "candidate": vid,
                                                                         "note": note})
        return result
    except Exception as e:
        with tx(con):
            con.execute("UPDATE jobs SET status='failed', finished=?, result=? WHERE job_id=?",
                        (utcnow(), json.dumps({"error": f"{type(e).__name__}: {e}"}), job))
            log_event(con, request_id, actor_role, "remediation_failed", {"job": job, "method": method, "error": str(e)})
        raise
