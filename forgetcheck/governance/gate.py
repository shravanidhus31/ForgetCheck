"""Release gate. Owner: Niyati. The decision comes ONLY from the verdict; there is no override."""
from __future__ import annotations

from forgetcheck.contracts import Request, RequestStatus, RequestType, ReleaseDecision, Verdict, VersionStatus, utcnow
from forgetcheck.db.repo import kv_get, kv_set, log_event, tx
from forgetcheck.verifier.data import get_version
from forgetcheck.verifier.engine import get_request, latest_verdict
from forgetcheck.verifier.rules import load_rules


REQUEST_STATUS = {
    ReleaseDecision.approve: RequestStatus.APPROVED,
    ReleaseDecision.hold: RequestStatus.HELD,
    ReleaseDecision.block: RequestStatus.BLOCKED,
}


def decide(verdict: Verdict) -> ReleaseDecision:
    rules = load_rules()["release"]
    matches = [decision for decision in ReleaseDecision if verdict.verdict.value in rules[decision.value]]
    if len(matches) != 1:
        raise ValueError(f"Expected one release rule for {verdict.verdict.value}")
    return matches[0]


def _set_version_status(con, version_id: str, status: VersionStatus) -> None:
    version = get_version(con, version_id)
    version.status = status
    con.execute(
        "UPDATE model_versions SET status = ?, json = ? WHERE version_id = ?",
        (status.value, version.model_dump_json(), version_id),
    )


def _exclude_removed_cases(con, request: Request) -> None:
    for case_uid in request.target_ids:
        inserted = con.execute(
            "INSERT INTO exclusions (case_uid, request_id, at) VALUES (?,?,?) "
            "ON CONFLICT(case_uid) DO NOTHING",
            (case_uid, request.request_id, utcnow()),
        )
        if inserted.rowcount:
            log_event(con, request.request_id, "auditor", "case_excluded", {"case_uid": case_uid})


def apply_decision(con, request_id: str, verdict: Verdict) -> ReleaseDecision:
    """Apply the YAML decision for the latest stored verdict for this request and candidate."""
    with tx(con):
        if not con.in_transaction:
            con.execute("BEGIN IMMEDIATE")
        stored = latest_verdict(con, request_id, verdict.candidate_version)
        if stored is None or stored != verdict:
            raise ValueError("Release requires a matching stored verdict")

        decision = decide(stored)
        request = get_request(con, request_id)
        candidate = stored.candidate_version
        previous = kv_get(con, "active_version")
        if decision == ReleaseDecision.approve:
            from forgetcheck.governance.regression import rerun_history

            if get_version(con, candidate).status == VersionStatus.quarantined:
                return ReleaseDecision.block
            if previous != candidate:
                history = rerun_history(con, candidate)
                if any(decide(result) != ReleaseDecision.approve for result in history):
                    return ReleaseDecision.block
            if previous and previous != candidate:
                _set_version_status(con, previous, VersionStatus.retired)
            _set_version_status(con, candidate, VersionStatus.active)
            kv_set(con, "active_version", candidate)
            if request.type == RequestType.REMOVE:
                _exclude_removed_cases(con, request)

        previous_status = request.status
        request.status = REQUEST_STATUS[decision]
        con.execute(
            "UPDATE requests SET status = ?, json = ? WHERE request_id = ?",
            (request.status.value, request.model_dump_json(), request_id),
        )
        log_event(con, request_id, "auditor", "release_decision", {
            "candidate": candidate, "verdict": stored.verdict.value, "decision": decision.value,
            "from": previous_status.value, "to": request.status.value,
            "previous_active_version": previous,
        })
        if decision == ReleaseDecision.block:
            log_event(con, request_id, "auditor", "escalated_to_safety_committee (SIMULATED)", {
                "candidate": candidate, "verdict": stored.verdict.value, "reasons": stored.reasons,
            })
    return decision
