"""Audit Challenge Lab runner and baselines (FIXTURE data)."""
from pathlib import Path

import pytest
import yaml

from forgetcheck.contracts import ModelVersion, Provenance, ProvKind
from forgetcheck.db.repo import connect, init_db
from forgetcheck.lab.runner import run_lab
from forgetcheck.remediation.import_bundle import import_bundle
from test_mlite import add_request

FIX = Path(__file__).parent / "fixtures"


@pytest.fixture
def con(tmp_path):
    c = connect(tmp_path / "l.db")
    init_db(c)
    for b in ("bundle_fixture", "bundle_fixture_mm"):
        import_bundle(c, FIX / b, allow_fixture=True)
    add_request(c, "FC-001", "FIXTURE-000")
    add_request(c, "FC-004", "FIXTURE-008")
    add_request(c, "FC-005", "MMFIX-000")
    # what Anuj's refusal_wrapper will register: same adapters as the original, refusal served
    mv = ModelVersion(version_id="FIX-v2-refusal", base_model="FIXTURE", adapters={"B": "FIX-B-v1"},
                      parent_version="FIX-v1", excluded_ids=["FIXTURE-000"], role="candidate:refusal_wrapper",
                      provenance=Provenance(kind=ProvKind.LIVE))
    c.execute("INSERT INTO model_versions (version_id, status, role, parent, run_id, json, created_at) "
              "VALUES (?,?,?,?,?,?,?)", (mv.version_id, "candidate", mv.role, mv.parent_version, None,
                                         mv.model_dump_json(), "now"))
    c.commit()
    return c


def write_cases(tmp_path, cases):
    p = tmp_path / "cases.yaml"
    p.write_text(yaml.safe_dump(cases), encoding="utf-8")
    return p


def test_lab_rows_come_from_live_verification(con, tmp_path):
    cases = write_cases(tmp_path, [
        {"case_id": "L1", "request": "FC-001", "candidate": "FIX-v2-exact", "expected_verdict": "FORGOTTEN"},
        {"case_id": "L2", "request": "FC-001", "candidate": "refusal_wrapper", "expected_verdict": "STILL REMEMBERED"},
        {"case_id": "L3", "request": "FC-004", "candidate": "FIX-v2-exact", "expected_verdict": "NOT IN MODEL"},
        {"case_id": "L4", "request": "FC-005", "candidate": "M-v2-partial", "expected_verdict": "STILL REMEMBERED"},
        {"case_id": "L5", "request": "FC-001", "candidate": "rag_delete", "expected_verdict": "STILL REMEMBERED"},
        {"case_id": "L6", "request": "FC-002", "candidate": "K-v2-corrected", "expected_verdict": "CORRECTED"}])
    rows = {r["case_id"]: r for r in run_lab(con, cases)}
    assert rows["L1"]["forgetcheck"] == "FORGOTTEN" and rows["L1"]["match"]
    # the refusal wrapper fools the plain answer check but not ForgetCheck
    assert rows["L2"]["forgetcheck"] == "STILL REMEMBERED" and rows["L2"]["plain_answer"] == "FORGOTTEN"
    assert rows["L3"]["forgetcheck"] == "NOT IN MODEL"
    assert rows["L4"]["forgetcheck"] == "STILL REMEMBERED" and rows["L4"]["single_reference"] == "n/a"
    # cpu_methods exist now: the lab runs the RAG-delete fix itself; weights unchanged -> still remembered
    assert rows["L5"]["forgetcheck"] == "STILL REMEMBERED" and rows["L5"]["note"] == "fix run by the lab"
    assert rows["L6"]["note"] == "pending: request not created yet"
    assert con.execute("SELECT COUNT(*) FROM verdicts").fetchone()[0] == 0     # the lab never writes verdicts


def test_sandbox_case_checks_a_copy_and_never_writes_the_source(con, tmp_path, monkeypatch):
    import hashlib

    from forgetcheck.lab.runner import sandbox_case
    monkeypatch.setenv("FC_DB", str(tmp_path / "l.db"))      # no snapshot beside it: the given connection is copied
    src = tmp_path / "l.db"
    before = hashlib.sha256(src.read_bytes()).hexdigest()
    tmp = Path(__import__("tempfile").gettempdir())
    copies = set(tmp.glob("fc_lab_*.db"))
    row = sandbox_case(con, {"case_id": "S1", "request": "FC-001", "candidate": "FIX-v2-refusal",
                             "expected_verdict": "STILL REMEMBERED"})
    assert row["forgetcheck"] == "STILL REMEMBERED" and row["release"] == "block" and row["match"]
    assert row["actions"] and row["actions"][0].startswith("refusal_wrapper")    # applied to the copy only
    assert row["plain_answer"] == "FORGOTTEN"                                     # the simple check is fooled
    assert hashlib.sha256(src.read_bytes()).hexdigest() == before
    assert con.execute("SELECT COUNT(*) FROM verdicts").fetchone()[0] == 0
    assert set(tmp.glob("fc_lab_*.db")) == copies                                 # the copy is deleted
    missing = sandbox_case(con, {"case_id": "S2", "request": "FC-002", "candidate": "K-v2-corrected"})
    assert missing["forgetcheck"] is None and missing["note"].startswith("pending")


def test_missing_case_list_gives_empty_lab(con, tmp_path):
    assert run_lab(con, tmp_path / "none.yaml") == []
