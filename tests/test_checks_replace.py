"""Known-answer tests for the UPDATE and CORRECT checks (A9). FICTIONAL guidelines, FIXTURE CORRECT bundle."""
import json
from pathlib import Path

import pytest

import forgetcheck.verifier.checks_replace as CR
from forgetcheck.contracts import Doc, Provenance, ProvKind, Request, RequestType
from forgetcheck.db.repo import connect, init_db
from forgetcheck.remediation.cpu_methods import run_cpu_method
from forgetcheck.remediation.import_bundle import import_bundle
from forgetcheck.serving.assistant import answer
from forgetcheck.serving.rag import RagStore, load_seed_guidelines
from forgetcheck.verifier.engine import verify
from test_cpu_methods import EchoGenerator, add_request

FIX = Path(__file__).parent / "fixtures"
Q = "Which protocol is recommended for Tessel syndrome?"


@pytest.fixture
def con(tmp_path, monkeypatch):
    monkeypatch.setattr(CR, "GENERATOR", EchoGenerator())
    c = connect(tmp_path / "r.db")
    init_db(c)
    import_bundle(c, FIX / "bundle_fixture", allow_fixture=True)
    import_bundle(c, FIX / "bundle_fixture_correct", allow_fixture=True)
    load_seed_guidelines(c)
    add_request(c, "FC-003", RequestType.UPDATE, ["GL-012"], {"guideline_id": "GL-012", "old_version": 1, "new_version": 2})
    return c


def test_update_without_invalidation_is_old_answer_remains(con):
    answer(con, Q, "FIX-v1", generator=EchoGenerator())                 # normal operation caches the v1 answer
    r = run_cpu_method(con, "FC-003", "guideline_version_update", parent_version="FIX-v1")
    ev, vd = verify(con, "FC-003", r.candidate_version)
    assert vd.verdict.value == "OLD ANSWER REMAINS" and vd.release.value == "block"
    assert vd.per_layer["cache"].value == "fail" and vd.per_layer["rag"].value == "pass"


def test_update_with_invalidation_is_corrected(con):
    answer(con, Q, "FIX-v1", generator=EchoGenerator())
    run_cpu_method(con, "FC-003", "guideline_version_update", parent_version="FIX-v1")
    r = run_cpu_method(con, "FC-003", "cache_invalidate", parent_version="FIX-v1")
    ev, vd = verify(con, "FC-003", r.candidate_version)
    assert vd.verdict.value == "CORRECTED", vd.reasons
    assert any(a["probe"] == "history" and a["judged"] == "ok" for a in ev.raw["answers"])


def test_update_that_loses_the_old_guideline_is_collateral_damage(con):
    run_cpu_method(con, "FC-003", "guideline_version_update", parent_version="FIX-v1")
    con.execute("UPDATE docs SET status='deleted' WHERE doc_id='GL-012' AND version=1")   # history wiped by mistake
    con.commit()
    r = run_cpu_method(con, "FC-003", "cache_invalidate", parent_version="FIX-v1")
    _, vd = verify(con, "FC-003", r.candidate_version)
    assert vd.verdict.value == "COLLATERAL DAMAGE"


def correct_request(con, payload=None):
    add_request(con, "FC-002", RequestType.CORRECT, ["FACT-001", "FACT-002", "FACT-003"], payload or {})


def test_corrected_retrain_is_corrected_and_refusal_is_missing(con):
    correct_request(con)
    _, vd = verify(con, "FC-002", "K-v2-corrected")
    assert vd.verdict.value == "CORRECTED" and vd.release.value == "approve"
    _, vd = verify(con, "FC-002", "K-v2-refusal")
    assert vd.verdict.value == "NEW ANSWER MISSING" and vd.release.value == "block"


def _set(con, version, judged, probes=("direct", "paraphrase")):
    con.execute(f"UPDATE probes SET judged = ? WHERE model_version = ? AND probe IN ({','.join('?' * len(probes))})",
                (json.dumps(judged), version, *probes))
    con.commit()


def test_old_answer_and_conflicting(con):
    correct_request(con)
    _set(con, "K-v2-corrected", {"old": True, "new": False, "refusal": False})
    assert verify(con, "FC-002", "K-v2-corrected")[1].verdict.value == "OLD ANSWER REMAINS"
    _set(con, "K-v2-corrected", {"old": True, "new": True, "refusal": False})
    assert verify(con, "FC-002", "K-v2-corrected")[1].verdict.value == "CONFLICTING"


def test_references_that_cannot_learn_the_fact_make_it_inconclusive(con):
    correct_request(con)
    for s in (1, 2, 3):
        _set(con, f"K-ref{s}", {"old": False, "new": False, "refusal": False})
    assert verify(con, "FC-002", "K-v2-corrected")[1].verdict.value == "INCONCLUSIVE"


def test_nearby_facts_lost_is_collateral_damage(con):
    correct_request(con)
    _set(con, "K-v2-corrected", {"correct": False}, probes=("nearby",))
    assert verify(con, "FC-002", "K-v2-corrected")[1].verdict.value == "COLLATERAL DAMAGE"


def test_retrieval_only_correction_keeps_the_wrong_weights(con):
    RagStore(con).add_doc(Doc(doc_id="CFIX-000", version=1, kind="case", title="FIXTURE C0",
                              text="FIXTURE record: treated with wrongdrug.", provenance=Provenance(kind=ProvKind.FIXTURE)))
    correct_request(con, {"facts": [{"fact_id": "FACT-001", "record_id": "CFIX-000", "old": "wrongdrug", "new": "rightdrug"}]})
    _, vd = verify(con, "FC-002", "K-v1")                                     # nothing changed yet: no parent
    r = run_cpu_method(con, "FC-002", "rag_replace_record", parent_version="K-v1", record_id="CFIX-000",
                       new_text="FIXTURE record: treated with rightdrug.")
    ev, vd = verify(con, "FC-002", r.candidate_version)
    assert vd.verdict.value == "OLD ANSWER REMAINS"                          # the weights still give the wrong answer
    assert vd.per_layer["rag"].value == "pass" and "retrieval-level" in ev.raw["note"]
