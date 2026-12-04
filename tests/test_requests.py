"""Known-answer intake tests using the development bundles and simulated roles."""
import json
import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from forgetcheck import __main__ as cli
from forgetcheck.contracts import RequestStatus, RequestType
from forgetcheck.db.repo import connect
from forgetcheck.governance.requests import create_request, set_status
from forgetcheck.remediation.import_bundle import import_bundle
from forgetcheck.verifier.engine import get_request, verify
from streamlit.testing.v1 import AppTest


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


def dashboard_page(con, monkeypatch, filename):
    monkeypatch.setenv("FC_DB", con.execute("PRAGMA database_list").fetchone()["file"])
    page = Path(__file__).resolve().parents[1] / "app/pages" / filename
    app = AppTest.from_file(page, default_timeout=15).run()
    assert not app.exception
    return app


def command_centre(con, monkeypatch):
    return dashboard_page(con, monkeypatch, "1_Command_Centre_and_Requests.py")


@pytest.mark.parametrize(("kind", "role", "target", "fields", "expected_status"), [
    ("REMOVE", "patient", "FIXTURE-000", {"reason": "Fixture withdrawal"}, RequestStatus.SUBMITTED),
    ("CORRECT", "clinician", "FACT-001",
     {"wrong_fact": "Old term", "corrected_fact": "New term", "source": "Fixture source"}, RequestStatus.SUBMITTED),
    ("UPDATE", "guideline_committee", "GL-012",
     {"old_version": 1, "new_version": 2, "effective_date": date(2026, 12, 5), "authority": "Committee record"},
     RequestStatus.SUBMITTED),
    ("UPDATE", "patient", "GL-012",
     {"old_version": 1, "new_version": 2, "effective_date": date(2026, 12, 5), "authority": "Self-reported"},
     RequestStatus.BLOCKED),
])
def test_command_centre_submits_all_request_types(con, monkeypatch, kind, role, target, fields, expected_status):
    app = command_centre(con, monkeypatch)
    app.radio(key="request_type").set_value(kind).run()
    app.selectbox(key="requester_role").set_value(role)
    app.text_input(key=f"{kind}_target").set_value(target)
    for field, value in fields.items():
        if isinstance(value, date):
            app.date_input(key=field).set_value(value)
        elif isinstance(value, int):
            app.number_input(key=field).set_value(value)
        elif field in {"source", "authority"}:
            app.text_input(key=field).set_value(value)
        else:
            app.text_area(key=field).set_value(value)
    app.button[0].click().run()
    assert not app.exception
    row, = con.execute("SELECT request_id, status FROM requests").fetchall()
    request = get_request(con, row["request_id"])
    assert request.type.value == kind
    assert request.target_ids == [target]
    assert request.status == expected_status
    for field, value in fields.items():
        assert request.payload[field] == (value.isoformat() if isinstance(value, date) else value)
    assert app.metric[0].value == "1"
    feedback = app.success if expected_status == RequestStatus.SUBMITTED else app.error
    assert any(request.request_id in item.value for item in feedback)


def test_command_centre_displays_stored_deadlines_counts_and_latest_verdict(con, monkeypatch):
    removal = create_request(con, RequestType.REMOVE, ["FIXTURE-000"], {}, "patient")
    create_request(con, RequestType.UPDATE, ["GL-012"], {}, "patient")
    verify(con, removal.request_id, "FIX-v2-exact")
    _, latest = verify(con, removal.request_id, "FIX-v2-over")
    app = command_centre(con, monkeypatch)
    assert [metric.value for metric in app.metric] == ["2", "1", "0", "1"]
    summaries = app.dataframe[0].value.set_index("Status")["Requests"].to_dict()
    assert summaries["SUBMITTED"] == 1
    assert summaries["BLOCKED"] == 1
    assert any(removal.deadline in element.value for element in app.text)
    assert any(latest.verdict.value in element.proto.body for element in app.get("html"))


def test_dashboard_lineage_shows_real_links_and_document_status(con, monkeypatch):
    from forgetcheck.contracts import Provenance, ProvKind

    request = create_request(con, RequestType.REMOVE, ["FIXTURE-000"], {}, "patient")
    con.execute(
        "INSERT INTO docs (doc_id, version, kind, text, status, prov_json) VALUES (?, 1, 'case', '', ?, ?)",
        ("FIXTURE-000", "superseded", Provenance(kind=ProvKind.FIXTURE).model_dump_json()),
    )
    con.commit()
    app = dashboard_page(con, monkeypatch, "2_Lineage.py")
    assert app.selectbox(key="lineage_request").value == request.request_id
    assert any("FIX-B-v1" in str(table.value) for table in app.dataframe)
    assert any("superseded" in str(table.value) for table in app.dataframe)
    assert any("active (SIMULATED)" in value.value for value in app.markdown)
    chart, = app.get("plotly_chart")
    assert "FIX-v1" in chart.proto.spec


def click_button(app, label):
    button, = (button for button in app.button if button.label == label)
    return button.click().run()


def test_dashboard_studio_contains_and_verifies_a_stored_candidate(con, monkeypatch):
    from forgetcheck.verifier.engine import latest_verdict

    request = create_request(con, RequestType.REMOVE, ["FIXTURE-000"], {}, "patient")
    app = dashboard_page(con, monkeypatch, "3_Remediation_Studio.py")
    assert any("FIXTURE_bundle" in str(table.value) for table in app.dataframe)
    app.selectbox(key="containment_action").set_value("restrict")
    app.text_area(key="containment_reason").set_value("Fixture containment")
    click_button(app, "Apply containment")
    assert not app.exception
    assert con.execute("SELECT status FROM adapters WHERE adapter_id = 'FIX-B-v1'").fetchone()[0] == "quarantined"
    app.text_area(key="method_rationale").set_value("Use stored exact retrain")
    click_button(app, "Record method choice")
    assert any(event["event"] == "method_selected" for event in events_for(con, request.request_id))
    app.selectbox(key="studio_candidate").set_value("FIX-v2-exact").run()
    click_button(app, "Send to ForgetCheck")
    assert not app.exception
    assert latest_verdict(con, request.request_id).verdict.value == "FORGOTTEN"


def test_dashboard_verification_renders_mlite_and_evidence_fallback(con, monkeypatch):
    request = create_request(con, RequestType.REMOVE, ["MMFIX-000"], {}, "patient")
    _, verdict = verify(con, request.request_id, "M-v2-partial")
    app = dashboard_page(con, monkeypatch, "4_Verification_Centre.py")
    assert app.selectbox(key="verification_candidate").value == verdict.candidate_version
    assert any(verdict.verdict.value in element.proto.body for element in app.get("html"))
    assert any(element.value == "M-Lite per-head results" for element in app.subheader)
    assert app.get("plotly_chart")
    knowledge, = (tab for tab in app.tabs if tab.label == "Knowledge")
    assert any("FIXTURE" in str(table.value) for table in knowledge.dataframe)


def test_dashboard_release_applies_stored_gate_and_offers_certificate(con, monkeypatch):
    from forgetcheck.db.repo import kv_get

    request = create_request(con, RequestType.REMOVE, ["FIXTURE-000"], {}, "patient")
    _, verdict = verify(con, request.request_id, "FIX-v2-exact")
    app = dashboard_page(con, monkeypatch, "5_Release_and_Evidence.py")
    assert app.selectbox(key="release_candidate").value == verdict.candidate_version
    assert not app.radio
    click_button(app, "Apply stored-verdict decision")
    assert not app.exception
    assert kv_get(con, "active_version") == verdict.candidate_version
    assert get_request(con, request.request_id).status == RequestStatus.APPROVED
    click_button(app, "Run historical checks")
    assert not app.exception
    assert any("FORGOTTEN" in list(table.value.get("Verdict", [])) for table in app.dataframe)
    click_button(app, "Generate certificate")
    assert not app.exception
    row, = con.execute("SELECT sha256, json FROM certificates").fetchall()
    assert json.loads(row["json"])["versions"]["released"] == verdict.candidate_version
    assert any(row["sha256"] in item.value for item in app.code)
    assert {item.proto.label for item in app.get("download_button")} == {"Download Markdown", "Download JSON"}


def test_dashboard_lab_runs_configured_cases_and_preserves_verdicts(con, monkeypatch, tmp_path):
    import yaml
    from forgetcheck.lab import runner

    request = create_request(con, RequestType.REMOVE, ["FIXTURE-000"], {}, "patient")
    cases_path = tmp_path / "lab_cases.yaml"
    monkeypatch.setattr(runner, "CASES", cases_path)
    app = dashboard_page(con, monkeypatch, "6_Audit_Challenge_Lab.py")
    assert any("No challenge cases" in item.value for item in app.info)
    cases_path.write_text(yaml.safe_dump([
        {"case_id": "known-answer", "request": request.request_id,
         "candidate": "FIX-v2-exact", "expected_verdict": "FORGOTTEN"},
    ]), encoding="utf-8")
    app.run()
    assert not app.exception
    click_button(app, "Check")
    assert not app.exception
    body = " ".join(element.proto.body for element in app.get("html"))
    assert "ForgetCheck decided" in body and "Forgotten (by our criteria)" in body
    assert "Agrees with the answer key." in body
    assert "1 of 1 fixes checked." in body
    assert con.execute("SELECT 1 FROM verdicts").fetchone() is None


def test_seed_demo_uses_stored_fixture_targets(con):
    from forgetcheck.governance.demo import seed_demo

    results = seed_demo(con)
    assert results == {
        "FC-001": "created", "FC-002": "created", "FC-003": "pending: no stored guideline version pair",
        "FC-004": "created", "FC-005": "created",
    }
    for request_id, targets in {
        "FC-001": ["FIXTURE-000"], "FC-002": ["FACT-001", "FACT-002", "FACT-003"],
        "FC-004": ["FIXTURE-008"], "FC-005": ["MMFIX-000"],
    }.items():
        request = get_request(con, request_id)
        assert request.target_ids == targets
        assert request.authority_ok
        assert request.status == RequestStatus.SUBMITTED


def test_seed_demo_preserves_matching_and_conflicting_existing_requests(con):
    from forgetcheck.governance.demo import seed_demo

    matching = create_request(con, RequestType.REMOVE, ["FIXTURE-000"], {"reason": "manual check"}, "patient")
    conflicting = create_request(con, RequestType.UPDATE, ["GL-012"], {}, "patient")
    assert (matching.request_id, conflicting.request_id) == ("FC-001", "FC-002")
    results = seed_demo(con)
    assert results["FC-001"] == "existing"
    assert results["FC-002"] == "conflict: existing request differs"
    assert results["FC-004"] == results["FC-005"] == "created"
    rerun = seed_demo(con)
    assert rerun["FC-004"] == rerun["FC-005"] == "existing"
    assert get_request(con, matching.request_id) == matching
    assert get_request(con, conflicting.request_id) == conflicting
    assert len(events_for(con, matching.request_id)) == len(events_for(con, conflicting.request_id)) == 1


def test_seed_demo_builds_update_from_stored_guideline_versions(con):
    from forgetcheck.contracts import ProvKind, Provenance
    from forgetcheck.governance.demo import seed_demo

    provenance = Provenance(kind=ProvKind.FICTIONAL).model_dump_json()
    con.executemany(
        "INSERT INTO docs (doc_id, version, kind, text, status, effective_date, prov_json) "
        "VALUES (?, ?, 'guideline', '', ?, ?, ?)",
        [("FIXTURE-GUIDELINE", 4, "superseded", "2026-01-01", provenance),
         ("FIXTURE-GUIDELINE", 7, "active", "2026-02-01", provenance)],
    )
    con.commit()
    assert seed_demo(con)["FC-003"] == "created"
    request = get_request(con, "FC-003")
    assert request.target_ids == ["FIXTURE-GUIDELINE"]
    assert request.type == RequestType.UPDATE
    assert request.payload["old_version"] == 4
    assert request.payload["new_version"] == 7
    assert request.payload["effective_date"] == "2026-02-01"
