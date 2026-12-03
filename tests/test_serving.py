"""Known-answer tests for the document library (RagStore) and the cache (A1, A3, A4). FICTIONAL guidelines."""
import json

import pytest

from forgetcheck.contracts import CacheEntry, Doc, Provenance, ProvKind
from forgetcheck.db.repo import connect, init_db
from forgetcheck.serving.cache import ResponseCache
from forgetcheck.serving.rag import RagStore, load_seed_guidelines, seed_guideline


@pytest.fixture
def con(tmp_path):
    c = connect(tmp_path / "s.db")
    init_db(c)
    load_seed_guidelines(c)
    return c


def test_seed_files_are_valid_and_fictional():
    docs = json.load(open("seed/guidelines.json", encoding="utf-8"))
    for d in docs:
        Doc(**{k: d[k] for k in ("doc_id", "version", "kind", "title", "text", "status")},
            provenance=Provenance(kind=ProvKind.FICTIONAL))
        assert d["text"].startswith("FICTIONAL GUIDELINE - NOT MEDICAL ADVICE")
    names = [d["protocol_name"] for d in docs]
    assert len(names) == len(set(names)), "protocol names must be unique"
    qs = json.load(open("seed/guideline_questions.json", encoding="utf-8"))
    assert {q["guideline_id"] for q in qs["versioned"]} == {"GL-012", "GL-015"}


def issue_v2(con):
    store = RagStore(con)
    store.add_doc(seed_guideline("GL-012", 2))
    store.set_active("GL-012", 2)


def test_library_starts_in_the_before_state(con):
    hits = RagStore(con).retrieve("Which protocol is recommended for Tessel syndrome?")
    assert hits[0].doc_id == "GL-012" and hits[0].version == 1 and RagStore(con).get("GL-012", 2) is None


def test_current_question_gets_the_active_version_only(con):
    issue_v2(con)
    hits = RagStore(con).retrieve("Which protocol is recommended for Tessel syndrome?")
    assert hits[0].doc_id == "GL-012" and hits[0].version == 2 and hits[0].status == "active"
    assert all(not (h.doc_id == "GL-012" and h.version == 1) for h in hits)


def test_history_question_can_see_the_superseded_version(con):
    issue_v2(con)
    hits = RagStore(con).retrieve("previous guideline Tessel syndrome", k=5, active_only=False)
    v1 = [h for h in hits if h.doc_id == "GL-012" and h.version == 1]
    assert v1 and v1[0].status == "superseded"


def test_versions_are_never_overwritten_and_deleted_docs_never_retrieved(con):
    store = RagStore(con)
    with pytest.raises(ValueError):
        store.add_doc(store.get("GL-010", 1))
    store.delete("GL-013")
    assert all(h.doc_id != "GL-013" for h in store.retrieve("Quill rash protocol", k=10, active_only=False))
    assert store.get("GL-013", 1).status == "deleted"            # kept for the audit trail


def test_snapshot_changes_when_versions_change(con):
    store = RagStore(con)
    before = store.snapshot_id()
    issue_v2(con)
    assert store.snapshot_id() != before


def test_stale_cache_survives_a_version_switch_until_invalidated(con):
    store, cache = RagStore(con), ResponseCache(con)
    q = "Which protocol is recommended for Tessel syndrome?"
    cache.put(CacheEntry(key=cache.key_for(q), question=q, answer="Protocol KESTREL", source_docs=["GL-012@1"],
                         model_version="T-v1"))
    issue_v2(con)                                                  # the update, WITHOUT invalidation
    assert cache.get("which protocol is recommended for tessel syndrome").answer == "Protocol KESTREL"
    assert cache.invalidate_by_doc("GL-012") == 1
    assert cache.get(q) is None
