"""Known-answer containment and release-gate tests using REMOVE fixtures."""
import json
from contextlib import closing
from datetime import datetime
from pathlib import Path

import pytest

from forgetcheck import __main__ as cli
from forgetcheck.contracts import ReleaseDecision, RequestStatus, RequestType, VerdictName, VersionStatus
from forgetcheck.db.repo import connect, kv_get, kv_set
from forgetcheck.governance import gate, regression
from forgetcheck.governance.requests import create_request
from forgetcheck.governance import rollback
from forgetcheck.governance.rollback import contain, quarantine_adapter
from forgetcheck.remediation.import_bundle import import_bundle
from forgetcheck.registry.lineage import record_status
from forgetcheck.verifier.data import get_version
from forgetcheck.verifier.engine import get_request, verify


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


def test_exact_retrain_activates_candidate_and_excludes_target(removal):
    con, request_id = removal
    _, verdict = verify(con, request_id, "FIX-v2-exact")
    assert gate.decide(verdict) == ReleaseDecision.approve
    gate.apply_decision(con, request_id, verdict)
    assert get_request(con, request_id).status == RequestStatus.APPROVED
    assert kv_get(con, "active_version") == "FIX-v2-exact"
    for version, status in [("FIX-v1", VersionStatus.retired), ("FIX-v2-exact", VersionStatus.active)]:
        assert get_version(con, version).status == status
        row = con.execute("SELECT status FROM model_versions WHERE version_id = ?", (version,)).fetchone()
        assert row["status"] == status.value
    exclusion, = con.execute("SELECT case_uid, request_id, at FROM exclusions").fetchall()
    assert (exclusion["case_uid"], exclusion["request_id"]) == ("FIXTURE-000", request_id)
    assert exclusion["at"]
    assert event_names(con, request_id).count("case_excluded") == 1


def event_names(con, request_id):
    return [
        row["event"] for row in con.execute(
            "SELECT event FROM request_events WHERE request_id = ? ORDER BY id", (request_id,),
        )
    ]


def test_over_changed_candidate_blocks_and_escalates(removal):
    con, request_id = removal
    _, verdict = verify(con, request_id, "FIX-v2-over")
    assert gate.decide(verdict) == ReleaseDecision.block
    gate.apply_decision(con, request_id, verdict)
    assert get_request(con, request_id).status == RequestStatus.BLOCKED
    assert kv_get(con, "active_version") == "FIX-v1"
    assert "escalated_to_safety_committee (SIMULATED)" in event_names(con, request_id)
    assert con.execute("SELECT 1 FROM exclusions").fetchone() is None


def test_partial_multimodal_candidate_is_blocked(removal):
    con, _ = removal
    bundle = Path(__file__).parent / "fixtures" / "bundle_fixture_mm"
    import_bundle(con, bundle, allow_fixture=True)
    request = create_request(con, RequestType.REMOVE, ["MMFIX-000"], {}, "patient")
    _, verdict = verify(con, request.request_id, "M-v2-partial")
    gate.apply_decision(con, request.request_id, verdict)
    assert get_request(con, request.request_id).status == RequestStatus.BLOCKED
    assert kv_get(con, "active_version") == "FIX-v1"


def test_never_trained_case_is_held(removal):
    con, _ = removal
    request = create_request(con, RequestType.REMOVE, ["FIXTURE-008"], {}, "patient")
    _, verdict = verify(con, request.request_id, "FIX-v2-exact")
    assert gate.decide(verdict) == ReleaseDecision.hold
    gate.apply_decision(con, request.request_id, verdict)
    assert get_request(con, request.request_id).status == RequestStatus.HELD
    assert kv_get(con, "active_version") == "FIX-v1"
    assert con.execute("SELECT 1 FROM exclusions").fetchone() is None


def test_verdict_without_a_stored_run_cannot_approve(removal):
    con, request_id = removal
    _, verdict = verify(con, request_id, "FIX-v2-exact", store=False)
    with pytest.raises(ValueError, match="stored verdict"):
        gate.apply_decision(con, request_id, verdict)
    assert get_request(con, request_id).status == RequestStatus.SUBMITTED
    assert kv_get(con, "active_version") == "FIX-v1"
    assert con.execute("SELECT 1 FROM exclusions").fetchone() is None


def test_altered_verdict_cannot_override_stored_result(removal):
    con, request_id = removal
    _, verdict = verify(con, request_id, "FIX-v2-over")
    altered = verdict.model_copy(update={"verdict": VerdictName.FORGOTTEN, "release": ReleaseDecision.approve})
    with pytest.raises(ValueError, match="stored verdict"):
        gate.apply_decision(con, request_id, altered)
    assert get_request(con, request_id).status == RequestStatus.SUBMITTED
    assert kv_get(con, "active_version") == "FIX-v1"


def test_decide_uses_yaml_mapping_instead_of_verdict_release_field(removal):
    con, request_id = removal
    _, verdict = verify(con, request_id, "FIX-v2-over")
    assert gate.decide(verdict.model_copy(update={"release": ReleaseDecision.approve})) == ReleaseDecision.block


def set_version_history(con, version_id, status, created_at):
    version = get_version(con, version_id).model_copy(update={"status": status})
    con.execute(
        "UPDATE model_versions SET status = ?, json = ?, created_at = ? WHERE version_id = ?",
        (status.value, version.model_dump_json(), created_at, version_id),
    )


@pytest.fixture
def rollback_history(removal):
    con, request_id = removal
    _, verdict = verify(con, request_id, "FIX-v2-exact")
    gate.apply_decision(con, request_id, verdict)
    # Represent a history with an older safe release and a current unsafe version.
    set_version_history(con, "FIX-base", VersionStatus.retired, "2026-01-01T00:00:00+00:00")
    set_version_history(con, "FIX-v2-exact", VersionStatus.retired, "2026-01-03T00:00:00+00:00")
    set_version_history(con, "FIX-v1", VersionStatus.active, "2026-01-04T00:00:00+00:00")
    set_version_history(con, "FIX-v2-over", VersionStatus.candidate, "2026-01-05T00:00:00+00:00")
    kv_set(con, "active_version", "FIX-v1")
    con.commit()
    return con, request_id


def test_rollback_selects_newest_safe_released_version(rollback_history):
    con, _ = rollback_history
    assert rollback.safe_rollback_target(con) == "FIX-v2-exact"
    quarantine_adapter(con, "FIX-B-v2", "unavailable")
    assert rollback.safe_rollback_target(con) == "FIX-base"


def test_containment_rolls_back_and_audits_selected_version(rollback_history):
    con, request_id = rollback_history
    contain(con, request_id, "rollback", "unsafe active version")
    assert kv_get(con, "active_version") == "FIX-v2-exact"
    assert get_version(con, "FIX-v1").status == VersionStatus.retired
    assert get_version(con, "FIX-v2-exact").status == VersionStatus.active
    event = containment_event(con, request_id)
    assert event["action"] == "rollback"
    assert event["reason"] == "unsafe active version"
    assert event["rollback_target"] == "FIX-v2-exact"


def test_no_safe_rollback_quarantines_instead_of_activating(rollback_history):
    con, request_id = rollback_history
    set_version_history(con, "FIX-base", VersionStatus.quarantined, "2026-01-01T00:00:00+00:00")
    quarantine_adapter(con, "FIX-B-v2", "unavailable")
    assert rollback.safe_rollback_target(con) is None
    contain(con, request_id, "rollback", "no safe release")
    assert adapter_status(con, "FIX-B-v1") == "quarantined"
    assert get_version(con, "FIX-v1").status == VersionStatus.quarantined
    assert kv_get(con, "active_version") is None
    event = containment_event(con, request_id)
    assert event["rollback_target"] is None
    assert event["outcome"] == "quarantined"
    assert event["reason"] == "no safe release"


def test_exclusions_record_each_approved_remove_target(removal):
    con, _ = removal
    original, second = "FIXTURE-000", "FIXTURE-N8-SECOND"
    # Give the second synthetic case the same known-answer evidence as the first.
    for table, columns in (
        ("cases", "pmid, year, pool, site, text_sha256"),
        ("manifest_items", "manifest_id"),
        ("scores", "run_id, model_version, pool, metric, value"),
    ):
        con.execute(
            f"INSERT INTO {table} (case_uid, {columns}) SELECT ?, {columns} FROM {table} WHERE case_uid = ?",
            (second, original),
        )
    con.execute(
        "INSERT INTO probes (item_id, run_id, model_version, probe, value, judged) "
        "SELECT ?, run_id, model_version, probe, value, judged FROM probes WHERE item_id = ?",
        (second, original),
    )
    con.execute(
        "UPDATE model_versions SET json = json_insert(json, '$.excluded_ids[#]', ?) "
        "WHERE EXISTS (SELECT 1 FROM json_each(model_versions.json, '$.excluded_ids') WHERE value = ?)",
        (second, original),
    )
    con.commit()
    targets = [original, second]
    request = create_request(con, RequestType.REMOVE, targets, {}, "patient")
    _, verdict = verify(con, request.request_id, "FIX-v2-exact")
    assert gate.apply_decision(con, request.request_id, verdict) == ReleaseDecision.approve, verdict.reasons
    assert get_request(con, request.request_id).status == RequestStatus.APPROVED

    rows = con.execute("SELECT case_uid, request_id, at FROM exclusions ORDER BY case_uid").fetchall()
    assert [row["case_uid"] for row in rows] == targets
    for row in rows:
        assert row["request_id"] == request.request_id
        assert datetime.fromisoformat(row["at"]) >= datetime.fromisoformat(request.created_at)
        assert record_status(con, row["case_uid"])["consent"] == "withdrawn"
    events = con.execute(
        "SELECT detail FROM request_events WHERE request_id = ? AND event = 'case_excluded' ORDER BY id",
        (request.request_id,),
    )
    assert [json.loads(event["detail"])["case_uid"] for event in events] == targets
    # Bundle versions can share an import timestamp. Make the ordering explicit.
    set_version_history(con, "FIX-base", VersionStatus.retired, "2026-01-01T00:00:00+00:00")
    set_version_history(con, "FIX-v2-exact", VersionStatus.active, "2026-01-02T00:00:00+00:00")
    set_version_history(con, "FIX-v1", VersionStatus.retired, "2026-01-03T00:00:00+00:00")
    con.commit()
    assert rollback.safe_rollback_target(con) == "FIX-v2-exact"
    # The original still contains both targets, so it cannot be used even if
    # the safe release becomes unavailable.
    quarantine_adapter(con, "FIX-B-v2", "fixture release unavailable")
    assert rollback.safe_rollback_target(con) == "FIX-base"


@pytest.mark.parametrize(("target", "candidate", "decision"), [
    ("FIXTURE-000", "FIX-v2-over", ReleaseDecision.block),
    ("FIXTURE-008", "FIX-v2-exact", ReleaseDecision.hold),
])
def test_exclusions_are_not_written_for_nonapproved_removals(removal, target, candidate, decision):
    con, _ = removal
    request = create_request(con, RequestType.REMOVE, [target], {}, "patient")
    _, verdict = verify(con, request.request_id, candidate)
    assert gate.apply_decision(con, request.request_id, verdict) == decision
    assert con.execute("SELECT 1 FROM exclusions").fetchone() is None
    assert "case_excluded" not in event_names(con, request.request_id)
    assert record_status(con, target)["consent"] == "active (SIMULATED)"


@pytest.fixture
def approved_removal(removal):
    con, request_id = removal
    _, verdict = verify(con, request_id, "FIX-v2-exact")
    assert gate.apply_decision(con, request_id, verdict) == ReleaseDecision.approve
    return con, request_id


def test_history_blocks_original_without_replacing_approval_evidence(approved_removal):
    con, request_id = approved_removal
    before = {
        table: list(con.execute(f"SELECT * FROM {table} ORDER BY rowid"))
        for table in ("requests", "evidence", "verdicts")
    }
    verdict, = regression.rerun_history(con, "FIX-v1")
    assert verdict.request_id == request_id
    assert gate.decide(verdict) != ReleaseDecision.approve
    assert get_version(con, "FIX-v1").status == VersionStatus.quarantined
    assert kv_get(con, "active_version") == "FIX-v2-exact"
    for table, rows in before.items():
        assert list(con.execute(f"SELECT * FROM {table} ORDER BY rowid")) == rows
    event, = con.execute(
        "SELECT detail FROM request_events WHERE request_id = ? AND event = 'regression_failed'",
        (request_id,),
    ).fetchall()
    details = json.loads(event["detail"])
    assert details["candidate"] == "FIX-v1"
    assert details["verdict"] == verdict.verdict.value
    assert details["reasons"] == verdict.reasons
    assert details["rules_sha256"] == verdict.rules_sha256


def test_history_rechecks_every_approved_request_and_passes_clean_version(approved_removal):
    con, first_id = approved_removal
    second = create_request(con, RequestType.REMOVE, ["FIXTURE-000"], {}, "patient")
    _, verdict = verify(con, second.request_id, "FIX-v2-exact")
    assert gate.apply_decision(con, second.request_id, verdict) == ReleaseDecision.approve
    results = regression.rerun_history(con, "FIX-v2-exact")
    assert [result.request_id for result in results] == [first_id, second.request_id]
    assert all(result.verdict == VerdictName.FORGOTTEN for result in results)
    assert all(get_request(con, result.request_id).status == RequestStatus.APPROVED for result in results)
    assert get_version(con, "FIX-v2-exact").status == VersionStatus.active
    assert con.execute("SELECT 1 FROM request_events WHERE event = 'regression_failed'").fetchone() is None


def test_history_with_no_approvals_leaves_candidate_unchecked(removal):
    con, _ = removal
    assert regression.rerun_history(con, "FIX-v2-exact") == []
    assert get_version(con, "FIX-v2-exact").status == VersionStatus.candidate
    assert con.execute("SELECT 1 FROM request_events WHERE event = 'regression_failed'").fetchone() is None


def test_release_gate_checks_history_before_activating_a_passing_candidate(approved_removal):
    con, prior_id = approved_removal
    bundle = Path(__file__).parent / "fixtures" / "bundle_fixture_mm"
    import_bundle(con, bundle, allow_fixture=True)
    request = create_request(con, RequestType.REMOVE, ["MMFIX-000"], {}, "patient")
    _, verdict = verify(con, request.request_id, "M-v2-exact")
    assert gate.decide(verdict) == ReleaseDecision.approve
    assert gate.apply_decision(con, request.request_id, verdict) == ReleaseDecision.block
    assert kv_get(con, "active_version") == "FIX-v2-exact"
    assert get_version(con, "M-v2-exact").status == VersionStatus.quarantined
    assert get_request(con, prior_id).status == RequestStatus.APPROVED
    assert get_request(con, request.request_id).status == RequestStatus.SUBMITTED
    assert "regression_failed" in event_names(con, prior_id)
    assert con.execute("SELECT 1 FROM exclusions WHERE case_uid = ?", ("MMFIX-000",)).fetchone() is None


def test_rollback_stays_in_the_same_model_family(rollback_history):
    """4 Dec bug: the newest released version of ANY track was returned (an M-Lite head for a text request)."""
    con, _ = rollback_history
    other = get_version(con, "FIX-v2-exact").model_copy(update={"version_id": "M-v1@joint", "status": VersionStatus.active})
    con.execute("INSERT INTO model_versions (version_id, status, role, parent, run_id, json, created_at) "
                "VALUES (?,?,?,?,?,?,?)", ("M-v1@joint", "active", "original", None, None, other.model_dump_json(),
                                          "2026-02-01T00:00:00+00:00"))
    con.commit()
    assert rollback.safe_rollback_target(con) == "FIX-v2-exact"
    assert rollback.safe_rollback_target(con, same_track_as="FIX-v1") == "FIX-v2-exact"
