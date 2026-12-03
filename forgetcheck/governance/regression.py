"""Historical regression: re-run stored checks of earlier requests on a new version. Owner: Niyati."""
from __future__ import annotations

from contextlib import nullcontext
import json

from forgetcheck.contracts import ReleaseDecision, RequestStatus, Verdict, VersionStatus
from forgetcheck.db.repo import kv_get, log_event, tx
from forgetcheck.governance.gate import _set_version_status, decide
from forgetcheck.verifier.engine import verify


def rerun_history(con, version_id: str) -> list[Verdict]:
    """Recheck approved requests and quarantine a version if any recheck fails."""
    # The release gate can call this inside its activation transaction.
    with (nullcontext() if con.in_transaction else tx(con)):
        if not con.in_transaction:
            con.execute("BEGIN IMMEDIATE")
        approved = con.execute(
            "SELECT request_id FROM requests WHERE status = ? ORDER BY created_at, request_id",
            (RequestStatus.APPROVED.value,),
        ).fetchall()
        results = []
        failed = False
        for row in approved:
            request_id = row["request_id"]
            _, verdict = verify(con, request_id, version_id, store=False)
            results.append(verdict)
            decision = decide(verdict)
            if decision != ReleaseDecision.approve:
                failed = True
                log_event(con, request_id, "auditor", "regression_failed", {
                    "candidate": version_id,
                    "verdict": verdict.verdict.value,
                    "decision": decision.value,
                    "reasons": verdict.reasons,
                    "rules_sha256": verdict.rules_sha256,
                })
        if failed:
            _set_version_status(con, version_id, VersionStatus.quarantined)
            if kv_get(con, "active_version") == version_id:
                con.execute("DELETE FROM kv WHERE key = ?", ("active_version",))
        return results


def regression_failures(con, version_id: str) -> list[dict]:
    rows = con.execute(
        "SELECT request_id, at, detail FROM request_events WHERE event = 'regression_failed' "
        "AND json_extract(detail, '$.candidate') = ? ORDER BY id DESC", (version_id,),
    )
    return [
        {"Request": row["request_id"], "Time (UTC)": row["at"], **json.loads(row["detail"]),
         "Provenance": "LIVE"}
        for row in rows
    ]
