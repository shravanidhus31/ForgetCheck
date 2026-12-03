"""Read-only evidence access for the verifier. Owner: Shravani.

The verifier reads the registry and serving tables directly (not through the serving code it is
auditing), so a bug or a fake in the serving layer cannot hide state from it.
"""
from __future__ import annotations

import json
import math

from forgetcheck.contracts import ModelVersion


def quantile(xs: list[float], q: float) -> float:
    s = sorted(xs)
    if not s:
        return float("nan")
    pos = (len(s) - 1) * q
    lo, hi = math.floor(pos), math.ceil(pos)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def median(xs: list[float]) -> float:
    return quantile(xs, 0.5)


def get_version(con, version_id: str) -> ModelVersion:
    row = con.execute("SELECT json FROM model_versions WHERE version_id = ?", (version_id,)).fetchone()
    if row is None:
        raise KeyError(f"unknown model version {version_id}")
    return ModelVersion.model_validate_json(row["json"])


def all_versions(con) -> list[ModelVersion]:
    return [ModelVersion.model_validate_json(r["json"]) for r in con.execute("SELECT json FROM model_versions")]


def scored_version_for(con, version: ModelVersion) -> str | None:
    """The version whose stored scores describe this version's WEIGHTS.

    A candidate made by a CPU method (RAG delete, refusal wrapper) keeps the same adapters, so its
    weights are scored by the version that has the identical adapter set and stored scores.
    """
    if con.execute("SELECT 1 FROM scores WHERE model_version = ? LIMIT 1", (version.version_id,)).fetchone():
        return version.version_id
    for v in all_versions(con):
        if v.adapters == version.adapters and con.execute(
                "SELECT 1 FROM scores WHERE model_version = ? LIMIT 1", (v.version_id,)).fetchone():
            return v.version_id
    return None


def scores(con, version_id: str, metric: str) -> dict[str, float]:
    return {r["case_uid"]: r["value"] for r in con.execute(
        "SELECT case_uid, value FROM scores WHERE model_version = ? AND metric = ?", (version_id, metric))}


def cases_in_pool(con, pool: str) -> list[str]:
    return [r["case_uid"] for r in con.execute("SELECT case_uid FROM cases WHERE pool = ? ORDER BY case_uid", (pool,))]


def trained_case_uids(con, version: ModelVersion) -> set[str]:
    """Every case in any training manifest of any adapter of this version (registry ground truth)."""
    out: set[str] = set()
    for adapter_id in version.adapters.values():
        row = con.execute("SELECT manifest_id FROM adapters WHERE adapter_id = ?", (adapter_id,)).fetchone()
        if row and row["manifest_id"]:
            out |= {r["case_uid"] for r in con.execute(
                "SELECT case_uid FROM manifest_items WHERE manifest_id = ?", (row["manifest_id"],))}
    return out


def probe_value(con, version_id: str, item_id: str, probe: str) -> float | None:
    row = con.execute("SELECT value FROM probes WHERE model_version = ? AND item_id = ? AND probe = ?",
                      (version_id, item_id, probe)).fetchone()
    return None if row is None or row["value"] is None else float(row["value"])


def active_docs_for(con, doc_ids: list[str]) -> list[str]:
    q = ",".join("?" * len(doc_ids))
    return [f'{r["doc_id"]}@{r["version"]}' for r in con.execute(
        f"SELECT doc_id, version FROM docs WHERE doc_id IN ({q}) AND status = 'active'", doc_ids)]


def cache_keys_citing(con, doc_ids: list[str]) -> list[str]:
    hits = []
    for r in con.execute("SELECT key, source_docs FROM cache"):
        srcs = json.loads(r["source_docs"] or "[]")
        if any(s.split("@")[0] in doc_ids for s in srcs):
            hits.append(r["key"])
    return hits


def same_site_case_uids(con, version: ModelVersion, targets: list[str]) -> set[str]:
    """Cases in the training manifests of the adapter(s) that were trained on a target (its own site)."""
    out: set[str] = set()
    for adapter_id in version.adapters.values():
        row = con.execute("SELECT manifest_id FROM adapters WHERE adapter_id = ?", (adapter_id,)).fetchone()
        if not (row and row["manifest_id"]):
            continue
        members = {r["case_uid"] for r in con.execute(
            "SELECT case_uid FROM manifest_items WHERE manifest_id = ?", (row["manifest_id"],))}
        if members & set(targets):
            out |= members
    return out


def is_head_request_version(con, version_id: str) -> bool:
    """True for an M-Lite request-level version (it has per-head versions 'id@img' etc.)."""
    return con.execute("SELECT 1 FROM model_versions WHERE version_id LIKE ? LIMIT 1",
                       (version_id + "@%",)).fetchone() is not None


def probed_version_for(con, version: ModelVersion) -> str | None:
    """The version whose stored PROBE answers describe this version's weights (identical adapters)."""
    if con.execute("SELECT 1 FROM probes WHERE model_version = ? LIMIT 1", (version.version_id,)).fetchone():
        return version.version_id
    for v in all_versions(con):
        if v.adapters == version.adapters and con.execute(
                "SELECT 1 FROM probes WHERE model_version = ? LIMIT 1", (v.version_id,)).fetchone():
            return v.version_id
    return None
