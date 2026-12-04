"""Shared demo pieces: what the hospital did for each fix, the 'hospital says vs ForgetCheck finds' panel,
and a plain-language request tracker. Display only: verdicts come from the verifier, never from here."""
from __future__ import annotations

import json
from html import escape

import streamlit as st

from app import theme
from app.labels import LAYER, release, verdict
from forgetcheck.hospital.records import patient_label
from forgetcheck.registry.footprint import hospital_vs_forgetcheck

HOSPITAL_DID = {
    "candidate:rag_delete": "Patient's document deleted from the library",
    "candidate:refusal_wrapper": "Assistant told to refuse questions about the patient",
    "candidate:exact_retrain": "Model retrained without the record",
    "candidate:guideline_version_update": "New guideline published",
    "candidate:cache_invalidate": "New guideline published and saved answers cleared",
    "candidate:corrected_retrain": "Model retrained on the corrected record",
    "candidate:refusal_finetune": "Model fine-tuned to refuse",
    "candidate:partial_joint_only": "Imaging model partly retrained (one head of three)",
}
LAYER_ORDER = ["registry", "rag", "cache", "weights", "system"]
LAYER_WORD = {"pass": "Clean", "fail": "Still holds it", "inconclusive": "Can't tell", "not_applicable": "Not applicable"}

# Plain questions per layer: (question, answer if pass, answer if fail, answer if can't tell). Display only.
QUESTIONS = {
    "REMOVE": {
        "registry": ("Was this patient used to train the AI?", "Yes: in the training log", "No: never trained on it", "Can't tell"),
        "rag": ("Is the patient's document gone from the library?", "Yes, gone", "No, still there", "Can't tell"),
        "cache": ("Are saved answers about the patient gone?", "Yes, none left", "No, still served", "Can't tell"),
        "weights": ("Has the AI model itself forgotten?", "Yes, like a retrain without them", "No, it still remembers", "Can't tell"),
        "system": ("Can the test be trusted?", "Yes", "Side effects found", "No, so ForgetCheck holds"),
    },
    "UPDATE": {
        "rag": ("Is the new guideline in the library?", "Yes", "No", "Can't tell"),
        "cache": ("Does the assistant give the new advice?", "Yes", "No, old saved answers", "Can't tell"),
        "weights": ("Does the AI model give the new advice?", "Yes", "No", "Can't tell"),
        "system": ("Do the test questions get the new advice?", "Yes", "No", "Can't tell"),
    },
    "CORRECT": {
        "weights": ("Does the AI give the corrected drug?", "Yes", "No", "Can't tell"),
        "system": ("Can the test be trusted?", "Yes", "Side effects found", "No, so ForgetCheck holds"),
    },
}


# Guideline updates: one plain question per check (the layer groups several checks). Display only.
UPDATE_CHECKS = [
    ("retrieval", "Does the library return only the new guideline?", "Yes", "No, the old one too"),
    ("cache_layer", "Are saved answers from the old guideline gone?", "Yes, none left", "No, still served"),
    ("current_answers", "Do ForgetCheck's test questions get the new advice?", "Yes, every one", "No, some get the old advice"),
    ("history", "Asked about the past, does it still name the old advice?", "Yes, history kept", "No, history lost"),
    ("unrelated", "Are answers on other topics unchanged?", "Yes", "No, side effects"),
    ("questions", "Is there a fixed set of test questions?", "Yes", "No"),
]


def plain_reason(reason: str) -> str:
    """Display-only rewording of a stored verifier reason: drop the '[layer] check:' prefix, capitalise."""
    import ast
    import re
    r = re.sub(r"^\[\w+\]\s*\w+:\s*", "", reason).strip()
    m = re.match(r"answers to current questions: (\[.*?\])(.*)", r)
    if m:
        try:
            kinds = ast.literal_eval(m.group(1))
            r = f"{kinds.count('old')} of {len(kinds)} current questions still get the old answer{m.group(2)}"
        except (ValueError, SyntaxError):
            pass
    return r[:1].upper() + r[1:]


def fix_package(con, rid: str, cand: str, did: str) -> str:
    """What the hospital is sending: the fix, and the state of each copy right now (live reads)."""
    from forgetcheck.verifier import data as D
    from forgetcheck.verifier.engine import get_request
    req = get_request(con, rid)
    rows = [f'<div class="row"><span>{escape(did)}</span>{theme.chip("removed", "Done")}</div>']
    try:
        c = D.get_version(con, cand)
        parent = D.get_version(con, c.parent_version) if c.parent_version else None
        same = parent is not None and c.adapters == parent.adapters
        rows.append(f'<div class="row"><span>AI model file</span><span class="fc-tag{"" if same else " indigo"}">'
                    f'{"unchanged (same file as in service)" if same else "new file (retrained)"}</span></div>')
    except KeyError:
        pass
    if req.type.value == "REMOVE" and not req.target_ids[0].startswith("PMC"):
        docs = D.active_docs_for(con, list(req.target_ids))
        saved = D.cache_keys_citing(con, list(req.target_ids))
        rows.append(f'<div class="row"><span>Patient&rsquo;s document in the library</span>'
                    f'<span class="fc-tag">{"still there" if docs else "removed"}</span></div>')
        rows.append(f'<div class="row"><span>Saved answers about the patient</span>'
                    f'<span class="fc-tag">{len(saved)}</span></div>')
    rows.append(f'<div class="row"><span>Hospital workflow</span>{theme.chip("removed", "Marked complete")}</div>')
    return "".join(rows)


def vs_panel(con, rid: str, cand: str, live: bool = False) -> None:
    d = hospital_vs_forgetcheck(con, rid, cand)
    v = d["verdict"]
    kind = d["request"].get("type", "REMOVE")
    did = HOSPITAL_DID.get(d["candidate_role"], d["candidate_role"])
    left = fix_package(con, rid, cand, did)
    right = ""
    qs = QUESTIONS.get(kind, {})
    ev = None
    if kind == "UPDATE" and v:
        from forgetcheck.verifier.engine import latest_evidence
        ev = latest_evidence(con, rid, cand)
    if ev:
        got = {c.name: c.status.value for c in ev.checks}
        for name, q, yes, no in UPDATE_CHECKS:
            s = got.get(name)
            if s is None or s == "not_applicable":
                continue
            word = {"pass": yes, "fail": no}.get(s, "Can't tell")
            right += f'<div class="row"><span>{escape(q)}</span>{theme.chip(s, word)}</div>'
    for layer in ([] if ev else LAYER_ORDER):
        if v and layer in v.per_layer:
            s = v.per_layer[layer].value
            if s == "not_applicable":
                continue
            q, yes, no, unsure = qs.get(layer, (LAYER[layer], "Clean", "Still holds it", "Can't tell"))
            word = {"pass": yes, "fail": no, "inconclusive": unsure}.get(s, LAYER_WORD.get(s, s))
            st_ = "present" if layer == "registry" and s == "pass" else s
            right += f'<div class="row"><span>{escape(q)}</span>{theme.chip(st_, word)}</div>'
    if v:
        rl, rs = release(v.release.value)
        vl, vs = verdict(v.verdict.value)
        right += f'<div class="row"><b>Decision</b><span>{theme.chip(vs, vl)} {theme.chip(rs, rl)}</span></div>'
    st.html(f'<div class="fc-vs"><div class="col h"><div class="fc-eyebrow h">The hospital sends this fix</div>{left}</div>'
            f'<div class="col a"><div class="fc-eyebrow a">ForgetCheck checks it '
            f'{theme.badge("live" if live else "stored")}</div>{right or "No verdict yet"}</div></div>')
    if v and v.reasons:
        with st.expander("Why, in ForgetCheck's words"):
            for r in v.reasons:
                st.write("• " + plain_reason(r))


EARLY_NOTE = ("Checked before the document library and saved answers were connected. Re-checked with them "
              "(Challenge lab), the retrain alone is blocked: the document and saved answers must go too.")


def checked_before_serving(con, v: dict) -> bool:
    """True for a stored FORGOTTEN verdict computed before the first saved patient answer existed (FC-DEV-3 records
    that the FC-001 verdicts predate the document library and saved answers). Read from timestamps, never assumed."""
    first = con.execute("SELECT MIN(created_at) t FROM cache WHERE source_docs NOT LIKE '%GL-%'").fetchone()["t"]
    when = str(v.get("computed_at", ""))
    return bool(v.get("verdict") == "FORGOTTEN" and first and when and when < first)


def request_name(con, rid: str, req: dict) -> str:
    t = req.get("target_ids", [])
    kind = req.get("type")
    if kind == "UPDATE":
        return f"Guideline {', '.join(t)} changed (v1 → v2)"
    if kind == "CORRECT":
        return f"Correct {len(t)} wrong drug entries (Site C records)"
    first = t[0] if t else ""
    pt = patient_label(con, first)
    if first.startswith("PMC"):
        return f"Erase {pt}'s MRI figure (imaging model)"
    trained = con.execute("SELECT 1 FROM cases WHERE case_uid=? AND pool LIKE 'site_%'", (first,)).fetchone()
    return f"Erase {pt}" + ("" if trained else " (never used for AI training)")


def latest_by_candidate(con, rid: str) -> list[dict]:
    out, seen = [], set()
    for r in con.execute("SELECT candidate_version, json FROM verdicts WHERE request_id=? ORDER BY id DESC", (rid,)):
        if r["candidate_version"] not in seen:
            seen.add(r["candidate_version"])
            out.append(json.loads(r["json"]))
    return out[::-1]


def tracker(con) -> None:
    """One card per request: what it asks, each fix tried, ForgetCheck's verdict and the release decision."""
    roles = {r["version_id"]: r["role"] for r in con.execute("SELECT version_id, role FROM model_versions")}
    for r in con.execute("SELECT request_id, json FROM requests ORDER BY request_id"):
        req = json.loads(r["json"])
        rid = r["request_id"]
        rows = ""
        for v in latest_by_candidate(con, rid):
            vl, vs = verdict(v["verdict"])
            rl, rs = release(v["release"])
            did = HOSPITAL_DID.get(roles.get(v["candidate_version"], ""), v["candidate_version"])
            rows += (f'<div class="row"><span>{escape(did)}</span>'
                     f'<span>{theme.chip(vs, vl)} {theme.chip(rs, rl)}</span></div>')
        st.html(f'<div class="fc-vs" style="grid-template-columns:1fr;margin-bottom:8px"><div class="col a">'
                f'<div><b>{escape(request_name(con, rid, req))}</b> <span class="fc-muted">· {rid}</span></div>'
                f'{rows or "<div class=fc-muted>No fix verified yet</div>"}</div></div>')
