"""Request lifecycle. Owner: Niyati."""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta

from forgetcheck.contracts import Request, RequestStatus, RequestType, Verdict, utcnow
from forgetcheck.db.repo import log_event, tx
from forgetcheck.verifier.engine import get_request, latest_verdict


DEFAULT_TRIGGERS = {
    RequestType.REMOVE: "withdrawal",
    RequestType.CORRECT: "erroneous_record",
    RequestType.UPDATE: "guideline_change",
}


def _next_request_id(con) -> str:
    used = {row["request_id"] for row in con.execute("SELECT request_id FROM requests")}
    number = 1
    while f"FC-{number:03d}" in used:
        number += 1
    return f"FC-{number:03d}"


def create_request(con, type: RequestType, target_ids: list[str], payload: dict, requester_role: str) -> Request:
    """Runs the SIMULATED authority check against `roles`, inserts the row, logs 'request_created'."""
    request_type = RequestType(type)
    request_id = payload.get("request_id")
    if request_id is not None and not re.fullmatch(r"FC-[0-9]{3,}", str(request_id)):
        raise ValueError("request_id must use the FC-### format")

    with tx(con):
        # Take the write lock before looking for an unused ID.
        if not con.in_transaction:
            con.execute("BEGIN IMMEDIATE")
        role = con.execute(
            "SELECT may_request FROM roles WHERE role = ?", (requester_role,),
        ).fetchone()
        authority_ok = role is not None and request_type.value in json.loads(role["may_request"])
        created_at = utcnow()
        deadline = datetime.fromisoformat(created_at) + timedelta(days=30)
        request = Request(
            request_id=request_id or _next_request_id(con),
            type=request_type,
            target_ids=target_ids,
            payload=payload,
            requester_role=requester_role,
            authority_ok=authority_ok,
            trigger=payload.get("trigger", DEFAULT_TRIGGERS[request_type]),
            status=RequestStatus.SUBMITTED if authority_ok else RequestStatus.BLOCKED,
            created_at=created_at,
            deadline=deadline.isoformat(timespec="seconds"),
        )
        con.execute(
            "INSERT INTO requests (request_id, type, status, json, created_at) VALUES (?,?,?,?,?)",
            (request.request_id, request.type.value, request.status.value,
             request.model_dump_json(), request.created_at),
        )
        event_detail = {"authority_ok": authority_ok, "status": request.status.value}
        if not authority_ok:
            event_detail["reason"] = f"Role {requester_role} is not authorized to file {request_type.value}"
        log_event(con, request.request_id, requester_role, "request_created", event_detail)
    return request


def set_status(con, request_id: str, status: RequestStatus, actor_role: str, detail: dict | None = None) -> None:
    status = RequestStatus(status)
    if status == RequestStatus.APPROVED:
        raise ValueError("Only the release gate can approve a request")

    with tx(con):
        if not con.in_transaction:
            con.execute("BEGIN IMMEDIATE")
        request = get_request(con, request_id)
        if request.status == status:
            return
        previous_status = request.status
        request.status = status
        con.execute(
            "UPDATE requests SET status = ?, json = ? WHERE request_id = ?",
            (status.value, request.model_dump_json(), request_id),
        )
        log_event(con, request_id, actor_role, "status_changed", {
            **(detail or {}),
            "from": previous_status.value,
            "to": status.value,
        })


def request_counts(con) -> tuple[dict[RequestType, int], dict[RequestStatus, int]]:
    """Count all requests by type and status, independent of the recent list."""
    by_type = dict.fromkeys(RequestType, 0)
    by_status = dict.fromkeys(RequestStatus, 0)
    rows = con.execute("SELECT type, status, COUNT(*) AS total FROM requests GROUP BY type, status")
    for row in rows:
        by_type[RequestType(row["type"])] += row["total"]
        by_status[RequestStatus(row["status"])] += row["total"]
    return by_type, by_status


def recent_requests(con, limit: int = 10) -> list[tuple[Request, Verdict | None]]:
    """Return newest requests and their latest stored verifier results."""
    rows = con.execute("SELECT json FROM requests ORDER BY created_at DESC, rowid DESC LIMIT ?", (limit,))
    requests = [Request.model_validate_json(row["json"]) for row in rows]
    return [(request, latest_verdict(con, request.request_id)) for request in requests]


def requester_roles(con) -> list[str]:
    return [row["role"] for row in con.execute("SELECT role FROM roles ORDER BY role")]


def list_requests(con) -> list[Request]:
    rows = con.execute("SELECT json FROM requests ORDER BY created_at DESC, rowid DESC")
    return [Request.model_validate_json(row["json"]) for row in rows]


def verified_candidates(con, request_id: str) -> list[str]:
    rows = con.execute(
        "SELECT candidate_version FROM verdicts WHERE request_id = ? "
        "GROUP BY candidate_version ORDER BY MAX(id) DESC", (request_id,),
    )
    return [row["candidate_version"] for row in rows]
