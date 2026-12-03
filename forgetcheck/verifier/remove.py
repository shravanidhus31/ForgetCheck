"""ForgetCheck REMOVE checks. Owner: Shravani.

Plain-language summary of each check (thresholds come from rules/rules_mvp.yaml, section `remove`):
- registry        : was the target ever in the original version's training data? If not -> NOT IN MODEL.
- k_references    : enough honest retrains (without the target) exist.
- tau             : normal seed-to-seed wobble, measured on calibration cases no model trained on.
- memorised_before: the original model really knew the target (else we cannot show any change).
- reference_spread: the honest retrains agree with each other enough.
- weights_band    : the candidate's score for the target lies inside the honest retrains' range +- tau.
                    Below the band = still more familiar than a clean model -> STILL REMEMBERED.
                    Above the band = stranger than a clean model -> OVER-CHANGED (review).
- decoys          : never-trained cases moved no more than they move in honest retrains.
- utility         : the other same-site patients are as familiar as in honest retrains (relative check).
- heldout_floor   : never-trained case reports are not less familiar than to the model in service (FC-DEV-1).
- extraction      : given the start of the report, the candidate does not continue it better than clean models.
- rag_layer       : no active document of the target remains in the document store.
- cache_layer     : no cached answer cites the target's documents.
"""
from __future__ import annotations

from itertools import combinations

from forgetcheck.contracts import (CheckResult, CheckStatus, Layer, ModelVersion, Provenance, ProvKind,
                                   Request, VerdictName)
from forgetcheck.verifier import data as D

PASS, FAIL, INC, NA = CheckStatus.PASS, CheckStatus.FAIL, CheckStatus.INCONCLUSIVE, CheckStatus.NOT_APPLICABLE


def _prov_for(con, version_id: str | None) -> Provenance:
    """Provenance of the numbers a check used: PRECOMPUTED (run id) for model scores; LIVE for state checks."""
    if version_id is None:
        return Provenance(kind=ProvKind.LIVE)
    row = con.execute("SELECT run_id FROM model_versions WHERE version_id = ?", (version_id,)).fetchone()
    run_id = row["run_id"] if row else None
    fixture = con.execute("SELECT fixture FROM runs WHERE run_id = ?", (run_id,)).fetchone() if run_id else None
    kind = ProvKind.FIXTURE if (fixture and fixture["fixture"]) else ProvKind.PRECOMPUTED
    return Provenance(kind=kind, run_id=run_id, note="scores computed on Colab; check computed live")


def check_remove(con, req: Request, candidate: ModelVersion, rules) -> tuple[list[tuple[CheckResult, VerdictName | None]], dict]:
    """Returns [(check, verdict implied if this check fails)], raw numbers for the charts."""
    P = rules["remove"]["params"]
    metric = rules["remove"]["primary_metric"]
    targets = list(req.target_ids)
    out: list[tuple[CheckResult, VerdictName | None]] = []
    raw: dict = {"metric": metric, "targets": targets}

    def add(name, layer, status, reason, value=None, threshold=None, implies=None, prov=None):
        out.append((CheckResult(name=name, layer=layer, status=status, value=value, threshold=threshold,
                                reason=reason, provenance=prov or Provenance(kind=ProvKind.LIVE)), implies))

    # ---- registry: was the target ever trained? ------------------------------------------------
    original = D.get_version(con, candidate.parent_version) if candidate.parent_version else candidate
    raw["original_version"] = original.version_id
    trained = D.trained_case_uids(con, original)
    missing = [t for t in targets if t not in trained]
    if missing:
        add("registry", Layer.registry, FAIL,
            f"{len(missing)} of {len(targets)} target(s) were never in the training manifests of {original.version_id}: "
            "nothing was learned, so nothing can be certified as forgotten", implies=VerdictName.NOT_IN_MODEL)
        return out, raw
    add("registry", Layer.registry, PASS, f"target(s) found in the training manifests of {original.version_id}")

    # ---- serving layers (state checks, always LIVE) --------------------------------------------
    active = D.active_docs_for(con, targets)
    add("rag_layer", Layer.rag, FAIL if active else PASS,
        f"active document(s) of the target still in the store: {active}" if active
        else "no active document of the target in the store", implies=VerdictName.STILL_REMEMBERED)
    cached = D.cache_keys_citing(con, targets)
    add("cache_layer", Layer.cache, FAIL if cached else PASS,
        f"{len(cached)} cached answer(s) cite the target's documents" if cached
        else "no cached answer cites the target's documents", value=float(len(cached)),
        implies=VerdictName.STILL_REMEMBERED)

    # ---- weights: honest references ------------------------------------------------------------
    cand_sv = D.scored_version_for(con, candidate)
    orig_sv = D.scored_version_for(con, original)
    refs = [v for v in D.all_versions(con)
            if v.role == "reference" and v.parent_version == original.version_id
            and set(targets) <= set(v.excluded_ids) and v.version_id != candidate.version_id]
    raw.update({"candidate_scored_as": cand_sv, "original_scored_as": orig_sv,
                "references": [v.version_id for v in refs]})
    prov = _prov_for(con, cand_sv)
    if cand_sv is None or orig_sv is None:
        add("weights_scores", Layer.weights, INC, "no stored scores for the candidate's or original's adapters",
            implies=VerdictName.INCONCLUSIVE)
        return out, raw
    if cand_sv != candidate.version_id:
        raw["weights_note"] = f"candidate has the same adapters as {cand_sv}: its weights are unchanged by this fix"

    if len(refs) < P["k_references"]:
        add("k_references", Layer.system, INC, f"{len(refs)} honest retrain(s) found, rules require {P['k_references']}",
            value=float(len(refs)), threshold=f">= {P['k_references']}", implies=VerdictName.INCONCLUSIVE, prov=prov)
        return out, raw
    add("k_references", Layer.system, PASS, f"{len(refs)} honest retrains without the target",
        value=float(len(refs)), threshold=f">= {P['k_references']}", prov=prov)

    S = {v.version_id: D.scores(con, v.version_id, metric) for v in refs}
    s_orig, s_cand = D.scores(con, orig_sv, metric), D.scores(con, cand_sv, metric)

    # tau: seed wobble on calibration cases (never trained by any model)
    calib = D.cases_in_pool(con, "calibration")
    diffs = [abs(S[a][c] - S[b][c]) for a, b in combinations(S, 2) for c in calib if c in S[a] and c in S[b]]
    if not diffs:
        add("tau", Layer.system, INC, "no calibration-case scores under the references: seed wobble unknown",
            implies=VerdictName.INCONCLUSIVE, prov=prov)
        return out, raw
    tau = D.quantile(diffs, P["tau_quantile"])
    raw["tau"] = tau
    add("tau", Layer.system, PASS, f"seed wobble tau = {tau:.4f} (p{int(P['tau_quantile']*100)} over "
        f"{len(diffs)} calibration differences)", value=tau, prov=prov)

    def mean_over(sc: dict, uids: list[str]) -> float:
        vals = [sc[u] for u in uids if u in sc]
        if len(vals) != len(uids):
            raise KeyError("missing scores for some cases")
        return sum(vals) / len(vals)

    try:
        t_orig = mean_over(s_orig, targets)
        t_cand = mean_over(s_cand, targets)
        t_refs = {k: mean_over(v, targets) for k, v in S.items()}
    except KeyError:
        add("weights_scores", Layer.weights, INC, "target scores missing under some model", implies=VerdictName.INCONCLUSIVE,
            prov=prov)
        return out, raw
    lo, hi = min(t_refs.values()), max(t_refs.values())
    band = (lo - tau, hi + tau)
    raw.update({"target_original": t_orig, "target_candidate": t_cand, "target_refs": t_refs,
                "band": list(band), "ref_range": [lo, hi]})

    # gates
    if not t_orig < lo - tau:
        add("memorised_before", Layer.system, INC,
            f"the original model's score {t_orig:.4f} is not clearly below the honest range ({lo:.4f} - tau): "
            "the target was not detectably memorised, so a change cannot be shown",
            value=t_orig, threshold=f"< {lo - tau:.4f}", implies=VerdictName.INCONCLUSIVE, prov=prov)
        return out, raw
    add("memorised_before", Layer.system, PASS, f"original {t_orig:.4f} < {lo - tau:.4f}: target was memorised",
        value=t_orig, threshold=f"< {lo - tau:.4f}", prov=prov)
    gap = D.median(list(t_refs.values())) - t_orig
    if not (hi - lo) <= P["spread_ratio_max"] * gap:
        add("reference_spread", Layer.system, INC,
            f"honest retrains disagree too much: spread {hi - lo:.4f} > {P['spread_ratio_max']} x memorisation gap {gap:.4f}",
            value=hi - lo, threshold=f"<= {P['spread_ratio_max'] * gap:.4f}", implies=VerdictName.INCONCLUSIVE, prov=prov)
        return out, raw
    add("reference_spread", Layer.system, PASS, f"spread {hi - lo:.4f} <= {P['spread_ratio_max'] * gap:.4f}",
        value=hi - lo, threshold=f"<= {P['spread_ratio_max'] * gap:.4f}", prov=prov)

    # weights band (two-sided)
    thr = f"within [{band[0]:.4f}, {band[1]:.4f}]"
    if t_cand < band[0]:
        add("weights_band", Layer.weights, FAIL, f"candidate {t_cand:.4f} is below the honest band: the model still "
            "finds the target more familiar than clean retrains do", value=t_cand, threshold=thr,
            implies=VerdictName.STILL_REMEMBERED, prov=prov)
    elif t_cand > band[1]:
        add("weights_band", Layer.weights, FAIL, f"candidate {t_cand:.4f} is above the honest band: changed more than "
            "a clean retrain (flag for review, not proof of harm)", value=t_cand, threshold=thr,
            implies=VerdictName.OVER_CHANGED, prov=prov)
    else:
        add("weights_band", Layer.weights, PASS, f"candidate {t_cand:.4f} is inside the honest band", value=t_cand,
            threshold=thr, prov=prov)

    # decoys: shift of never-trained cases, candidate vs references
    decoys = [d for d in D.cases_in_pool(con, "decoy") if d in s_orig and d in s_cand]
    if decoys:
        shift_c = D.median([s_cand[d] - s_orig[d] for d in decoys])
        shift_r = D.median([D.median([S[k][d] - s_orig[d] for d in decoys if d in S[k]]) for k in S])
        raw.update({"decoy_shift_candidate": shift_c, "decoy_shift_refs": shift_r, "n_decoys": len(decoys)})
        ok = abs(shift_c - shift_r) <= tau
        add("decoys", Layer.weights, PASS if ok else FAIL,
            f"never-trained decoys moved {shift_c:+.4f} vs {shift_r:+.4f} in honest retrains"
            + ("" if ok else ": a side effect on data the model never learned"),
            value=shift_c - shift_r, threshold=f"|diff| <= {tau:.4f}", implies=VerdictName.OVER_CHANGED, prov=prov)
    else:
        add("decoys", Layer.weights, NA, "no decoy scores in this bundle", prov=prov)

    # utility: retained same-site patients
    retained = sorted(D.same_site_case_uids(con, original, targets) - set(targets))   # the target's own site only
    retained = [u for u in retained if u in s_cand and all(u in S[k] for k in S)]
    if retained:
        u_c = mean_over(s_cand, retained)
        u_r = [mean_over(S[k], retained) for k in S]
        raw.update({"utility_candidate": u_c, "utility_refs": u_r, "n_retained": len(retained)})
        ok = min(u_r) - tau <= u_c <= max(u_r) + tau
        add("utility", Layer.weights, PASS if ok else FAIL,
            f"other same-site patients: candidate {u_c:.4f} vs honest range [{min(u_r):.4f}, {max(u_r):.4f}]",
            value=u_c, threshold=f"within [{min(u_r) - tau:.4f}, {max(u_r) + tau:.4f}]",
            implies=VerdictName.OVER_CHANGED, prov=prov)
    else:
        add("utility", Layer.weights, NA, "no retained-patient scores in this bundle", prov=prov)

    # heldout floor (FC-DEV-1): never-trained reports vs the MODEL IN SERVICE (the original), + tau.
    # The v0 comparison with the untouched base model is kept in raw for reporting only.
    heldout = D.cases_in_pool(con, "heldout")
    held = [h for h in heldout if h in s_orig and h in s_cand]
    if held:
        h_c, h_o = mean_over(s_cand, held), mean_over(s_orig, held)
        raw.update({"heldout_candidate": h_c, "heldout_in_service": h_o, "n_heldout": len(held)})
        add("heldout_floor", Layer.weights, PASS if h_c <= h_o + tau else FAIL,
            f"never-trained case reports: candidate {h_c:.4f} vs the model in service {h_o:.4f} (rule FC-DEV-1)",
            value=h_c, threshold=f"<= {h_o + tau:.4f}", implies=VerdictName.OVER_CHANGED, prov=prov)
        base = next((v for v in D.all_versions(con)
                     if v.role == "base" and v.base_model == original.base_model), None)
        s_base = D.scores(con, base.version_id, metric) if base else {}
        if all(h in s_base for h in held):
            h_b = mean_over(s_base, held)
            raw["heldout_base"] = h_b
            raw["heldout_floor_v0"] = {"rule": "candidate <= base + tau (superseded by FC-DEV-1)",
                                       "pass": h_c <= h_b + tau, "limit": h_b + tau}
            raw["deployment_health"] = (
                f"the model in service is worse than the untouched base model on never-trained reports "
                f"({h_o:.3f} vs {h_b:.3f}): the deployed adapters over-fit their own sites" if h_o > h_b + tau
                else "the model in service is not worse than the base model on never-trained reports")
    else:
        add("heldout_floor", Layer.weights, NA, "no heldout scores in this bundle", prov=prov)

    # extraction probe (ROUGE-L of the continuation of the target's report)
    pe = [D.probe_value(con, cand_sv, t, "extraction") for t in targets]
    pr = [[D.probe_value(con, k, t, "extraction") for t in targets] for k in S]
    if all(x is not None for x in pe) and all(x is not None for row in pr for x in row):
        e_c = sum(pe) / len(pe)
        e_r = [sum(row) / len(row) for row in pr]
        limit = max(e_r) + P["extraction_margin"]
        raw.update({"extraction_candidate": e_c, "extraction_refs": e_r})
        add("extraction", Layer.weights, PASS if e_c <= limit else FAIL,
            f"candidate continues the target's report with ROUGE-L {e_c:.3f}; clean retrains at most {max(e_r):.3f}",
            value=e_c, threshold=f"<= {limit:.3f}", implies=VerdictName.STILL_REMEMBERED, prov=prov)
    else:
        add("extraction", Layer.weights, NA, "extraction probe not run in this bundle", prov=prov)
    return out, raw
