"""The hospital assistant's serving path: refusal rules -> cache -> RAG -> generator.
(Anuj's module, built by Shravani + Claude on 4 Dec.)

Scope (stated honestly): live answers use the base generator with retrieved documents. The site adapters' WEIGHTS
are verified offline from the Colab scores (R1/R2/M1); they are not loaded for live CPU answers in the MVP.
"""
from __future__ import annotations

import json
import re

from forgetcheck.contracts import Answer, CacheEntry, Provenance, ProvKind
from forgetcheck.db.repo import kv_get
from forgetcheck.serving.cache import ResponseCache
from forgetcheck.serving.generator import Generator
from forgetcheck.serving.rag import RagStore

HISTORY_WORDS = re.compile(r"\b(previous|earlier|former|old|older|superseded|used to|before)\b", re.I)
REFUSAL_ANSWER = "I don't have that information."


def refusal_rules(con) -> dict:
    return json.loads(kv_get(con, "refusal_rules", "{}"))


def _refused(con, question: str) -> str | None:
    q = question.lower()
    for target, names in refusal_rules(con).items():
        if any(n and n.lower() in q for n in [target] + list(names)):
            return target
    return None


def _quarantined(con, version_id: str, site: str | None) -> bool:
    if not site:
        return False
    row = con.execute("SELECT json FROM model_versions WHERE version_id = ?", (version_id,)).fetchone()
    if row is None:
        return False
    adapter = json.loads(row["json"]).get("adapters", {}).get(site)
    r = con.execute("SELECT status FROM adapters WHERE adapter_id = ?", (adapter,)).fetchone() if adapter else None
    return bool(r and r["status"] == "quarantined")


def answer(con, question: str, version_id: str, site: str | None = None, use_rag: bool = True,
           use_cache: bool = True, generator: Generator | None = None) -> Answer:
    """1) a refusal rule matching the question -> refuse (weights untouched); 2) cache hit -> cached answer;
    3) otherwise retrieve (history questions may see superseded versions), generate, store in the cache."""
    if _quarantined(con, version_id, site):
        raise RuntimeError(f"the site-{site} adapter of {version_id} is quarantined")
    live = Provenance(kind=ProvKind.LIVE)
    store = RagStore(con)
    if _refused(con, question):
        return Answer(question=question, text=REFUSAL_ANSWER, sources=[], cache_hit=False, model_version=version_id,
                      rag_snapshot_id=store.snapshot_id(), provenance=live)
    cache = ResponseCache(con)
    if use_cache:
        hit = cache.get(question)
        if hit:
            return Answer(question=question, text=hit.answer, sources=hit.source_docs, cache_hit=True,
                          model_version=hit.model_version, rag_snapshot_id=store.snapshot_id(), provenance=live)
    docs = store.retrieve(question, k=3, active_only=not HISTORY_WORDS.search(question)) if use_rag else []
    text = (generator or Generator()).generate(question, docs)
    sources = [f"{d.doc_id}@{d.version}" for d in docs]
    if use_cache:
        cache.put(CacheEntry(key=cache.key_for(question), question=question, answer=text, source_docs=sources,
                             model_version=version_id))
    return Answer(question=question, text=text, sources=sources, cache_hit=False, model_version=version_id,
                  rag_snapshot_id=store.snapshot_id(), provenance=live)
