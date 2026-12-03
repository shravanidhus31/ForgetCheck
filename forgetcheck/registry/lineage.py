"""Registries and lineage. Owner: Niyati. Keep these signatures (plan section 11.2)."""
from __future__ import annotations

from forgetcheck._todo import todo
from forgetcheck.contracts import Lineage


def was_trained(con, case_uid: str, version_id: str) -> bool:
    """True if any adapter of `version_id` was trained on a manifest containing `case_uid`.
    Path: model_versions.json.adapters -> adapters.manifest_id -> manifest_items."""
    todo("Niyati", "was_trained")


def lineage(con, target_id: str) -> Lineage:
    """Everything the target touches: sites, manifests, adapters, model versions, RAG docs, cache keys.
    in_training = target is in at least one manifest. Read-only queries; no writes."""
    todo("Niyati", "lineage")
