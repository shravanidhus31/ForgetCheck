"""Safe rollback and quarantine. Owner: Niyati.
Rule: never return a version whose training manifests contain any id on the exclusion list."""
from __future__ import annotations

from forgetcheck._todo import todo


def safe_rollback_target(con) -> str | None:
    todo("Niyati", "safe_rollback_target")


def quarantine_adapter(con, adapter_id: str, reason: str) -> None:
    todo("Niyati", "quarantine_adapter")
