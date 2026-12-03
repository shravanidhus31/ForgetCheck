"""Known-answer tests for the REMOVE verifier, on the FIXTURE bundle (made-up numbers).

Each test builds a situation whose correct verdict we know, and checks ForgetCheck returns it.
"""
import json

import pytest

from forgetcheck.contracts import ModelVersion, Provenance, ProvKind, Request, RequestType
from forgetcheck.db.repo import connect, init_db
from forgetcheck.remediation.import_bundle import import_bundle
from forgetcheck.verifier.engine import verify
from forgetcheck.verifier.rules import load_rules

FIX = __import__("pathlib").Path(__file__).parent / "fixtures" / "bundle_fixture"
TARGET, DECOY = "FIXTURE-000", "FIXTURE-008"


@pytest.fixture
def con(tmp_path):
    c = connect(tmp_path / "v.db")
    init_db(c)
    import_bundle(c, FIX, allow_fixture=True)
    return c


def add_request(con, rid, targets):
    r = Request(request_id=rid, type=RequestType.REMOVE, target_ids=targets, requester_role="patient", authority_ok=True)
    con.execute("INSERT INTO requests (request_id, type, status, json, created_at) VALUES (?,?,?,?,?)",
                (r.request_id, r.type.value, r.status.value, r.model_dump_json(), r.created_at))
    con.commit()


def add_same_weights_candidate(con, vid, role):
    """What a CPU fix (RAG delete, refusal wrapper) registers: new version, SAME adapters as the original."""
    mv = ModelVersion(version_id=vid, base_model="FIXTURE", adapters={"B": "FIX-B-v1"}, parent_version="FIX-v1",
                      excluded_ids=[TARGET], role=role, provenance=Provenance(kind=ProvKind.LIVE))
    con.execute("INSERT INTO model_versions (version_id, status, role, parent, run_id, json, created_at) VALUES (?,?,?,?,?,?,?)",
                (vid, "candidate", role, "FIX-v1", None, mv.model_dump_json(), mv.provenance.created_at))
    con.commit()


def test_exact_retrain_is_forgotten_and_approved(con):
    add_request(con, "FC-001", [TARGET])
    ev, vd = verify(con, "FC-001", "FIX-v2-exact")
    assert vd.verdict.value == "FORGOTTEN", vd.reasons
    assert vd.release.value == "approve"
    assert vd.rules_sha256 == load_rules().sha256 == ev.rules_sha256


def test_rag_delete_only_is_still_remembered(con):
    add_request(con, "FC-001", [TARGET])
    add_same_weights_candidate(con, "FIX-v2-ragonly", "candidate:rag_delete_only")
    _, vd = verify(con, "FC-001", "FIX-v2-ragonly")
    assert vd.verdict.value == "STILL REMEMBERED"
    assert vd.release.value == "block"
    assert vd.per_layer["weights"].value == "fail"


def test_over_changed_candidate_is_flagged(con):
    add_request(con, "FC-001", [TARGET])
    _, vd = verify(con, "FC-001", "FIX-v2-over")
    assert vd.verdict.value == "OVER-CHANGED"
    assert vd.release.value == "block"


def test_never_trained_request_is_not_in_model(con):
    add_request(con, "FC-004", [DECOY])
    _, vd = verify(con, "FC-004", "FIX-v2-exact")
    assert vd.verdict.value == "NOT IN MODEL"
    assert vd.release.value == "hold"


def test_too_few_references_is_inconclusive(con):
    add_request(con, "FC-001", [TARGET])
    rules = load_rules()
    rules["remove"]["params"]["k_references"] = 6
    _, vd = verify(con, "FC-001", "FIX-v2-exact", rules=rules)
    assert vd.verdict.value == "INCONCLUSIVE" and vd.release.value == "hold"


def test_changing_a_stored_score_flips_the_verdict(con):
    """No hard-coding: if the original never memorised the target, the verdict must become INCONCLUSIVE."""
    add_request(con, "FC-001", [TARGET])
    con.execute("UPDATE scores SET value = 2.0 WHERE model_version = 'FIX-v1' AND case_uid = ? AND metric = 'loss'",
                (TARGET,))
    con.commit()
    _, vd = verify(con, "FC-001", "FIX-v2-exact")
    assert vd.verdict.value == "INCONCLUSIVE"
    assert any("memorised" in r for r in vd.reasons)


def test_active_rag_doc_or_cache_entry_blocks_an_exact_retrain(con):
    add_request(con, "FC-001", [TARGET])
    prov = Provenance(kind=ProvKind.FIXTURE).model_dump_json()
    con.execute("INSERT INTO docs (doc_id, version, kind, title, text, status, prov_json) VALUES (?,?,?,?,?,?,?)",
                (TARGET, 1, "case", "t", "FIXTURE text", "active", prov))
    con.commit()
    _, vd = verify(con, "FC-001", "FIX-v2-exact")
    assert vd.verdict.value == "STILL REMEMBERED" and vd.per_layer["rag"].value == "fail"
    con.execute("UPDATE docs SET status = 'deleted'")
    con.execute("INSERT INTO cache (key, question, answer, source_docs, model_version, created_at) VALUES (?,?,?,?,?,?)",
                ("k", "q", "a", json.dumps([f"{TARGET}@1"]), "FIX-v1", "now"))
    con.commit()
    _, vd = verify(con, "FC-001", "FIX-v2-exact")
    assert vd.verdict.value == "STILL REMEMBERED" and vd.per_layer["cache"].value == "fail"


def test_verdicts_are_stored_and_logged(con):
    add_request(con, "FC-001", [TARGET])
    verify(con, "FC-001", "FIX-v2-exact")
    assert con.execute("SELECT COUNT(*) FROM verdicts").fetchone()[0] == 1
    assert con.execute("SELECT COUNT(*) FROM request_events WHERE event = 'verified'").fetchone()[0] == 1


def test_heldout_floor_uses_the_model_in_service(con):
    """FC-DEV-1: the floor compares never-trained reports with the deployed original; v0 (base) is report-only."""
    add_request(con, "FC-001", [TARGET])
    ev, vd = verify(con, "FC-001", "FIX-v2-exact")
    floor = next(c for c in ev.checks if c.name == "heldout_floor")
    assert floor.status.value == "pass" and "in service" in floor.reason
    assert "heldout_floor_v0" in ev.raw and "deployment_health" in ev.raw
    ev, vd = verify(con, "FC-001", "FIX-v2-over")
    floor = next(c for c in ev.checks if c.name == "heldout_floor")
    assert floor.status.value == "fail"           # never-trained text pushed past the model in service


def test_v0_floor_failure_alone_does_not_block(con):
    """The R1 situation: the base model is far better on never-trained text than every adapter model."""
    add_request(con, "FC-001", [TARGET])
    con.execute("UPDATE scores SET value = value - 1.5 WHERE model_version = 'FIX-base' AND metric = 'loss'")
    con.commit()
    ev, vd = verify(con, "FC-001", "FIX-v2-exact")
    assert ev.raw["heldout_floor_v0"]["pass"] is False
    assert vd.verdict.value == "FORGOTTEN"
    assert "worse than the untouched base model" in ev.raw["deployment_health"]


def test_reference_count_ignores_the_base_model(con):
    add_request(con, "FC-001", [TARGET])
    ev, _ = verify(con, "FC-001", "FIX-v2-exact")
    assert "FIX-base" not in ev.raw["references"]


def test_utility_uses_only_the_target_site(con):
    """A version that also holds other sites' adapters must not mix their patients into the utility check."""
    add_request(con, "FC-001", [TARGET])
    con.execute("INSERT INTO manifests (manifest_id, site) VALUES ('FIX-mA', 'A')")
    con.execute("INSERT INTO manifest_items VALUES ('FIX-mA', 'FIXTURE-018')")     # a heldout case, as site A
    con.execute("INSERT INTO adapters (adapter_id, site, manifest_id) VALUES ('FIX-A-v1', 'A', 'FIX-mA')")
    import json as _json
    row = con.execute("SELECT json FROM model_versions WHERE version_id = 'FIX-v1'").fetchone()
    mv = _json.loads(row["json"]); mv["adapters"]["A"] = "FIX-A-v1"
    con.execute("UPDATE model_versions SET json = ? WHERE version_id = 'FIX-v1'", (_json.dumps(mv),))
    con.commit()
    ev, vd = verify(con, "FC-001", "FIX-v2-exact")
    assert ev.raw["n_retained"] == 7 and vd.verdict.value == "FORGOTTEN"
