"""The hospital assistant's serving path: cache -> RAG -> generator. Owner: Anuj."""
from __future__ import annotations

from forgetcheck._todo import todo
from forgetcheck.contracts import Answer


def answer(con, question: str, version_id: str, site: str | None = None,
           use_rag: bool = True, use_cache: bool = True) -> Answer:
    """1) if use_cache and a cached entry exists -> return it (cache_hit=True);
    2) else retrieve active docs, generate, store in cache, return with sources "doc_id@version".
    Provenance is LIVE. Refuses (raises) if the routed adapter is quarantined (Niyati's flag)."""
    todo("Anuj", "answer")
