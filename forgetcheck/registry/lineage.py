"""Registries and lineage. Owner: Niyati. Keep these signatures (plan section 11.2)."""
from __future__ import annotations

from forgetcheck.contracts import Lineage, Pool, Provenance
from forgetcheck.verifier.data import all_versions, cache_keys_citing, get_version, trained_case_uids


def was_trained(con, case_uid: str, version_id: str) -> bool:
    """True if any adapter of `version_id` was trained on a manifest containing `case_uid`.
    Path: model_versions.json.adapters -> adapters.manifest_id -> manifest_items."""
    return case_uid in trained_case_uids(con, get_version(con, version_id))


def _training_rows(con, target_id):
    return con.execute(
        "SELECT m.manifest_id, m.site, a.adapter_id "
        "FROM manifest_items AS item "
        "JOIN manifests AS m ON m.manifest_id = item.manifest_id "
        "LEFT JOIN adapters AS a ON a.manifest_id = m.manifest_id "
        "WHERE item.case_uid = ?",
        (target_id,),
    ).fetchall()


def document_versions(con, target_id: str) -> list[dict]:
    """Return document version metadata without loading document contents."""
    return [
        {"Document": f'{row["doc_id"]}@{row["version"]}', "Status": row["status"],
         "Provenance": Provenance.model_validate_json(row["prov_json"]).label()}
        for row in con.execute(
            "SELECT doc_id, version, status, prov_json FROM docs WHERE doc_id = ? ORDER BY version",
            (target_id,),
        )
    ]


def lineage(con, target_id: str) -> Lineage:
    """Everything the target touches: sites, manifests, adapters, model versions, RAG docs, cache keys.
    in_training = target is in at least one manifest. Read-only queries; no writes."""
    rows = _training_rows(con, target_id)
    adapters = {row["adapter_id"] for row in rows if row["adapter_id"] is not None}
    versions = [
        version.version_id
        for version in all_versions(con)
        if adapters.intersection(version.adapters.values())
    ]
    # Keep affected heads adjacent to their request-level version in the flat contract.
    versions.sort(key=lambda version_id: (version_id.partition("@")[0], version_id))
    docs = con.execute(
        "SELECT doc_id, version FROM docs WHERE doc_id = ? ORDER BY version",
        (target_id,),
    )
    return Lineage(
        target_id=target_id,
        in_training=bool(rows),
        sites=sorted({row["site"] for row in rows if row["site"] is not None}),
        manifests=sorted({row["manifest_id"] for row in rows}),
        adapters=sorted(adapters),
        model_versions=versions,
        rag_docs=[f'{row["doc_id"]}@{row["version"]}' for row in docs],
        cache_keys=sorted(cache_keys_citing(con, [target_id])),
    )


def training_links(con, target_id: str) -> list[tuple[str, str]]:
    """Return actual adapter-to-version links for the target's training footprint."""
    adapter_ids = {row["adapter_id"] for row in _training_rows(con, target_id)}
    return sorted(
        (adapter, version.version_id)
        for version in all_versions(con)
        for adapter in adapter_ids.intersection(version.adapters.values())
    )


def record_status(con, case_uid: str) -> dict[str, str]:
    """Return licence and consent for a registered case."""
    row = con.execute(
        "SELECT cases.pool, exclusions.case_uid AS excluded_case "
        "FROM cases LEFT JOIN exclusions ON exclusions.case_uid = cases.case_uid "
        "WHERE cases.case_uid = ?",
        (case_uid,),
    ).fetchone()
    if row is None:
        raise KeyError(f"unknown case {case_uid}")
    licence = (
        "MultiCaRe v3.0.1, per-item licence"
        if row["pool"] == Pool.site_M
        else "CC BY-NC-SA 4.0 (PMC-Patients V2)"
    )
    consent = "withdrawn" if row["excluded_case"] is not None else "active (SIMULATED)"
    return {"licence": licence, "consent": consent}
