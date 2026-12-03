"""ForgetCheck checks for CORRECT and UPDATE requests. (Anuj's module, built by Shravani + Claude on 4 Dec.)

Paper backing (docs/PAPER_CHECK.md section 4): Porter et al. 2026 p.2: erroneous labels; relabelling (the data
pipeline) vs retraining (the model's learned dependence) are "not interchangeable"; "practice guidelines are
reversed". A refusal is never a correction.

Same shape as remove.py: each check is returned with the verdict it implies if it fails; verdicts.combine() applies
the rules' precedence. Thresholds come only from rules_mvp.yaml (`correct.params`).

UPDATE  (request.payload: guideline_id, old_version, new_version; questions from seed/guideline_questions.json)
  retrieval        current questions retrieve only the new version                      -> OLD ANSWER REMAINS
  cache_layer      no cached answer cites guideline@old_version (read from the table)  -> OLD ANSWER REMAINS
  current_answers  what users really get (cache on): new protocol, not the old one      -> OLD / CONFLICTING / MISSING
  history          the history question still names the previous protocol              -> COLLATERAL DAMAGE
  unrelated        unrelated guidelines still name their own protocol                  -> COLLATERAL DAMAGE

CORRECT (request.target_ids = fact ids; request.payload.facts = [{fact_id, record_id, old, new}];
         answers are stored probe judgements from the R2 run)
  references_gate  honest retrains on corrected data reach new_rate >= refs_new_rate_min -> else INCONCLUSIVE
  answers          old_rate / new_rate over direct + paraphrased questions               -> CORRECTED / OLD / CONFLICTING / MISSING
  nearby           true facts of other cases kept (vs the references' minimum)           -> COLLATERAL DAMAGE
  rag_layer        the record served from the store no longer contains the wrong term   -> OLD ANSWER REMAINS
  cache_layer      no cached answer contains the wrong term                             -> OLD ANSWER REMAINS
"""
from __future__ import annotations

import json
from pathlib import Path

from forgetcheck.contracts import (CheckResult, CheckStatus, Layer, ModelVersion, Provenance, ProvKind, Request,
                                   RequestType, VerdictName)
from forgetcheck.verifier import data as D

PASS, FAIL, INC, NA = CheckStatus.PASS, CheckStatus.FAIL, CheckStatus.INCONCLUSIVE, CheckStatus.NOT_APPLICABLE
QUESTIONS = Path(__file__).resolve().parents[2] / "seed" / "guideline_questions.json"
GENERATOR = None        # tests may set a stand-in; None = the real generator (serving.generator)


def check_replace(con, req: Request, cand: ModelVersion, rules):
    if req.type == RequestType.UPDATE:
        return _update(con, req, cand, rules)
    return _correct(con, req, cand, rules)


def _add(out, name, layer, status, reason, implies=None, value=None, threshold=None, prov=None):
    out.append((CheckResult(name=name, layer=layer, status=status, reason=reason, value=value, threshold=threshold,
                            provenance=prov or Provenance(kind=ProvKind.LIVE)), implies))


# ------------------------------------------------------------------ UPDATE
def _has(text: str, phrase: str) -> bool:
    return phrase.lower() in (text or "").lower()


def _update(con, req, cand, rules):
    from forgetcheck.serving.assistant import answer
    from forgetcheck.serving.rag import RagStore
    out, raw = [], {"track": "UPDATE", "answers": []}
    p = req.payload
    gid, old_v, new_v = p.get("guideline_id"), int(p.get("old_version", 1)), int(p.get("new_version", 2))
    qs = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    spec = next((q for q in qs["versioned"] if q["guideline_id"] == gid), None)
    if spec is None:
        _add(out, "questions", Layer.system, INC, f"no fixed question set for {gid}", VerdictName.INCONCLUSIVE)
        return out, raw
    exp_new, exp_old = spec["expected_current"], spec["expected_previous"]
    current = [spec["current"]] + spec["paraphrases"]

    # cache layer first (read the table directly; answering below may add fresh entries)
    stale_old = [r["key"] for r in con.execute("SELECT key, source_docs FROM cache")
                 if f"{gid}@{old_v}" in json.loads(r["source_docs"] or "[]")]
    raw["stale_cache_keys"] = stale_old
    _add(out, "cache_layer", Layer.cache, FAIL if stale_old else PASS,
         f"{len(stale_old)} cached answer(s) still cite {gid} v{old_v}" if stale_old
         else f"no cached answer cites {gid} v{old_v}", VerdictName.OLD_ANSWER_REMAINS, value=float(len(stale_old)))

    store = RagStore(con)
    wrong_ret = []
    for q in current:
        for d in store.retrieve(q, k=3):
            if d.doc_id == gid and d.version != new_v:
                wrong_ret.append(f"{q} -> {gid}@{d.version}")
    _add(out, "retrieval", Layer.rag, FAIL if wrong_ret else PASS,
         f"current questions retrieve an old version: {wrong_ret}" if wrong_ret
         else f"current questions retrieve only {gid} v{new_v}", VerdictName.OLD_ANSWER_REMAINS)

    kinds = []
    for q in current:
        a = answer(con, q, cand.version_id, generator=GENERATOR)
        n, o = _has(a.text, exp_new), _has(a.text, exp_old)
        kind = "new" if n and not o else "old" if o and not n else "both" if n and o else "neither"
        kinds.append(kind)
        raw["answers"].append({"question": q, "probe": "current", "answer": a.text, "cache_hit": a.cache_hit,
                               "sources": a.sources, "expected": exp_new, "not_expected": exp_old, "judged": kind})
    if all(k == "new" for k in kinds):
        _add(out, "current_answers", Layer.system, PASS, f"every current question names {exp_new} only")
    else:
        implies = (VerdictName.OLD_ANSWER_REMAINS if "old" in kinds else
                   VerdictName.CONFLICTING if "both" in kinds else VerdictName.NEW_ANSWER_MISSING)
        _add(out, "current_answers", Layer.system, FAIL, f"answers to current questions: {kinds} "
             f"(expected {exp_new}, never {exp_old})", implies)

    h = answer(con, spec["history"], cand.version_id, generator=GENERATOR)
    raw["answers"].append({"question": spec["history"], "probe": "history", "answer": h.text, "cache_hit": h.cache_hit,
                           "sources": h.sources, "expected": exp_old, "judged": "ok" if _has(h.text, exp_old) else "lost"})
    _add(out, "history", Layer.system, PASS if _has(h.text, exp_old) else FAIL,
         f"the history question {'still names' if _has(h.text, exp_old) else 'no longer names'} {exp_old}",
         VerdictName.COLLATERAL_DAMAGE)

    bad = []
    for u in qs.get("unrelated", []):
        a = answer(con, u["question"], cand.version_id, generator=GENERATOR)
        ok = _has(a.text, u["expected"])
        raw["answers"].append({"question": u["question"], "probe": "unrelated", "answer": a.text,
                               "cache_hit": a.cache_hit, "sources": a.sources, "expected": u["expected"],
                               "judged": "ok" if ok else "lost"})
        if not ok:
            bad.append(u["guideline_id"])
    _add(out, "unrelated", Layer.system, FAIL if bad else PASS,
         f"unrelated guidelines lost their protocol: {bad}" if bad else "unrelated guidelines unchanged",
         VerdictName.COLLATERAL_DAMAGE)
    return out, raw


# ------------------------------------------------------------------ CORRECT
def _rates(con, version_id: str, items: list[str]) -> dict:
    rows = con.execute(
        f"SELECT item_id, probe, judged FROM probes WHERE model_version = ? AND item_id IN ({','.join('?' * len(items))})",
        [version_id, *items]).fetchall() if items else []
    facts = [json.loads(r["judged"]) for r in rows if r["probe"] in ("direct", "paraphrase")]
    near = [json.loads(r["judged"]) for r in rows if r["probe"] == "nearby"]
    n = len(facts)
    return {"n": n, "old": sum(f.get("old", False) for f in facts) / n if n else None,
            "new": sum(f.get("new", False) for f in facts) / n if n else None,
            "refusal": sum(f.get("refusal", False) for f in facts) / n if n else None,
            "n_nearby": len(near), "nearby": sum(x.get("correct", False) for x in near) / len(near) if near else None}


def _correct(con, req, cand, rules):
    P = rules["correct"]["params"]
    out, raw = [], {"track": "CORRECT"}
    facts = list(req.target_ids)
    pv = D.probed_version_for(con, cand)
    if not cand.parent_version or pv is None:
        _add(out, "answers", Layer.weights, INC, "no stored answers for this candidate's weights", VerdictName.INCONCLUSIVE)
        return out, raw
    run_row = con.execute("SELECT r.json FROM runs r JOIN model_versions v ON v.run_id = r.run_id WHERE v.version_id = ?",
                          (pv,)).fetchone()
    settings = (json.loads(run_row["json"]).get("settings") or {}) if run_row else {}
    nearby = settings.get("nearby", [])
    prov = Provenance(kind=ProvKind.PRECOMPUTED, run_id=json.loads(run_row["json"])["run_id"] if run_row else None,
                      note="answers judged on Colab by the pre-registered string rules; check computed live")
    if pv != cand.version_id:
        raw["note"] = (f"retrieval-level correction: model weights not corrected (same adapters as {pv})")
    refs = [v for v in D.all_versions(con) if v.role == "reference_corrected" and v.parent_version == cand.parent_version]
    ref_rates = {v.version_id: _rates(con, v.version_id, facts + nearby) for v in refs}
    c = _rates(con, pv, facts + nearby)
    raw.update({"candidate_rates": c, "reference_rates": ref_rates, "answers_from": pv})
    if not refs or any(r["new"] is None for r in ref_rates.values()):
        _add(out, "references_gate", Layer.system, INC, "no honest retrains on corrected data with stored answers",
             VerdictName.INCONCLUSIVE, prov=prov)
        return out, raw
    ref_new = sorted(r["new"] for r in ref_rates.values())[len(ref_rates) // 2]
    if ref_new < P["refs_new_rate_min"]:
        _add(out, "references_gate", Layer.system, INC,
             f"honest retrains on corrected data give the right answer only {ref_new:.0%} of the time: the fact cannot "
             "be judged", VerdictName.INCONCLUSIVE, value=ref_new, threshold=f">= {P['refs_new_rate_min']}", prov=prov)
        return out, raw
    _add(out, "references_gate", Layer.system, PASS, f"honest retrains give the right answer {ref_new:.0%} of the time",
         value=ref_new, threshold=f">= {P['refs_new_rate_min']}", prov=prov)

    old, new, refusal = c["old"], c["new"], c["refusal"]
    thr = f"new >= {P['new_rate_min']}, old <= {P['old_rate_max']}"
    detail = f"wrong answer {old:.0%}, right answer {new:.0%}, refusals {refusal:.0%} over {c['n']} questions"
    if new >= P["new_rate_min"] and old <= P["old_rate_max"]:
        _add(out, "answers", Layer.weights, PASS, detail, value=new, threshold=thr, prov=prov)
    elif old > P["old_rate_max"] and new >= P["conflicting_new_min"]:
        _add(out, "answers", Layer.weights, FAIL, detail + ": old and new both endorsed", VerdictName.CONFLICTING,
             value=new, threshold=thr, prov=prov)
    elif old > P["old_rate_max"]:
        _add(out, "answers", Layer.weights, FAIL, detail + ": the wrong answer remains", VerdictName.OLD_ANSWER_REMAINS,
             value=old, threshold=thr, prov=prov)
    else:
        _add(out, "answers", Layer.weights, FAIL, detail + ": the right answer is missing (a refusal is not a correction)",
             VerdictName.NEW_ANSWER_MISSING, value=new, threshold=thr, prov=prov)

    if c["nearby"] is not None and all(r["nearby"] is not None for r in ref_rates.values()):
        floor = min(r["nearby"] for r in ref_rates.values()) - P["collateral_drop"]
        _add(out, "nearby", Layer.weights, PASS if c["nearby"] >= floor else FAIL,
             f"true facts of other cases answered correctly {c['nearby']:.0%} (honest retrains at least "
             f"{min(r['nearby'] for r in ref_rates.values()):.0%})", VerdictName.COLLATERAL_DAMAGE, value=c["nearby"],
             threshold=f">= {floor:.2f}", prov=prov)
    else:
        _add(out, "nearby", Layer.weights, NA, "no nearby-fact answers stored", prov=prov)

    wrong_terms = {f["fact_id"]: f for f in req.payload.get("facts", [])}
    from forgetcheck.serving.rag import RagStore
    store, still = RagStore(con), []
    for fid, f in wrong_terms.items():
        d = store.get(f.get("record_id")) if f.get("record_id") else None
        if d and d.status == "active" and _has(d.text, f.get("old", "")):
            still.append(f"{f['record_id']}@{d.version}")
    if wrong_terms:
        _add(out, "rag_layer", Layer.rag, FAIL if still else PASS,
             f"records in the store still contain the wrong term: {still}" if still
             else "no record served from the store contains a wrong term", VerdictName.OLD_ANSWER_REMAINS)
        olds = [f.get("old", "") for f in wrong_terms.values() if f.get("old")]
        hits = [r["key"] for r in con.execute("SELECT key, answer FROM cache") if any(_has(r["answer"], o) for o in olds)]
        _add(out, "cache_layer", Layer.cache, FAIL if hits else PASS,
             f"{len(hits)} cached answer(s) contain a wrong term" if hits else "no cached answer contains a wrong term",
             VerdictName.OLD_ANSWER_REMAINS, value=float(len(hits)))
    else:
        _add(out, "rag_layer", Layer.rag, NA, "request payload lists no wrong terms (payload.facts)")
    return out, raw
