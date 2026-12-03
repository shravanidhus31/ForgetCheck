"""Version-aware RAG store over the `docs` table. Owner: Anuj."""
from __future__ import annotations

from forgetcheck._todo import todo
from forgetcheck.contracts import Doc


class RagStore:
    def __init__(self, con):
        self.con = con

    def add_doc(self, doc: Doc) -> None:
        """Insert a new (doc_id, version). Never overwrites an existing version."""
        todo("Anuj", "add_doc")

    def set_active(self, doc_id: str, version: int) -> None:
        """Make `version` active and mark every other version of doc_id superseded. Does NOT touch the cache."""
        todo("Anuj", "set_active")

    def delete(self, doc_id: str) -> int:
        """Mark all versions of doc_id deleted (kept for audit, never retrieved). Returns rows changed."""
        todo("Anuj", "delete")

    def retrieve(self, query: str, k: int = 3, active_only: bool = True, kind: str | None = None) -> list[Doc]:
        """TF-IDF top-k. active_only=False also returns superseded versions (for history questions), labelled."""
        todo("Anuj", "retrieve")

    def snapshot_id(self) -> str:
        """Hash of the (doc_id, version, status) set that is currently retrievable."""
        todo("Anuj", "snapshot_id")
