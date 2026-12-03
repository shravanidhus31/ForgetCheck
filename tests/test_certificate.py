"""Known-answer certificates built from stored FIXTURE evidence."""
import hashlib
import json
from contextlib import closing
from pathlib import Path

import pytest

from forgetcheck import __main__ as cli
from forgetcheck.contracts import (
    CheckResult, CheckStatus, Evidence, Layer, ProvKind, Provenance, ReleaseDecision,
    RequestType, Verdict, VerdictName,
)
from forgetcheck.db.repo import connect, kv_set
from forgetcheck.governance.certificate import certificate, render_markdown
from forgetcheck.governance.gate import apply_decision
from forgetcheck.governance.requests import create_request
from forgetcheck.remediation.import_bundle import import_bundle
from forgetcheck.verifier.data import get_version
from forgetcheck.verifier.engine import verify
from forgetcheck.verifier.rules import load_rules


@pytest.fixture
def con(tmp_path, monkeypatch):
    with closing(connect(tmp_path / "certificates.db")) as db:
        monkeypatch.setattr(cli, "connect", lambda: db)
        cli.cmd_init()
        for bundle in ("bundle_fixture", "bundle_fixture_mm", "bundle_fixture_correct"):
            import_bundle(db, Path(__file__).parent / "fixtures" / bundle, allow_fixture=True)
        yield db


def digest(data):
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def verify_removal(con, target="FIXTURE-000", candidate="FIX-v2-exact"):
    request = create_request(con, RequestType.REMOVE, [target], {}, "patient")
    evidence, verdict = verify(con, request.request_id, candidate)
    return request, evidence, verdict


def test_certificate_hash_covers_stored_evidence_and_release(con):
    kv_set(con, "active_version", "FIX-base")
    con.commit()
    request, evidence, verdict = verify_removal(con)
    apply_decision(con, request.request_id, verdict)
    cert = certificate(con, request.request_id)
    assert cert.versions == {"before": "FIX-base", "candidate": "FIX-v2-exact", "released": "FIX-v2-exact"}
    assert cert.checks == evidence.checks
    assert cert.verdict.rules_sha256 == evidence.rules_sha256
    assert cert.request_details["target_ids"] == request.target_ids
    assert cert.run_ids == [get_version(con, "FIX-v2-exact").run_id]
    assert cert.deadline_outcome == "met"
    row, = con.execute("SELECT json, sha256 FROM certificates").fetchall()
    stored = json.loads(row["json"])
    assert stored.pop("sha256") == row["sha256"] == cert.sha256 == digest(stored)
    stored["checks"][0]["reason"] = "altered"
    assert digest(stored) != cert.sha256
    markdown = render_markdown(cert)
    assert markdown.startswith("# Release note")
    assert "exact retrain" in markdown.split("## Request and evidence details")[0]
    assert "Utility" in markdown and "Threshold" in markdown and "FIXTURE" in markdown
    assert cert.evidence_sha256 == con.execute("SELECT sha256 FROM evidence").fetchone()["sha256"]


def test_certificates_chain_across_requests(con):
    first, _, _ = verify_removal(con)
    second, _, _ = verify_removal(con, target="FIXTURE-008")
    a = certificate(con, first.request_id)
    b = certificate(con, second.request_id)
    assert a.prev_cert_sha256 is None
    assert b.prev_cert_sha256 == a.sha256
    assert b.sha256 == digest(b.model_dump(mode="json", exclude={"sha256"}))
    assert con.execute("SELECT prev_sha256 FROM certificates ORDER BY id DESC LIMIT 1").fetchone()[0] == a.sha256


def test_never_trained_certificate_is_not_in_model(con):
    request, _, _ = verify_removal(con, target="FIXTURE-008")
    cert = certificate(con, request.request_id)
    assert cert.certificate_type == "not in model"
    assert "Certificate type: not in model" in render_markdown(cert)
    assert cert.deadline_outcome == "pending"
    assert "released" not in cert.versions


def test_mlite_certificate_has_head_evidence_and_coverage_limits(con):
    request, evidence, _ = verify_removal(con, "MMFIX-000", "M-v2-partial")
    cert = certificate(con, request.request_id)
    assert {head: row["verdict"] for head, row in cert.per_head.items()} == {
        head: row["verdict"] for head, row in evidence.raw["per_head"].items()
    }
    assert {
        "what the base model learned in pretraining",
        "retrieval logs",
        "calibration and subgroup checks (not in the MVP)",
        "pilot band: K references for one target",
        "the frozen encoders (ResNet18, MiniLM) and what they learned in pretraining",
    }.issubset(cert.not_covered)
    assert all(any(check.name in limit for limit in cert.not_covered)
               for check in evidence.checks if check.status == CheckStatus.NOT_APPLICABLE)
    markdown = render_markdown(cert)
    assert "| img | STILL REMEMBERED |" in markdown
    assert "| joint | FORGOTTEN |" in markdown


def test_retrieval_only_correction_is_labelled_from_stored_versions(con):
    request = create_request(con, RequestType.CORRECT, ["FACT-001"], {}, "clinician")
    baseline = get_version(con, "K-v1")
    candidate = baseline.model_copy(update={
        "version_id": "K-rag-fixture", "parent_version": baseline.version_id,
        "role": "candidate:rag_replace_record",
    })
    con.execute(
        "INSERT INTO model_versions (version_id, status, json, created_at) VALUES (?, ?, ?, ?)",
        (candidate.version_id, candidate.status.value, candidate.model_dump_json(), request.created_at),
    )
    # Fixture upstream output for the certificate only. The CORRECT verifier is teammate-owned.
    provenance = Provenance(kind=ProvKind.FIXTURE)
    check = CheckResult(name="retrieval", layer=Layer.rag, status=CheckStatus.PASS,
                        reason="fixture retrieval matches", provenance=provenance)
    rules_hash = load_rules().sha256
    evidence = Evidence(request_id=request.request_id, candidate_version=candidate.version_id,
                        checks=[check], rules_sha256=rules_hash)
    verdict = Verdict(request_id=request.request_id, candidate_version=candidate.version_id,
                      verdict=VerdictName.INCONCLUSIVE, release=ReleaseDecision.hold,
                      reasons=["fixture weights unchanged"], rules_sha256=rules_hash)
    data = evidence.model_dump_json()
    con.execute(
        "INSERT INTO evidence (request_id,candidate_version,json,sha256,computed_at) VALUES (?,?,?,?,?)",
        (request.request_id, candidate.version_id, data, hashlib.sha256(data.encode()).hexdigest(), evidence.computed_at),
    )
    con.execute(
        "INSERT INTO verdicts (request_id,candidate_version,verdict,release,json,computed_at) VALUES (?,?,?,?,?,?)",
        (request.request_id, candidate.version_id, verdict.verdict.value, verdict.release.value,
         verdict.model_dump_json(), verdict.computed_at),
    )
    con.commit()
    cert = certificate(con, request.request_id)
    assert cert.certificate_type == "retrieval-level correction: model weights not corrected"
    assert cert.verdict.verdict == VerdictName.INCONCLUSIVE
    assert cert.certificate_type in render_markdown(cert)


def test_approximate_method_discloses_limitation_and_missed_deadline(con):
    request, _, verdict = verify_removal(con)
    con.execute(
        "UPDATE requests SET json = json_set(json, '$.deadline', ?) WHERE request_id = ?",
        ("2020-01-01T00:00:00+00:00", request.request_id),
    )
    con.execute(
        "UPDATE model_versions SET json = json_set(json, '$.role', ?) WHERE version_id = ?",
        ("candidate:npo", verdict.candidate_version),
    )
    con.commit()
    cert = certificate(con, request.request_id)
    assert cert.deadline_outcome == "not met"
    assert any("risk-reduction tools" in item for item in cert.not_covered)
