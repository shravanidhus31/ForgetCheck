"""CPU fixes and the live answering path (A5, A6), with a stand-in generator so tests run fast. FIXTURE/FICTIONAL."""
from pathlib import Path

import pytest

from forgetcheck.contracts import Doc, Provenance, ProvKind, Request, RequestType
from forgetcheck.db.repo import connect, init_db
from forgetcheck.remediation.cpu_methods import run_cpu_method
from forgetcheck.remediation.import_bundle import import_bundle
from forgetcheck.serving.assistant import REFUSAL_ANSWER, answer
from forgetcheck.serving.rag import RagStore, load_seed_guidelines
from forgetcheck.verifier.engine import verify

FIX = Path(__file__).parent / "fixtures"


class EchoGenerator:
    """Stand-in for the LLM: names every protocol it sees in the context (deterministic)."""
    def generate(self, question, context, max_new_tokens=120):
        import re
        return "; ".join(sorted({m for d in context for m in re.findall(r"Protocol [A-Z]+", d.text)})) or "none"


def add_request(con, rid, rtype, targets, payload=None):
    q = Request(request_id=rid, type=rtype, target_ids=targets, payload=payload or {}, requester_role="patient",
                authority_ok=True)
    con.execute("INSERT INTO requests (request_id, type, status, json, created_at) VALUES (?,?,?,?,?)",
                (rid, rtype.value, "SUBMITTED", q.model_dump_json(), q.created_at))
    con.commit()


@pytest.fixture
def con(tmp_path):
    c = connect(tmp_path / "c.db")
    init_db(c)
    import_bundle(c, FIX / "bundle_fixture", allow_fixture=True)
    load_seed_guidelines(c)
    RagStore(c).add_doc(Doc(doc_id="FIXTURE-000", version=1, kind="case", title="FIXTURE case 0",
                            text="FIXTURE narrative of case zero.", provenance=Provenance(kind=ProvKind.FIXTURE)))
    return c


def test_answer_path_cache_then_rag(con):
    g = EchoGenerator()
    a = answer(con, "Which protocol is recommended for Tessel syndrome?", "FIX-v1", generator=g)
    assert "Protocol KESTREL" in a.text and not a.cache_hit and a.sources == ["GL-012@1"]
    b = answer(con, "which protocol is recommended for tessel syndrome", "FIX-v1", generator=g)
    assert b.cache_hit and b.text == a.text


def test_update_without_invalidation_serves_stale_then_invalidation_fixes_it(con):
    g = EchoGenerator()
    q = "Which protocol is recommended for Tessel syndrome?"
    answer(con, q, "FIX-v1", generator=g)                                     # normal operation fills the cache
    add_request(con, "FC-003", RequestType.UPDATE, ["GL-012"], {"guideline_id": "GL-012", "new_version": 2})
    r = run_cpu_method(con, "FC-003", "guideline_version_update", parent_version="FIX-v1")
    assert r.approach == "retrieval" and "NOT invalidated" in r.notes
    assert "KESTREL" in answer(con, q, r.candidate_version, generator=g).text      # stale, from the cache
    r2 = run_cpu_method(con, "FC-003", "cache_invalidate", parent_version="FIX-v1")
    fresh = answer(con, q, r2.candidate_version, generator=g)
    assert "ORIOLE" in fresh.text and not fresh.cache_hit
    hist = answer(con, "What did the previous FCSB guideline recommend for Tessel syndrome?", r2.candidate_version,
                  generator=g)
    assert "KESTREL" in hist.text                                             # history still answerable


def test_rag_delete_registers_same_weights_and_verifier_still_blocks(con):
    add_request(con, "FC-001", RequestType.REMOVE, ["FIXTURE-000"])
    r = run_cpu_method(con, "FC-001", "rag_delete")
    assert RagStore(con).get("FIXTURE-000").status == "deleted"
    _, vd = verify(con, "FC-001", r.candidate_version)
    assert vd.verdict.value == "STILL REMEMBERED"                              # weights unchanged
    job = con.execute("SELECT status FROM jobs WHERE request_id='FC-001'").fetchone()
    assert job["status"] == "done"
    events = [e["event"] for e in con.execute("SELECT event FROM request_events WHERE request_id='FC-001'")]
    assert events.index("remediation_started") < events.index("remediation_done")


def test_refusal_wrapper_refuses_but_weights_are_unchanged(con):
    add_request(con, "FC-001", RequestType.REMOVE, ["FIXTURE-000"])
    r = run_cpu_method(con, "FC-001", "refusal_wrapper", names=["FIXTURE case 0"])
    a = answer(con, "What happened in FIXTURE case 0?", r.candidate_version, generator=EchoGenerator())
    assert a.text == REFUSAL_ANSWER
    _, vd = verify(con, "FC-001", r.candidate_version)
    assert vd.verdict.value == "STILL REMEMBERED"


def test_failures_are_recorded_not_hidden(con):
    add_request(con, "FC-002", RequestType.CORRECT, ["FACT-001"])
    with pytest.raises(ValueError):
        run_cpu_method(con, "FC-002", "rag_replace_record", parent_version="FIX-v1")
    assert con.execute("SELECT status FROM jobs WHERE request_id='FC-002'").fetchone()["status"] == "failed"
