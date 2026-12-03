"""Safe rollback and quarantine. Owner: Niyati.
Rule: never return a version whose training manifests contain any id on the exclusion list."""
from __future__ import annotations

from forgetcheck._todo import todo
from forgetcheck.db.repo import log_event, tx
from forgetcheck.registry.lineage import lineage
from forgetcheck.verifier.engine import get_request


def safe_rollback_target(con) -> str | None:
    todo("Niyati", "safe_rollback_target")


def quarantine_adapter(con, adapter_id: str, reason: str) -> None:
    with tx(con):
        _quarantine_adapter(con, adapter_id, reason, request_id=None)


def _quarantine_adapter(con, adapter_id: str, reason: str, request_id: str | None) -> None:
    updated = con.execute(
        "UPDATE adapters SET status = 'quarantined' WHERE adapter_id = ?", (adapter_id,),
    )
    if updated.rowcount == 0:
        raise KeyError(f"unknown adapter {adapter_id}")
    log_event(con, request_id, "ml_engineer", "adapter_quarantined", {
        "adapter_id": adapter_id,
        "reason": reason,
    })


def contain(con, request_id: str, action: str, reason: str) -> None:
    """Porter Box 2 step 3, containment while a request is being fixed:
    action in {"continue", "restrict", "suspend", "rollback"}. "restrict"/"suspend" quarantine the affected
    adapter(s) from lineage; "rollback" uses safe_rollback_target(). Always writes an audit event."""
    if action not in {"continue", "restrict", "suspend", "rollback"}:
        raise ValueError(f"unknown containment action {action}")

    rollback_error = None
    detail = {"action": action, "reason": reason}
    with tx(con):
        request = get_request(con, request_id)
        if action in {"restrict", "suspend"}:
            adapter_ids = sorted({
                adapter_id
                for target_id in request.target_ids
                for adapter_id in lineage(con, target_id).adapters
            })
            for adapter_id in adapter_ids:
                _quarantine_adapter(con, adapter_id, reason, request_id)
            detail["adapter_ids"] = adapter_ids
        elif action == "rollback":
            try:
                detail["rollback_target"] = safe_rollback_target(con)
            except NotImplementedError as exc:
                detail["outcome"] = "unavailable"
                rollback_error = exc
        log_event(con, request_id, "ml_engineer", "containment", detail)

    if rollback_error is not None:
        raise rollback_error
