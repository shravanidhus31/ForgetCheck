"""Response cache over the `cache` table. (Anuj's module, built by Shravani + Claude on 4 Dec.)

Paper backing: Porter et al. 2026 p.3 ("Prompt histories, retrieval logs ... may still remain in scope"), p.4
("If any node is missed, a residual signal persists").

MVP design choice (deliberate): the key is the normalised question only, NOT the RAG snapshot. A version switch
without invalidation therefore keeps serving the old answer until invalidate_by_doc() runs. That is the real
failure the UPDATE scenario plants and ForgetCheck must catch.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Callable

from forgetcheck.contracts import CacheEntry
from forgetcheck.db.repo import kv_get, kv_set, tx


def normalise(question: str) -> str:
    return re.sub(r"[?.!]+$", "", re.sub(r"\s+", " ", question.strip().lower()))


class ResponseCache:
    def __init__(self, con):
        self.con = con

    def key_for(self, question: str) -> str:
        return hashlib.sha256(normalise(question).encode()).hexdigest()[:24]

    def get(self, question: str) -> CacheEntry | None:
        r = self.con.execute("SELECT * FROM cache WHERE key = ?", (self.key_for(question),)).fetchone()
        if r is None:
            return None
        return CacheEntry(key=r["key"], question=r["question"], answer=r["answer"],
                          source_docs=json.loads(r["source_docs"]), model_version=r["model_version"],
                          created_at=r["created_at"])

    def put(self, entry: CacheEntry) -> None:
        with tx(self.con):
            self.con.execute("INSERT INTO cache (key, question, answer, source_docs, model_version, created_at) "
                             "VALUES (?,?,?,?,?,?) ON CONFLICT(key) DO UPDATE SET answer = excluded.answer, "
                             "source_docs = excluded.source_docs, model_version = excluded.model_version, "
                             "created_at = excluded.created_at",
                             (entry.key or self.key_for(entry.question), entry.question, entry.answer,
                              json.dumps(entry.source_docs), entry.model_version, entry.created_at))

    def invalidate_by_doc(self, doc_id: str) -> int:
        """Delete every entry whose source_docs cite any version of doc_id. Returns the count."""
        keys = [e.key for e in self.scan(lambda e: any(s.split("@")[0] == doc_id for s in e.source_docs))]
        with tx(self.con):
            for k in keys:
                self.con.execute("DELETE FROM cache WHERE key = ?", (k,))
            kv_set(self.con, "cache_epoch", str(int(kv_get(self.con, "cache_epoch", "0")) + 1))
        return len(keys)

    def scan(self, predicate: Callable[[CacheEntry], bool] | None = None) -> list[CacheEntry]:
        out = []
        for r in self.con.execute("SELECT * FROM cache ORDER BY created_at"):
            e = CacheEntry(key=r["key"], question=r["question"], answer=r["answer"],
                           source_docs=json.loads(r["source_docs"]), model_version=r["model_version"],
                           created_at=r["created_at"])
            if predicate is None or predicate(e):
                out.append(e)
        return out
