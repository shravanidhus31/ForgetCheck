"""Historical regression: re-run stored checks of earlier requests on a new version. Owner: Niyati."""
from __future__ import annotations

from forgetcheck._todo import todo
from forgetcheck.contracts import Verdict


def rerun_history(con, version_id: str) -> list[Verdict]:
    todo("Niyati", "rerun_history")
