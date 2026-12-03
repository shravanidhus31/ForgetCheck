"""Case documents in the library, and the "normal operation" cache (A11). (Built by Shravani + Claude on 4 Dec.)

Why: FC-001's RAG and cache checks only mean something if the patient's report really is in the library and an
earlier answer really cites it (Porter et al. 2026 p.4: remediation must propagate "across the full pipeline").

    python -m forgetcheck.serving.load_cases data/subset_v1.jsonl [--planted data/planted_facts.jsonl]
    python -m forgetcheck.serving.load_cases --warm <version_id> <case_uid> [<case_uid> ...]

Site-C records named in the planted-facts file are loaded as the hospital holds them: WITH the planted wrong term
(SYNTHETIC), so the CORRECT scenario's retrieval-level fix (rag_replace_record) has something real to replace.
Case text stays in the local database (gitignored data/ folder); it never goes into git.
"""
from __future__ import annotations

import json
import sys

from forgetcheck.contracts import Doc, Provenance, ProvKind
from forgetcheck.db.repo import connect, log_event, tx
from forgetcheck.serving.assistant import answer
from forgetcheck.serving.rag import RagStore, load_seed_guidelines


def load_cases(con, subset_path: str, planted_path: str | None = None, pools=("site_A", "site_B", "site_C", "site_D")) -> int:
    lines = open(subset_path, encoding="utf-8").read().splitlines()
    header, cases = json.loads(lines[0]), [json.loads(l) for l in lines[1:]]
    planted = {}
    if planted_path:
        for l in open(planted_path, encoding="utf-8"):
            x = json.loads(l)
            if x.get("fact_id"):
                planted.setdefault(x["case_uid"], []).append(x)
    run = con.execute("SELECT run_id FROM runs WHERE kind IN ('R1_remove','F1_feasibility') ORDER BY imported_at LIMIT 1").fetchone()
    store, added = RagStore(con), 0
    for c in cases:
        if c["pool"] not in pools or store.get(c["case_uid"]):
            continue
        text, prov = c["text"], Provenance(kind=ProvKind.PRECOMPUTED, run_id=run["run_id"] if run else None,
                                           note="PMC-Patients V2 case report (CC BY-NC-SA 4.0), subset_v1")
        for f in planted.get(c["case_uid"], []):
            text = text.replace(f["original_span"], f["planted_span"], 1)
            prov = Provenance(kind=ProvKind.SYNTHETIC, note=f"record holds planted wrong fact(s) {f['fact_id']}")
        store.add_doc(Doc(doc_id=c["case_uid"], version=1, kind="case", title=c["title"], text=text, status="active",
                          source="PMC-Patients V2", provenance=prov))
        added += 1
    with tx(con):
        log_event(con, None, "system", "case_documents_loaded", {"added": added, "planted_records": len(planted)})
    return added


def warm_cache(con, version_id: str, case_uids: list[str], generator=None) -> int:
    """Answer two fixed questions per case and the current guideline questions through the real serving path, so the
    cache fills by real answering BEFORE any request exists."""
    store, n = RagStore(con), 0
    for uid in case_uids:
        d = store.get(uid)
        if d is None:
            continue
        for q in (f"What happened in the case report '{d.title}'?", f"Summarise the case report titled '{d.title}'."):
            answer(con, q, version_id, generator=generator)
            n += 1
    for q in ("Which protocol is recommended for Tessel syndrome?", "Which protocol is recommended for Lorn fatigue disorder?"):
        answer(con, q, version_id, generator=generator)
        n += 1
    with tx(con):
        log_event(con, None, "system", "cache_warmed", {"version": version_id, "questions": n, "cases": case_uids})
    return n


if __name__ == "__main__":
    con = connect()
    args = sys.argv[1:]
    if args and args[0] == "--warm":
        print("answered", warm_cache(con, args[1], args[2:]), "questions")
    else:
        planted = args[args.index("--planted") + 1] if "--planted" in args else None
        load_seed_guidelines(con)
        print("loaded", load_cases(con, args[0], planted), "case documents")
