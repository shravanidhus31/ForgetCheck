"""Create demo requests through intake using targets already in the registry."""
from sqlite3 import IntegrityError

from forgetcheck.contracts import RequestType, RunInfo
from forgetcheck.governance.requests import create_request, list_requests
from forgetcheck.verifier.engine import get_request


def _run_tracks(con) -> dict[str, RunInfo]:
    runs = [
        RunInfo.model_validate_json(row["json"])
        for row in con.execute("SELECT json FROM runs ORDER BY fixture, imported_at DESC, rowid DESC")
    ]
    tracks = {}
    for run in runs:
        kind = run.kind.lower()
        if kind.startswith("r2") or "facts" in run.settings:
            track = "correct"
        elif kind.startswith("m1") or "f1m" in run.settings:
            track = "multimodal"
        elif kind.startswith("r1") or run.fixture:
            track = "text"
        else:
            continue
        tracks.setdefault(track, run)
    if any(not run.fixture for run in tracks.values()):
        return {track: run for track, run in tracks.items() if not run.fixture}
    return tracks


def _removal_target(con, run: RunInfo) -> str | None:
    target = run.settings.get("target")
    if target or not run.fixture:
        return target
    # Older fixtures record the target on their reference versions.
    rows = con.execute(
        "SELECT DISTINCT target.value FROM model_versions AS v, json_each(v.json, '$.excluded_ids') AS target "
        "WHERE v.run_id = ? AND v.role = 'reference'", (run.run_id,),
    ).fetchall()
    return rows[0][0] if len(rows) == 1 else None


def _never_trained_target(con, run: RunInfo) -> str | None:
    target = run.settings.get("never_trained")
    if target or not run.fixture:
        return target
    row = con.execute(
        "SELECT s.case_uid FROM scores AS s WHERE s.run_id = ? AND s.pool = 'decoy' "
        "AND NOT EXISTS (SELECT 1 FROM manifest_items AS m WHERE m.case_uid = s.case_uid) "
        "ORDER BY s.case_uid LIMIT 1", (run.run_id,),
    ).fetchone()
    return row["case_uid"] if row else None


def _guideline_update(con) -> dict | None:
    row = con.execute(
        "SELECT current.doc_id, current.version, current.effective_date, MAX(previous.version) AS old_version "
        "FROM docs AS current JOIN docs AS previous ON previous.doc_id = current.doc_id "
        "AND previous.kind = 'guideline' AND previous.status = 'superseded' AND previous.version < current.version "
        "WHERE current.kind = 'guideline' AND current.status = 'active' "
        "GROUP BY current.doc_id, current.version ORDER BY current.doc_id, current.version DESC LIMIT 1"
    ).fetchone()
    if row is None:
        return None
    return {"guideline_id": row["doc_id"], "old_version": row["old_version"],
            "new_version": row["version"], "effective_date": row["effective_date"]}


def _existing_outcome(request, kind: RequestType, targets: list[str]) -> str:
    if request.authority_ok and request.type == kind and sorted(request.target_ids) == sorted(targets):
        return "existing"
    return "conflict: existing request differs"


def seed_demo(con) -> dict[str, str]:
    """Create named requests idempotently and report unavailable inputs or ID conflicts."""
    tracks = _run_tracks(con)
    planned = {}
    messages = {}
    for request_id, track, find_target in (
        ("FC-001", "text", _removal_target),
        ("FC-004", "text", _never_trained_target),
        ("FC-005", "multimodal", _removal_target),
    ):
        run = tracks.get(track)
        target = find_target(con, run) if run else None
        if target:
            planned[request_id] = (RequestType.REMOVE, [target], {"run_id": run.run_id}, "patient")
        else:
            messages[request_id] = "pending: no stored run target"

    correct = tracks.get("correct")
    facts = correct.settings.get("facts") if correct else None
    if facts:
        planned["FC-002"] = (RequestType.CORRECT, list(facts), {
            "run_id": correct.run_id, "records": correct.settings.get("records", {}),
        }, "clinician")
    else:
        messages["FC-002"] = "pending: no stored correction facts"

    update = _guideline_update(con)
    if update:
        planned["FC-003"] = (RequestType.UPDATE, [update["guideline_id"]], update, "guideline_committee")
    else:
        messages["FC-003"] = "pending: no stored guideline version pair"

    existing = {request.request_id: request for request in list_requests(con)}
    for request_id, (kind, targets, payload, role) in planned.items():
        if request_id in existing:
            messages[request_id] = _existing_outcome(existing[request_id], kind, targets)
            continue
        try:
            created = create_request(con, kind, targets, {"request_id": request_id, **payload}, role)
        except IntegrityError as exc:
            try:
                request = get_request(con, request_id)
            except KeyError:
                raise exc from None
            messages[request_id] = _existing_outcome(request, kind, targets)
        else:
            messages[request_id] = "created" if created.authority_ok else "created: blocked by role policy"
    return dict(sorted(messages.items()))
