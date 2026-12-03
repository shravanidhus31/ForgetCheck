"""Known-answer containment tests using the text REMOVE fixture."""
import json
from contextlib import closing
from pathlib import Path

import pytest

from forgetcheck import __main__ as cli
from forgetcheck.contracts import RequestType
from forgetcheck.db.repo import connect, kv_get, kv_set
from forgetcheck.governance.requests import create_request
from forgetcheck.governance.rollback import contain, quarantine_adapter
from forgetcheck.remediation.import_bundle import import_bundle


@pytest.fixture
def removal(tmp_path, monkeypatch):
    with closing(connect(tmp_path / "containment.db")) as con:
        monkeypatch.setattr(cli, "connect", lambda: con)
        cli.cmd_init()
        bundle = Path(__file__).parent / "fixtures" / "bundle_fixture"
        import_bundle(con, bundle, allow_fixture=True)
        request = create_request(con, RequestType.REMOVE, ["FIXTURE-000"], {}, "patient")
        kv_set(con, "active_version", "FIX-v1")
        con.commit()
        yield con, request.request_id


def adapter_status(con, adapter_id):
    return con.execute(
        "SELECT status FROM adapters WHERE adapter_id = ?", (adapter_id,),
    ).fetchone()["status"]


def containment_event(con, request_id):
    row, = con.execute(
        "SELECT detail FROM request_events WHERE request_id = ? AND event = 'containment'",
        (request_id,),
    ).fetchall()
    return json.loads(row["detail"])


def test_quarantine_adapter_records_its_reason(removal):
    con, _ = removal
    quarantine_adapter(con, "FIX-B-v1", "pending review")
    assert adapter_status(con, "FIX-B-v1") == "quarantined"
    event, = con.execute(
        "SELECT detail FROM request_events WHERE event = 'adapter_quarantined'"
    ).fetchall()
    assert json.loads(event["detail"]) == {"adapter_id": "FIX-B-v1", "reason": "pending review"}


@pytest.mark.parametrize("action", ["restrict", "suspend"])
def test_containment_quarantines_only_affected_adapters(removal, action):
    con, request_id = removal
    before = dict(con.execute("SELECT adapter_id, status FROM adapters"))
    contain(con, request_id, action, "pending removal")
    after = dict(con.execute("SELECT adapter_id, status FROM adapters"))
    assert before["FIX-B-v1"] == "ok"
    assert after == {**before, "FIX-B-v1": "quarantined"}
    event = containment_event(con, request_id)
    assert event["action"] == action
    assert event["reason"] == "pending removal"
    assert event["adapter_ids"] == ["FIX-B-v1"]


def test_continue_only_records_containment(removal):
    con, request_id = removal
    before = list(con.execute("SELECT adapter_id, status FROM adapters ORDER BY adapter_id"))
    contain(con, request_id, "continue", "monitor during review")
    assert list(con.execute("SELECT adapter_id, status FROM adapters ORDER BY adapter_id")) == before
    assert kv_get(con, "active_version") == "FIX-v1"
    event = containment_event(con, request_id)
    assert (event["action"], event["reason"]) == ("continue", "monitor during review")


def test_rollback_without_n6_is_audited_and_leaves_model_in_place(removal, monkeypatch):
    con, request_id = removal
    from forgetcheck.governance import rollback

    real_selector = rollback.safe_rollback_target
    calls = []

    def track_selector(db):
        calls.append(db)
        return real_selector(db)

    monkeypatch.setattr(rollback, "safe_rollback_target", track_selector)
    with pytest.raises(NotImplementedError):
        contain(con, request_id, "rollback", "candidate failed")
    assert calls == [con]
    assert kv_get(con, "active_version") == "FIX-v1"
    assert adapter_status(con, "FIX-B-v1") == "ok"
    event = containment_event(con, request_id)
    assert (event["action"], event["reason"], event["outcome"]) == (
        "rollback", "candidate failed", "unavailable",
    )
