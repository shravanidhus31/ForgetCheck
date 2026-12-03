"""Response cache over the `cache` table. Owner: Anuj.

MVP design choice (deliberate, it is what makes the stale-cache failure real): the key is the
normalised question only, NOT the RAG snapshot. So a version switch without invalidation keeps
serving the old answer until invalidate_by_doc() runs.
"""
from __future__ import annotations

from typing import Callable

from forgetcheck._todo import todo
from forgetcheck.contracts import CacheEntry


class ResponseCache:
    def __init__(self, con):
        self.con = con

    def key_for(self, question: str) -> str:
        todo("Anuj", "key_for")

    def get(self, question: str) -> CacheEntry | None:
        todo("Anuj", "get")

    def put(self, entry: CacheEntry) -> None:
        todo("Anuj", "put")

    def invalidate_by_doc(self, doc_id: str) -> int:
        """Delete every entry whose source_docs include any version of doc_id. Returns the count."""
        todo("Anuj", "invalidate_by_doc")

    def scan(self, predicate: Callable[[CacheEntry], bool] | None = None) -> list[CacheEntry]:
        todo("Anuj", "scan")
