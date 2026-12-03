"""Turn checks into one verdict and a release decision, using only the rules file. Owner: Shravani."""
from __future__ import annotations

from forgetcheck.contracts import CheckResult, CheckStatus, ReleaseDecision, VerdictName

SUCCESS = {"REMOVE": VerdictName.FORGOTTEN, "CORRECT": VerdictName.CORRECTED, "UPDATE": VerdictName.CORRECTED}


def combine(request_type: str, checks: list[tuple[CheckResult, VerdictName | None]], rules):
    """Verdict = the highest-precedence verdict implied by a failing or inconclusive check;
    the success verdict only if nothing failed. Release follows rules['release']."""
    order = [VerdictName(v) for v in rules["verdict_precedence"]]
    implied: list[VerdictName] = []
    reasons: list[str] = []
    per_layer: dict[str, CheckStatus] = {}
    rank = {CheckStatus.FAIL: 3, CheckStatus.INCONCLUSIVE: 2, CheckStatus.PASS: 1, CheckStatus.NOT_APPLICABLE: 0}
    for c, implies in checks:
        prev = per_layer.get(c.layer.value)
        if prev is None or rank[c.status] > rank[prev]:
            per_layer[c.layer.value] = c.status
        if c.status == CheckStatus.FAIL:
            implied.append(implies or VerdictName.INCONCLUSIVE)
            reasons.append(f"[{c.layer.value}] {c.name}: {c.reason}")
        elif c.status == CheckStatus.INCONCLUSIVE:
            implied.append(VerdictName.INCONCLUSIVE)
            reasons.append(f"[{c.layer.value}] {c.name}: {c.reason}")
    if implied:
        verdict = min(implied, key=order.index)
    else:
        verdict = SUCCESS[request_type]
        reasons.append("every applicable check passed under the tested conditions")
    rel = rules["release"]
    if verdict.value in rel["approve"]:
        release = ReleaseDecision.approve
    elif verdict.value in rel["hold"]:
        release = ReleaseDecision.hold
    else:
        release = ReleaseDecision.block
    return verdict, per_layer, release, reasons
