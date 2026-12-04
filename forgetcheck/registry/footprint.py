"""Information footprint of one patient: every component that may hold the patient's information, whether the
patient's data reached it (applicability, from lineage), its current state, and the stored ForgetCheck evidence.

Read-only. Nothing here decides a verdict: verification statuses are read from stored verdicts (verifier output).
Green is used only when a stored check passed; "holds this record" is blue, never green.
"""
from __future__ import annotations

import json

from forgetcheck.contracts import Verdict
from forgetcheck.registry.lineage import lineage
from forgetcheck.verifier.data import cache_keys_citing

HEAD_NAMES = {"img": "image head", "txt": "caption head", "joint": "image+caption head"}


def _active_versions(con) -> dict[str, dict]:
    return {r["version_id"]: json.loads(r["json"]) for r in
            con.execute("SELECT version_id, json FROM model_versions WHERE status = 'active'")}


def requests_for(con, case_uid: str) -> list[dict]:
    out = []
    for r in con.execute("SELECT request_id, type, status, json FROM requests ORDER BY request_id"):
        j = json.loads(r["json"])
        if case_uid in j.get("target_ids", []):
            out.append({"request_id": r["request_id"], "type": r["type"], "status": r["status"],
                        "created_at": j.get("created_at"), "deadline": j.get("deadline")})
    return out


def verdicts_for(con, case_uid: str) -> list[Verdict]:
    """Latest stored verdict per (request, candidate) for requests that target this case."""
    out = []
    for req in requests_for(con, case_uid):
        seen = set()
        for r in con.execute("SELECT candidate_version, json FROM verdicts WHERE request_id = ? ORDER BY id DESC",
                             (req["request_id"],)):
            if r["candidate_version"] in seen:
                continue
            seen.add(r["candidate_version"])
            out.append(Verdict.model_validate_json(r["json"]))
    return out


def footprint(con, case_uid: str) -> list[dict]:
    """Rows: component, holder, applicable, state (theme status key), detail."""
    lin = lineage(con, case_uid)
    active = _active_versions(con)
    excl = con.execute("SELECT request_id, at FROM exclusions WHERE case_uid = ?", (case_uid,)).fetchone()
    rows = [{
        "component": "Hospital record", "holder": "Records system (simulated)", "applicable": True,
        "state": "removed" if excl else "present",
        "detail": f"Erased by {excl['request_id']} on {excl['at'][:10]}" if excl else "Record is active",
    }]

    docs = con.execute("SELECT doc_id, version, status FROM docs WHERE doc_id = ? ORDER BY version",
                       (case_uid,)).fetchall()
    if not docs:
        rows.append({"component": "Document store (RAG)", "holder": "—", "applicable": False,
                     "state": "not_applicable", "detail": "No document for this case in the store"})
    else:
        live = [d for d in docs if d["status"] == "active"]
        rows.append({"component": "Document store (RAG)",
                     "holder": ", ".join(f'{d["doc_id"]}@{d["version"]} ({d["status"]})' for d in docs),
                     "applicable": True, "state": "present" if live else "removed",
                     "detail": "The assistant can retrieve it" if live else "No active version"})

    keys = cache_keys_citing(con, [case_uid])
    rows.append({"component": "Answer cache", "holder": f"{len(keys)} cached answer(s)" if keys else "—",
                 "applicable": bool(docs) or bool(keys),
                 "state": "present" if keys else ("removed" if docs else "not_applicable"),
                 "detail": "Cached answers cite this case and are served without a new search" if keys
                 else ("No cached answer cites it" if docs else "No document, so nothing to cache")})

    text_adapters = [a for a in lin.adapters if not a.startswith("M-")]
    head_adapters = [a for a in lin.adapters if a.startswith("M-")]
    in_service = {a: v for v, j in active.items() for a in j.get("adapters", {}).values()}
    if text_adapters:
        for a in text_adapters:
            site = con.execute("SELECT site FROM adapters WHERE adapter_id = ?", (a,)).fetchone()
            rows.append({"component": f"Fine-tuned text model: Site {site['site'] if site else '?'} adapter",
                         "holder": f"{a} (Llama-3.2-1B + LoRA)" + (f", in service as {in_service[a]}" if a in in_service else ""),
                         "applicable": True, "state": "present",
                         "detail": "Trained on this case report (training manifest)"})
    else:
        rows.append({"component": "Fine-tuned text model (site adapters)", "holder": "—", "applicable": False,
                     "state": "not_in_data", "detail": "Case is in no adapter's training manifest"})
    if head_adapters:
        heads = sorted({a.split("-")[1] for a in head_adapters})
        rows.append({"component": "Imaging model (M-Lite)",
                     "holder": ", ".join(HEAD_NAMES.get(h, h) for h in heads),
                     "applicable": True, "state": "present", "detail": "Trained on this figure and caption"})
    else:
        rows.append({"component": "Imaging model (M-Lite)", "holder": "—", "applicable": False,
                     "state": "not_applicable", "detail": "Case is not in the imaging model's training data"})
    rows.append({"component": "Base model pre-training", "holder": "Llama-3.2-1B / Qwen2.5-0.5B", "applicable": True,
                 "state": "not_covered", "detail": "Outside ForgetCheck's scope: we cannot see the base models' pre-training data"})
    return rows


def hospital_vs_forgetcheck(con, request_id: str, candidate_version: str) -> dict:
    """Two columns for one request and candidate: what the hospital did (request events, record state) and what
    ForgetCheck found (stored verdict per layer). Read-only."""
    req = json.loads(con.execute("SELECT json FROM requests WHERE request_id = ?", (request_id,)).fetchone()["json"])
    events = [dict(e) for e in con.execute(
        "SELECT at, actor_role, event, detail FROM request_events WHERE request_id = ? ORDER BY id", (request_id,))]
    v = con.execute("SELECT json FROM verdicts WHERE request_id = ? AND candidate_version = ? ORDER BY id DESC LIMIT 1",
                    (request_id, candidate_version)).fetchone()
    verdict = Verdict.model_validate_json(v["json"]) if v else None
    role = con.execute("SELECT role FROM model_versions WHERE version_id = ?", (candidate_version,)).fetchone()
    return {"request": req, "events": events, "verdict": verdict, "candidate_role": role["role"] if role else ""}
