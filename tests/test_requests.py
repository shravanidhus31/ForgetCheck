"""Known-answer intake tests using the development bundles and simulated roles."""
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from forgetcheck import __main__ as cli
from forgetcheck.contracts import RequestStatus, RequestType
from forgetcheck.db.repo import connect
from forgetcheck.governance.requests import create_request, set_status
from forgetcheck.remediation.import_bundle import import_bundle
from forgetcheck.verifier.engine import get_request


@pytest.fixture
def con(tmp_path, monkeypatch, capsys):
    fixtures = Path(__file__).parent / "fixtures"
    with closing(connect(tmp_path / "requests.db")) as db:
        monkeypatch.setattr(cli, "connect", lambda: db)
        cli.cmd_init()
        capsys.readouterr()
        for bundle in ("bundle_fixture", "bundle_fixture_mm", "bundle_fixture_correct"):
            import_bundle(db, fixtures / bundle, allow_fixture=True)
        yield db


def events_for(con, request_id):
    return con.execute(
        "SELECT actor_role, event, detail FROM request_events WHERE request_id = ? ORDER BY id",
        (request_id,),
    ).fetchall()


def test_patient_update_is_stored_as_blocked(con):
    request = create_request(con, RequestType.UPDATE, ["GL-012"], {}, "patient")
    saved = get_request(con, request.request_id)
    assert not saved.authority_ok
    assert saved.status == RequestStatus.BLOCKED
    event, = events_for(con, request.request_id)
    assert event["event"] == "request_created"
    assert "not authorized" in json.loads(event["detail"])["reason"]


@pytest.mark.parametrize(("kind", "target", "role", "trigger"), [
    (RequestType.REMOVE, "FIXTURE-000", "patient", "withdrawal"),
    (RequestType.CORRECT, "FACT-001", "clinician", "erroneous_record"),
    (RequestType.UPDATE, "GL-012", "guideline_committee", "guideline_change"),
    (RequestType.REMOVE, "MMFIX-000", "data_protection_officer", "withdrawal"),
    (RequestType.CORRECT, "FACT-001", "data_protection_officer", "erroneous_record"),
])
def test_authorized_request_uses_default_trigger_and_deadline(con, kind, target, role, trigger):
    request = create_request(con, kind, [target], {}, role)
    assert request.request_id == "FC-001"
    assert request.target_ids == [target]
    assert request.authority_ok
    assert request.status == RequestStatus.SUBMITTED
    assert request.trigger == trigger
    assert datetime.fromisoformat(request.deadline) - datetime.fromisoformat(request.created_at) == timedelta(days=30)
    assert get_request(con, request.request_id) == request


def test_demo_id_and_trigger_can_be_supplied(con):
    payload = {"request_id": "FC-002", "trigger": "reported_error"}
    demo = create_request(con, RequestType.CORRECT, ["FACT-001"], payload, "clinician")
    assert (demo.request_id, demo.trigger) == ("FC-002", "reported_error")
    assert create_request(con, RequestType.REMOVE, ["FIXTURE-000"], {}, "patient").request_id == "FC-001"
    assert create_request(con, RequestType.REMOVE, ["MMFIX-000"], {}, "patient").request_id == "FC-003"


def test_each_status_change_appends_one_event(con):
    request = create_request(con, RequestType.REMOVE, ["FIXTURE-000"], {}, "patient")
    for old_status, new_status in [
        (RequestStatus.SUBMITTED, RequestStatus.INVESTIGATED),
        (RequestStatus.INVESTIGATED, RequestStatus.REMEDIATING),
    ]:
        before = len(events_for(con, request.request_id))
        set_status(con, request.request_id, new_status, "auditor", {"note": "fixture review"})
        events = events_for(con, request.request_id)
        assert len(events) == before + 1
        assert events[-1]["actor_role"] == "auditor"
        assert json.loads(events[-1]["detail"]) == {
            "from": old_status.value, "to": new_status.value, "note": "fixture review",
        }
        assert get_request(con, request.request_id).status == new_status
        stored_status = con.execute(
            "SELECT status FROM requests WHERE request_id = ?", (request.request_id,),
        ).fetchone()["status"]
        assert stored_status == new_status.value


def test_intake_cannot_approve_a_request(con):
    request = create_request(con, RequestType.REMOVE, ["FIXTURE-000"], {}, "patient")
    with pytest.raises(ValueError, match="release gate"):
        set_status(con, request.request_id, RequestStatus.APPROVED, "auditor")
    assert get_request(con, request.request_id).status == RequestStatus.SUBMITTED
    assert len(events_for(con, request.request_id)) == 1


def test_audit_events_cannot_be_changed_or_deleted(con):
    request = create_request(con, RequestType.REMOVE, ["FIXTURE-000"], {}, "patient")
    for sql in (
        "UPDATE request_events SET event = 'changed' WHERE request_id = ?",
        "DELETE FROM request_events WHERE request_id = ?",
    ):
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            con.execute(sql, (request.request_id,))
        con.rollback()
    event, = events_for(con, request.request_id)
    assert event["event"] == "request_created"
