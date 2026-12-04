"""Evidence report / certificate built only from stored rows. Owner: Niyati."""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from datetime import datetime
from typing import Any

from forgetcheck.contracts import (
    Certificate, CheckResult, CheckStatus, Evidence, RemediationResult, Request, RequestType, Verdict,
    VerdictName,
)
from forgetcheck.db.repo import tx
from forgetcheck.verifier.data import get_version
from forgetcheck.verifier.engine import get_request, latest_verdict


MANDATORY_LIMITS = (
    "what the base model learned in pretraining",
    "retrieval logs",
    "calibration and subgroup checks (not in the MVP)",
    "pilot band: K references for one target",
)


class EvidenceCertificate(Certificate):
    """Certificate with the evidence snapshot needed to render it offline."""

    request_details: dict[str, Any]
    certificate_type: str
    checks: list[CheckResult]
    run_ids: list[str]
    per_head: dict[str, dict[str, Any]]
    deadline_outcome: str
    release_decision: str | None = None
    release_decided_at: str | None = None
    remediation_method: str | None = None


def _release_record(con, verdict: Verdict) -> tuple[dict, str | None]:
    row = con.execute(
        "SELECT at, detail FROM request_events "
        "WHERE request_id = ? AND event = 'release_decision' "
        "AND json_extract(detail, '$.candidate') = ? AND json_extract(detail, '$.verdict') = ? "
        "AND id > COALESCE((SELECT MAX(id) FROM request_events "
        "WHERE request_id = ? AND event = 'verified' "
        "AND json_extract(detail, '$.candidate') = ?), 0) "
        "ORDER BY id DESC LIMIT 1",
        (verdict.request_id, verdict.candidate_version, verdict.verdict.value,
         verdict.request_id, verdict.candidate_version),
    ).fetchone()
    return (json.loads(row["detail"]), row["at"]) if row else ({}, None)


def _deadline_outcome(request: Request, created_at: str, decision: str | None, decided_at: str | None) -> str:
    if request.deadline is None:
        return "no deadline recorded"
    deadline = datetime.fromisoformat(request.deadline)
    if decided_at and decision in {"approve", "block"}:
        return "met" if datetime.fromisoformat(decided_at) <= deadline else "not met"
    return "not met" if datetime.fromisoformat(created_at) > deadline else "pending"


def certificate(con, request_id: str) -> Certificate:
    """sha256 over the certificate JSON (without sha256) chained to the previous certificate."""
    with tx(con):
        if not con.in_transaction:
            con.execute("BEGIN IMMEDIATE")
        request = get_request(con, request_id)
        verdict = latest_verdict(con, request_id)
        if verdict is None:
            raise ValueError("Certificate requires a stored verdict")
        row = con.execute(
            "SELECT json, sha256 FROM evidence WHERE request_id = ? AND candidate_version = ? "
            "ORDER BY id DESC LIMIT 1", (request_id, verdict.candidate_version),
        ).fetchone()
        if row is None or hashlib.sha256(row["json"].encode("utf-8")).hexdigest() != row["sha256"]:
            raise ValueError("Certificate requires intact stored evidence")
        evidence = Evidence.model_validate_json(row["json"])
        if (evidence.request_id, evidence.candidate_version, evidence.rules_sha256) != (
            request_id, verdict.candidate_version, verdict.rules_sha256,
        ):
            raise ValueError("Stored evidence does not match the verdict")

        candidate = get_version(con, verdict.candidate_version)
        decision, decided_at = _release_record(con, verdict)
        baseline_id = evidence.raw.get("original_version") or candidate.parent_version
        before_id = decision.get("previous_active_version", baseline_id)
        versions = {"candidate": candidate.version_id}
        if before_id:
            versions["before"] = before_id
        if decision.get("decision") == "approve":
            versions["released"] = candidate.version_id

        job = con.execute(
            "SELECT result FROM jobs WHERE request_id = ? AND status = 'done' "
            "AND json_extract(result, '$.candidate_version') = ? ORDER BY rowid DESC LIMIT 1",
            (request_id, candidate.version_id),
        ).fetchone()
        method = RemediationResult.model_validate_json(job["result"]) if job else None
        method_name = method.method if method else None
        if method is None and candidate.role.startswith("candidate:"):
            method_name = candidate.role.removeprefix("candidate:")
        limits = list(MANDATORY_LIMITS)
        limits.extend(
            f"{check.name} (not applicable): {check.reason}"
            for check in evidence.checks if check.status == CheckStatus.NOT_APPLICABLE
        )
        per_head = {
            head: {"verdict": result["verdict"], "reasons": result.get("reasons", [])}
            for head, result in evidence.raw.get("per_head", {}).items()
        }
        if per_head or evidence.raw.get("track") == "M-Lite":
            limits.append("the frozen encoders (ResNet18, MiniLM) and what they learned in pretraining")
        if (method and (method.approach == "approximate" or method.method == "npo")) or candidate.role in {
            "candidate:npo", "candidate:approximate",
        }:
            limits.append(
                "Approximate methods are best understood as risk-reduction tools and may be inadequate "
                "where the trigger is consent-driven privacy erasure."
            )

        cert_type = "verification evidence"
        if verdict.verdict == VerdictName.NOT_IN_MODEL:
            cert_type = "not in model"
        elif request.type == RequestType.CORRECT:
            baseline = get_version(con, baseline_id) if baseline_id else None
            same_weights = baseline and candidate.base_model == baseline.base_model and candidate.adapters == baseline.adapters
            if (method and method.approach == "retrieval") or candidate.role == "candidate:rag_replace_record" or same_weights:
                cert_type = "retrieval-level correction: model weights not corrected"

        run_ids = {check.provenance.run_id for check in evidence.checks}
        run_ids.update(get_version(con, version_id).run_id for version_id in set(versions.values()))
        if method:
            run_ids.add(method.provenance.run_id)
        previous = con.execute("SELECT sha256 FROM certificates ORDER BY id DESC LIMIT 1").fetchone()
        cert = EvidenceCertificate(
            request_id=request_id,
            versions=versions,
            verdict=verdict,
            evidence_sha256=row["sha256"],
            checks_run=[check.name for check in evidence.checks if check.status != CheckStatus.NOT_APPLICABLE],
            not_covered=limits,
            provenance_summary=dict(Counter(check.provenance.kind.value for check in evidence.checks)),
            prev_cert_sha256=previous["sha256"] if previous else None,
            request_details=request.model_dump(mode="json", exclude={"payload"}),
            certificate_type=cert_type,
            checks=evidence.checks,
            run_ids=sorted(run_id for run_id in run_ids if run_id),
            per_head=per_head,
            deadline_outcome="pending",
            release_decision=decision.get("decision"),
            release_decided_at=decided_at,
            remediation_method=method_name,
        )
        cert.deadline_outcome = _deadline_outcome(request, cert.created_at, cert.release_decision, decided_at)
        canonical = json.dumps(
            cert.model_dump(mode="json", exclude={"sha256"}),
            sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        )
        cert.sha256 = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        con.execute(
            "INSERT INTO certificates (request_id, json, sha256, prev_sha256, created_at) VALUES (?,?,?,?,?)",
            (request_id, cert.model_dump_json(), cert.sha256, cert.prev_cert_sha256, cert.created_at),
        )
        return cert


def _cell(value: object) -> str:
    return "—" if value is None else " ".join(str(value).splitlines()).replace("|", r"\|")


def latest_certificate(con, request_id: str, candidate_version: str) -> EvidenceCertificate | None:
    row = con.execute(
        "SELECT json FROM certificates WHERE request_id = ? "
        "AND json_extract(json, '$.versions.candidate') = ? ORDER BY id DESC LIMIT 1",
        (request_id, candidate_version),
    ).fetchone()
    return EvidenceCertificate.model_validate_json(row["json"]) if row else None


def render_markdown(cert: Certificate) -> str:
    if not isinstance(cert, EvidenceCertificate):
        raise ValueError("Release note requires the stored certificate evidence snapshot")
    request = cert.request_details
    candidate = cert.versions["candidate"]
    before = cert.versions.get("before", "unrecorded")
    released = cert.versions.get("released", "no release recorded")
    method = cert.remediation_method.replace("_", " ") if cert.remediation_method else "unrecorded"
    utility = [
        f"- {check.name} ({check.status.value}, {check.provenance.label()}) — {check.reason}"
        for check in cert.checks if check.name.split("[", 1)[0] in {"utility", "heldout_floor"}
    ]
    lines = [
        "# Release note", "",
        f"Request {cert.request_id} sought {request['type'].lower()} for "
        f"{', '.join(request['target_ids'])}. Trigger: {request['trigger'] or 'unrecorded'}.",
        f"Version before: {before}. Candidate checked: {candidate}. Released version: {released}.",
        f"Remediation method: {method}.",
        f"Certificate type: {cert.certificate_type}.",
        f"Verifier verdict: **{cert.verdict.verdict.value}**. "
        f"Release decision: {cert.release_decision or 'unrecorded'}.",
        *[f"- {reason}" for reason in cert.verdict.reasons],
        "", "### Utility and performance", "",
        *(utility or ["No utility check is recorded for this verification."]),
        "", "## Request and evidence details", "",
        f"- Request status: {request['status']}",
        f"- Requester role: {request['requester_role']} (SIMULATED authority)",
        f"- Authority accepted: {request['authority_ok']}",
        f"- Submitted: {request['created_at']}",
        f"- Deadline: {request['deadline'] or 'unrecorded'} ({cert.deadline_outcome})",
        f"- Run IDs: {', '.join(cert.run_ids) or 'none recorded'}",
        f"- Rules SHA-256: `{cert.verdict.rules_sha256}`",
        f"- Evidence SHA-256: `{cert.evidence_sha256}`",
        f"- Certificate SHA-256: `{cert.sha256}`",
        f"- Previous certificate SHA-256: `{cert.prev_cert_sha256 or 'none'}`",
        "", "## Verification checks", "",
        "| Check | Layer | Status | Value | Threshold | Provenance | Reason |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for check in cert.checks:
        values = (check.name, check.layer.value, check.status.value, check.value,
                  check.threshold, check.provenance.label(), check.reason)
        lines.append("| " + " | ".join(map(_cell, values)) + " |")
    if cert.per_head:
        lines.extend(["", "## M-Lite per-head evidence", "", "| Head | Verdict | Reasons |",
                      "| --- | --- | --- |"])
        for head, result in cert.per_head.items():
            lines.append(f"| {_cell(head)} | {_cell(result['verdict'])} | {_cell(' '.join(result['reasons']))} |")
    lines.extend(["", "## Not covered", "", *[f"- {limit}" for limit in cert.not_covered], ""])
    return "\n".join(lines)
