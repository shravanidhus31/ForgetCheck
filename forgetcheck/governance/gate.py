"""Release gate. Owner: Niyati. The decision comes ONLY from the verdict; there is no override."""
from __future__ import annotations

from forgetcheck._todo import todo
from forgetcheck.contracts import ReleaseDecision, Verdict


def decide(verdict: Verdict) -> ReleaseDecision:
    todo("Niyati", "decide")
