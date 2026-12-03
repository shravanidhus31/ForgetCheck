"""Remediation methods that run live on the CPU. Owner: Anuj.
Methods: rag_delete, guideline_version_update, cache_invalidate, refusal_wrapper, rag_replace_record.
Each writes a `jobs` row (queued -> running -> done/failed) and an audit-log event, and registers
a new model version when serving state changes (rag_snapshot_id / cache_epoch)."""
from __future__ import annotations

from forgetcheck._todo import todo
from forgetcheck.contracts import RemediationResult


def run_cpu_method(con, request_id: str, method: str, **kwargs) -> RemediationResult:
    todo("Anuj", f"run_cpu_method({method})")
