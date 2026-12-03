"""ForgetCheck REMOVE checks for Track M-Lite (multimodal). Owner: Shravani.

In plain words: the M-Lite model has three small trainable heads on top of frozen encoders:
  img   : looks only at the image features
  txt   : looks only at the case-narrative features
  joint : looks at both
A patient is forgotten only if EVERY head has forgotten them. Each head is checked with exactly the
same REMOVE checks as the text track (registry, honest band from K clean head retrains, decoys,
same-site utility), so a fix that retrains only the joint head is caught on the img and txt heads.

Paper backing (docs/PAPER_CHECK.md section 6): Porter et al. 2026 p.2 ("the affected unit is ... a
modality"), p.4 ("If any node is missed, a residual signal persists"); Zhou et al. 2023 (AFS) per-sample
correctness / confidence / entropy as classifier membership metrics.

Bundle convention: a request-level version "M-v2-exact" has one version per head, "M-v2-exact@img" etc.
A head that was not retrained keeps the original head's adapter id, so its weights are scored by the
original head's stored scores (and labelled "weights unchanged").
"""
from __future__ import annotations

import json

from forgetcheck.contracts import (CheckResult, CheckStatus, Layer, ModelVersion, Provenance, ProvKind,
                                   Request, VerdictName)
from forgetcheck.verifier import data as D
from forgetcheck.verifier.remove import check_remove
from forgetcheck.verifier.verdicts import combine

HEADS = ("img", "txt", "joint")


def head_versions(con, version_id: str, heads=HEADS) -> dict[str, ModelVersion]:
    out = {}
    for h in heads:
        row = con.execute("SELECT json FROM model_versions WHERE version_id = ?", (f"{version_id}@{h}",)).fetchone()
        if row:
            out[h] = ModelVersion.model_validate_json(row["json"])
    return out


def is_multimodal(con, version_id: str) -> bool:
    return bool(head_versions(con, version_id))


def _f1m_status(con, head_version: ModelVersion) -> tuple[bool | None, str]:
    """F1-M result for this head, read from the run that produced the ORIGINAL head (pre-registered rule)."""
    orig_id = head_version.parent_version or head_version.version_id
    row = con.execute("SELECT r.json FROM runs r JOIN model_versions v ON v.run_id = r.run_id WHERE v.version_id = ?",
                      (orig_id,)).fetchone()
    if row is None:
        return None, "no run record for the original head"
    head = orig_id.split("@")[-1]
    f1m = (json.loads(row["json"]).get("settings") or {}).get("f1m", {})
    if head not in f1m:
        return None, f"F1-M was not run for the {head} head"
    return bool(f1m[head].get("PASS")), f"F1-M {'passed' if f1m[head].get('PASS') else 'failed'} for the {head} head"


def check_remove_multimodal(con, req: Request, cand: ModelVersion, rules):
    # the heads are those of the candidate's design (design A: img, txt, joint; design B: img, txt)
    wanted = [h for h in HEADS if h in cand.adapters] or list(HEADS)
    heads = head_versions(con, cand.version_id, wanted)
    missing = [h for h in wanted if h not in heads]
    checks: list[tuple[CheckResult, VerdictName | None]] = []
    raw: dict = {"track": "M-Lite", "per_head": {}}
    if missing:
        checks.append((CheckResult(name="heads_present", layer=Layer.system, status=CheckStatus.INCONCLUSIVE,
                                   reason=f"candidate has no version for head(s) {missing}",
                                   provenance=Provenance(kind=ProvKind.LIVE)), VerdictName.INCONCLUSIVE))
        return checks, raw
    for i, h in enumerate(wanted):
        hv = heads[h]
        hchecks, hraw = check_remove(con, req, hv, rules)
        ok, why = _f1m_status(con, hv)
        gate = CheckResult(name=f"f1m_gate[{h}]", layer=Layer.system,
                           status=CheckStatus.PASS if ok else CheckStatus.INCONCLUSIVE,
                           reason=why + ("" if ok else ": this head cannot be judged on single cases"),
                           provenance=Provenance(kind=ProvKind.LIVE))
        # NOT IN MODEL short-circuits: the gate does not matter for a never-trained target
        not_in_model = any(c.name == "registry" and c.status == CheckStatus.FAIL for c, _ in hchecks)
        if not not_in_model:
            hchecks = [(gate, VerdictName.INCONCLUSIVE)] + hchecks
        head_verdict, _, _, head_reasons = combine("REMOVE", hchecks, rules)
        raw["per_head"][h] = {"verdict": head_verdict.value, "reasons": head_reasons, **hraw}
        for c, implied in hchecks:
            if c.layer in (Layer.rag, Layer.cache):
                if i == 0:                       # serving layers are shared: report them once
                    checks.append((c, implied))
                continue
            if c.name == "registry":
                if i == 0:                       # one registry answer for the whole request
                    checks.append((c, implied))
                continue
            checks.append((c.model_copy(update={"name": c.name if c.name.endswith(f"[{h}]") else f"{c.name}[{h}]"}),
                           implied))
    return checks, raw
