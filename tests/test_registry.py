"""Known-answer lineage tests against the development bundles."""
from contextlib import closing
from pathlib import Path

import pytest

from forgetcheck.contracts import Provenance, ProvKind
from forgetcheck.db.repo import connect, init_db
from forgetcheck.registry import lineage as registry
from forgetcheck.remediation.import_bundle import import_bundle
from forgetcheck.verifier.data import all_versions


@pytest.fixture
def con(tmp_path):
    fixtures = Path(__file__).parent / "fixtures"
    with closing(connect(tmp_path / "registry.db")) as db:
        init_db(db)
        for bundle in ("bundle_fixture", "bundle_fixture_mm", "bundle_fixture_correct"):
            import_bundle(db, fixtures / bundle, allow_fixture=True)
        yield db


def test_training_membership_follows_the_version_adapters(con):
    assert registry.was_trained(con, "FIXTURE-000", "FIX-v1")
    assert not registry.was_trained(con, "FIXTURE-000", "FIX-v2-exact")


def test_never_trained_case_is_in_no_version(con):
    assert not any(
        registry.was_trained(con, "FIXTURE-008", version.version_id)
        for version in all_versions(con)
    )
    result = registry.lineage(con, "FIXTURE-008")
    assert not result.in_training
    assert result.model_versions == []


def test_multimodal_heads_are_grouped_with_their_version(con):
    target = "MMFIX-000"
    heads = ["M-v1@img", "M-v1@joint", "M-v1@txt"]
    assert all(registry.was_trained(con, target, version) for version in heads)
    versions = registry.lineage(con, target).model_versions
    start = versions.index("M-v1")
    assert versions[start + 1:start + 4] == heads


def test_lineage_lists_the_training_chain(con):
    result = registry.lineage(con, "FIXTURE-000")
    assert result.in_training
    assert result.sites == ["B"]
    assert "FIX-mB-full" in result.manifests
    assert "FIX-B-v1" in result.adapters
    assert "FIX-v1" in result.model_versions
    assert "FIX-v2-exact" not in result.model_versions


def test_serving_lineage_includes_historical_docs_and_exact_cache_citations(con):
    prov = Provenance(kind=ProvKind.FIXTURE).model_dump_json()
    con.executemany(
        "INSERT INTO docs (doc_id, version, kind, text, status, prov_json) VALUES (?,?,?,?,?,?)",
        [("FIXTURE-000", version, "case", "", status, prov)
         for version, status in enumerate(("superseded", "deleted", "active"), start=1)],
    )
    con.executemany(
        "INSERT INTO cache (key, question, answer, source_docs, model_version, created_at) "
        "VALUES (?, '', '', ?, 'FIX-v1', 'now')",
        [("affected", '["FIXTURE-000@2"]'), ("other", '["FIXTURE-000-extra@2"]')],
    )
    result = registry.lineage(con, "FIXTURE-000")
    assert result.rag_docs == ["FIXTURE-000@1", "FIXTURE-000@2", "FIXTURE-000@3"]
    assert result.cache_keys == ["affected"]


def test_record_status_uses_the_case_pool_and_exclusions(con):
    assert registry.record_status(con, "FIXTURE-000") == {
        "licence": "CC BY-NC-SA 4.0 (PMC-Patients V2)",
        "consent": "active (SIMULATED)",
    }
    assert registry.record_status(con, "MMFIX-000")["licence"] == "MultiCaRe v3.0.1, per-item licence"
    con.execute("INSERT INTO exclusions VALUES (?, ?, ?)", ("FIXTURE-000", "FC-001", "now"))
    assert registry.record_status(con, "FIXTURE-000")["consent"] == "withdrawn"
