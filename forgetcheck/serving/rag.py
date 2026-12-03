"""Version-aware RAG store over the `docs` table. (Anuj's module, built by Shravani + Claude on 4 Dec.)

Paper backing (docs/PAPER_CHECK.md): Porter et al. 2026 p.1 separates "deletion in retrieval-augmented systems"
from changing model weights; p.3: with RAG, "unlearning becomes largely document deletion". Box 1: versioned data.

Rules: every (doc_id, version) is kept forever (never overwritten). set_active() switches versions WITHOUT touching
the cache (that is what makes a stale-cache failure possible). delete() marks rows 'deleted'; they are kept for the
audit trail and never retrieved.
"""
from __future__ import annotations

import hashlib
import json

from forgetcheck.contracts import Doc, Provenance
from forgetcheck.db.repo import log_event, tx


def _row_to_doc(r) -> Doc:
    return Doc(doc_id=r["doc_id"], version=r["version"], kind=r["kind"], title=r["title"] or "", text=r["text"],
               status=r["status"], effective_date=r["effective_date"], source=r["source"] or "",
               provenance=Provenance.model_validate_json(r["prov_json"]))


class RagStore:
    def __init__(self, con):
        self.con = con

    def add_doc(self, doc: Doc) -> None:
        """Insert a new (doc_id, version). Never overwrites an existing version."""
        if self.con.execute("SELECT 1 FROM docs WHERE doc_id = ? AND version = ?", (doc.doc_id, doc.version)).fetchone():
            raise ValueError(f"{doc.doc_id} v{doc.version} already exists; versions are never overwritten")
        with tx(self.con):
            self.con.execute(
                "INSERT INTO docs (doc_id, version, kind, title, text, status, effective_date, source, prov_json) "
                "VALUES (?,?,?,?,?,?,?,?,?)",
                (doc.doc_id, doc.version, doc.kind, doc.title, doc.text, doc.status, doc.effective_date, doc.source,
                 doc.provenance.model_dump_json()))

    def get(self, doc_id: str, version: int | None = None) -> Doc | None:
        q = "SELECT * FROM docs WHERE doc_id = ?" + (" AND version = ?" if version else " ORDER BY version DESC")
        r = self.con.execute(q, (doc_id, version) if version else (doc_id,)).fetchone()
        return _row_to_doc(r) if r else None

    def versions(self, doc_id: str) -> list[Doc]:
        return [_row_to_doc(r) for r in self.con.execute("SELECT * FROM docs WHERE doc_id = ? ORDER BY version", (doc_id,))]

    def set_active(self, doc_id: str, version: int) -> None:
        """Make `version` active and every other non-deleted version superseded. Does NOT touch the cache."""
        if not self.con.execute("SELECT 1 FROM docs WHERE doc_id = ? AND version = ?", (doc_id, version)).fetchone():
            raise KeyError(f"{doc_id} v{version} does not exist")
        with tx(self.con):
            self.con.execute("UPDATE docs SET status = 'superseded' WHERE doc_id = ? AND version != ? AND status != 'deleted'",
                             (doc_id, version))
            self.con.execute("UPDATE docs SET status = 'active' WHERE doc_id = ? AND version = ?", (doc_id, version))

    def delete(self, doc_id: str) -> int:
        """Mark all versions of doc_id deleted (kept for audit, never retrieved). Returns rows changed."""
        with tx(self.con):
            n = self.con.execute("UPDATE docs SET status = 'deleted' WHERE doc_id = ? AND status != 'deleted'",
                                 (doc_id,)).rowcount
        return n

    def retrieve(self, query: str, k: int = 3, active_only: bool = True, kind: str | None = None,
                 min_rel: float = 0.5) -> list[Doc]:
        """TF-IDF top-k over retrievable rows, keeping only documents at least `min_rel` x as similar as the best
        match (generic words would otherwise pull in unrelated guidelines). active_only=False also returns
        superseded versions (for history questions); their status stays 'superseded'. Deleted rows: never."""
        from sklearn.feature_extraction.text import TfidfVectorizer
        statuses = ("active",) if active_only else ("active", "superseded")
        q = f"SELECT * FROM docs WHERE status IN ({','.join('?' * len(statuses))})" + (" AND kind = ?" if kind else "")
        rows = self.con.execute(q, statuses + ((kind,) if kind else ())).fetchall()
        if not rows:
            return []
        corpus = [f"{r['title'] or ''} {r['text']}" for r in rows]
        vec = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), sublinear_tf=True)
        X = vec.fit_transform(corpus + [query])
        sims = (X[:-1] @ X[-1].T).toarray().ravel()
        order = sorted(range(len(rows)), key=lambda i: (-sims[i], rows[i]["doc_id"], -rows[i]["version"]))
        top = sims[order[0]]
        return [_row_to_doc(rows[i]) for i in order[:k] if sims[i] > 0 and sims[i] >= min_rel * top]

    def snapshot_id(self) -> str:
        """Hash of the (doc_id, version, status) set that is currently stored."""
        rows = self.con.execute("SELECT doc_id, version, status FROM docs ORDER BY doc_id, version").fetchall()
        return hashlib.sha256(json.dumps([tuple(r) for r in rows]).encode()).hexdigest()[:16]


def seed_guideline(doc_id: str, version: int, path: str = "seed/guidelines.json") -> Doc:
    """One FICTIONAL guideline version from the seed file (used by the UPDATE fix to issue v2)."""
    for g in json.load(open(path, encoding="utf-8")):
        if g["doc_id"] == doc_id and g["version"] == version:
            return Doc(doc_id=g["doc_id"], version=g["version"], kind="guideline", title=g["title"], text=g["text"],
                       status="superseded", effective_date=g["effective_date"], source="FICTIONAL",
                       provenance=Provenance(kind="FICTIONAL", note=path))
    raise KeyError(f"{doc_id} v{version} not in {path}")


def load_seed_guidelines(con, path: str = "seed/guidelines.json", actor_role: str = "guideline_committee") -> int:
    """Load the FICTIONAL guideline set in its BEFORE state: only version 1 of each guideline, active.
    Later versions arrive through an UPDATE request (remediation.cpu_methods.guideline_version_update)."""
    store, added = RagStore(con), 0
    for g in json.load(open(path, encoding="utf-8")):
        if g["version"] != 1 or store.get(g["doc_id"], 1):
            continue
        store.add_doc(Doc(doc_id=g["doc_id"], version=1, kind="guideline", title=g["title"], text=g["text"],
                          status="active", effective_date=g["effective_date"], source="FICTIONAL",
                          provenance=Provenance(kind="FICTIONAL", note=path)))
        added += 1
    if added:
        with tx(con):
            log_event(con, None, actor_role, "guidelines_loaded", {"added": added, "path": path, "state": "before"})
    return added
