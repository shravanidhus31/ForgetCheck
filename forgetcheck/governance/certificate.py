"""Evidence report / certificate built only from stored rows. Owner: Niyati."""
from __future__ import annotations

from forgetcheck._todo import todo
from forgetcheck.contracts import Certificate


def certificate(con, request_id: str) -> Certificate:
    """sha256 over the certificate JSON (without sha256) chained to the previous certificate."""
    todo("Niyati", "certificate")


def render_markdown(cert: Certificate) -> str:
    todo("Niyati", "render_markdown")
