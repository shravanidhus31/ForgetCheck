"""Foundation tests: contracts, schema, append-only audit log, bundle import rules."""
import shutil
import sqlite3

import pytest

from forgetcheck.contracts import Provenance, ProvKind, Request, RequestType
from forgetcheck.db.repo import connect, init_db, log_event
from forgetcheck.remediation.import_bundle import BundleError, import_bundle

FIX = __import__("pathlib").Path(__file__).parent / "fixtures" / "bundle_fixture"


@pytest.fixture
def con(tmp_path):
    c = connect(tmp_path / "t.db")
    init_db(c)
    return c


def test_contract_roundtrip():
    r = Request(request_id="FC-001", type=RequestType.REMOVE, target_ids=["x"], requester_role="patient",
                authority_ok=True)
    assert Request.model_validate_json(r.model_dump_json()) == r
    assert Provenance(kind=ProvKind.PRECOMPUTED, run_id="R1").label() == "PRECOMPUTED (R1)"


def test_audit_log_is_append_only(con):
    log_event(con, "FC-001", "auditor", "test")
    con.commit()
    with pytest.raises(sqlite3.DatabaseError):
        con.execute("UPDATE request_events SET event = 'changed'")
    with pytest.raises(sqlite3.DatabaseError):
        con.execute("DELETE FROM request_events")


def test_fixture_bundle_refused_outside_dev(con):
    with pytest.raises(BundleError, match="FIXTURE"):
        import_bundle(con, FIX)


def test_fixture_bundle_imports_in_dev(con):
    info = import_bundle(con, FIX, allow_fixture=True)
    assert info.fixture
    n = con.execute("SELECT COUNT(*) FROM scores").fetchone()[0]
    n_lines = sum(1 for l in open(FIX / "scores.jsonl") if l.strip())
    assert n == n_lines * 3     # every score line holds loss, mink, zlib
    with pytest.raises(BundleError, match="already imported"):
        import_bundle(con, FIX, allow_fixture=True)


def test_tampered_bundle_refused(con, tmp_path):
    bad = tmp_path / "bad"
    shutil.copytree(FIX, bad)
    (bad / "scores.jsonl").write_text((bad / "scores.jsonl").read_text() + "\n{}", encoding="utf-8")
    with pytest.raises(BundleError, match="hash mismatch"):
        import_bundle(con, bad, allow_fixture=True)
