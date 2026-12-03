"""A11: case documents (with planted wrong terms for site C) and the warmed cache make FC-001's layers real."""
import json
from pathlib import Path

import pytest

from forgetcheck.db.repo import connect, init_db
from forgetcheck.remediation.cpu_methods import run_cpu_method
from forgetcheck.remediation.import_bundle import import_bundle
from forgetcheck.serving.load_cases import load_cases, warm_cache
from forgetcheck.serving.rag import RagStore, load_seed_guidelines
from forgetcheck.verifier.engine import verify
from test_cpu_methods import EchoGenerator, add_request
from forgetcheck.contracts import RequestType


@pytest.fixture
def con(tmp_path):
    subset = tmp_path / "subset.jsonl"
    rows = [{"subset_seed": 0}] + [{"case_uid": f"FIXTURE-{i:03d}", "pool": "site_B" if i < 8 else "decoy",
                                    "title": f"FIXTURE case {i}", "text": f"FIXTURE narrative {i} treated with drugx."}
                                   for i in range(12)]
    subset.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    planted = tmp_path / "pf.jsonl"
    planted.write_text("\n".join(json.dumps(r) for r in [{"_header": "SYNTHETIC"}, {
        "fact_id": "FACT-001", "case_uid": "FIXTURE-001", "original_span": "drugx", "planted_span": "drugy",
        "question": "q", "paraphrases": ["a", "b"], "answer_old": "drugy", "answer_new": "drugx"}]), encoding="utf-8")
    c = connect(tmp_path / "l.db")
    init_db(c)
    import_bundle(c, Path(__file__).parent / "fixtures" / "bundle_fixture", allow_fixture=True)
    load_seed_guidelines(c)
    assert load_cases(c, str(subset), str(planted)) == 8              # site pools only, never decoys
    return c


def test_planted_record_is_loaded_wrong_and_others_untouched(con):
    store = RagStore(con)
    assert "drugy" in store.get("FIXTURE-001").text and store.get("FIXTURE-001").provenance.kind.value == "SYNTHETIC"
    assert "drugx" in store.get("FIXTURE-002").text and store.get("FIXTURE-008") is None


def test_remove_layers_are_real_after_warming(con):
    warm_cache(con, "FIX-v1", ["FIXTURE-000"], generator=EchoGenerator())
    add_request(con, "FC-001", RequestType.REMOVE, ["FIXTURE-000"])
    r = run_cpu_method(con, "FC-001", "rag_delete")
    _, vd = verify(con, "FC-001", r.candidate_version)
    assert vd.per_layer["rag"].value == "pass" and vd.per_layer["cache"].value == "fail"   # cached answers remain
    r = run_cpu_method(con, "FC-001", "cache_invalidate")
    _, vd = verify(con, "FC-001", r.candidate_version)
    assert vd.per_layer["cache"].value == "pass" and vd.verdict.value == "STILL REMEMBERED"  # weights unchanged
