"""Safe rollback and quarantine. Owner: Niyati.
Rule: never return a version whose training manifests contain any id on the exclusion list."""
from __future__ import annotations

from forgetcheck.contracts import ModelVersion, VersionStatus
from forgetcheck.db.repo import kv_get, kv_set, log_event, tx
from forgetcheck.governance.gate import _set_version_status
from forgetcheck.registry.lineage import lineage
from forgetcheck.verifier.data import trained_case_uids
from forgetcheck.verifier.engine import get_request


def _track(version: ModelVersion) -> tuple:
    """Versions are interchangeable only within one model family, named by the version-id prefix
    (T = text removal track, K = correction track, M = M-Lite; a base version such as T-base belongs to its
    family). A per-head M-Lite version (id contains '@') only replaces another per-head version.
    Base model alone is not enough: T and K share Llama-3.2-1B."""
    return version.version_id.split("-")[0], "@" in version.version_id


def safe_rollback_target(con, same_track_as: str | None = None) -> str | None:
    """Find the newest released version with complete, exclusion-free training lineage, in the same model
    family as `same_track_as` (default: the active version). Fix 4 Dec: without the family filter the newest
    released version of ANY track was returned (e.g. an M-Lite head for a text request)."""
    ref_id = same_track_as or kv_get(con, "active_version")
    ref_row = con.execute("SELECT json FROM model_versions WHERE version_id = ?", (ref_id,)).fetchone() if ref_id else None
    ref_track = _track(ModelVersion.model_validate_json(ref_row["json"])) if ref_row else None
    excluded = {row["case_uid"] for row in con.execute("SELECT case_uid FROM exclusions")}
    usable_adapters = {
        row["adapter_id"] for row in con.execute(
            "SELECT a.adapter_id FROM adapters AS a "
            "JOIN manifests AS m ON m.manifest_id = a.manifest_id WHERE a.status = 'ok'"
        )
    }
    rows = con.execute(
        "SELECT json FROM model_versions WHERE status IN (?, ?) "
        "ORDER BY julianday(created_at) DESC, rowid DESC",
        (VersionStatus.active.value, VersionStatus.retired.value),
    )
    for row in rows:
        version = ModelVersion.model_validate_json(row["json"])
        if ref_track is not None and _track(version) != ref_track:
            continue
        if usable_adapters.issuperset(version.adapters.values()) and excluded.isdisjoint(
            trained_case_uids(con, version)
        ):
            return version.version_id
    return None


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


def _quarantine_target_adapters(con, request_id: str, target_ids: list[str], reason: str) -> list[str]:
    adapter_ids = sorted({
        adapter_id
        for target_id in target_ids
        for adapter_id in lineage(con, target_id).adapters
    })
    for adapter_id in adapter_ids:
        _quarantine_adapter(con, adapter_id, reason, request_id)
    return adapter_ids


def contain(con, request_id: str, action: str, reason: str) -> None:
    """Porter Box 2 step 3, containment while a request is being fixed:
    action in {"continue", "restrict", "suspend", "rollback"}. "restrict"/"suspend" quarantine the affected
    adapter(s) from lineage; "rollback" uses safe_rollback_target(). Always writes an audit event."""
    if action not in {"continue", "restrict", "suspend", "rollback"}:
        raise ValueError(f"unknown containment action {action}")

    detail = {"action": action, "reason": reason}
    with tx(con):
        if action == "rollback" and not con.in_transaction:
            con.execute("BEGIN IMMEDIATE")
        request = get_request(con, request_id)
        if action in {"restrict", "suspend"}:
            detail["adapter_ids"] = _quarantine_target_adapters(con, request_id, request.target_ids, reason)
        elif action == "rollback":
            previous = kv_get(con, "active_version")
            target = safe_rollback_target(con)
            detail.update(previous_version=previous, rollback_target=target)
            if target is None:
                detail["adapter_ids"] = _quarantine_target_adapters(con, request_id, request.target_ids, reason)
                if previous:
                    _set_version_status(con, previous, VersionStatus.quarantined)
                    con.execute("DELETE FROM kv WHERE key = ?", ("active_version",))
                detail["outcome"] = "quarantined"
            else:
                if previous and previous != target:
                    _set_version_status(con, previous, VersionStatus.retired)
                _set_version_status(con, target, VersionStatus.active)
                kv_set(con, "active_version", target)
                detail["outcome"] = "retained" if previous == target else "rolled_back"
        log_event(con, request_id, "ml_engineer", "containment", detail)
