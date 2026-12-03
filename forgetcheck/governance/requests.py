"""Request lifecycle. Owner: Niyati."""
from __future__ import annotations

from forgetcheck._todo import todo
from forgetcheck.contracts import Request, RequestStatus, RequestType


def create_request(con, type: RequestType, target_ids: list[str], payload: dict, requester_role: str) -> Request:
    """Runs the SIMULATED authority check against `roles`, inserts the row, logs 'request_created'."""
    todo("Niyati", "create_request")


def set_status(con, request_id: str, status: RequestStatus, actor_role: str, detail: dict | None = None) -> None:
    todo("Niyati", "set_status")
