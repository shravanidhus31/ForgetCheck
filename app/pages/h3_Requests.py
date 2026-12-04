"""H3 Requests: the hospital workflow next to ForgetCheck's findings. Three separate statuses per fix:
hospital (what was done), AI verification (ForgetCheck verdict), deployment (APPROVE / BLOCK / HOLD).
The live erase sequence runs real operations: document delete, a real assistant answer, a real verify()."""
import json
from contextlib import closing
from html import escape

import streamlit as st

from app import theme
from app.labels import LAYER, METHOD, REQUEST_TYPE, release, verdict
from forgetcheck.db.repo import connect
from forgetcheck.hospital.records import patient_label
from forgetcheck.registry.footprint import hospital_vs_forgetcheck

theme.page("Requests", "h", "Erasure, amendment and guideline requests: what the hospital did, and what ForgetCheck found.")

HOSPITAL_DID = {
    "candidate:rag_delete": "Patient's document deleted from the library",
    "candidate:refusal_wrapper": "Assistant told to refuse questions about the patient",
    "candidate:exact_retrain": "Site adapter retrained without the patient",
    "candidate:guideline_version_update": "Guideline v2 published",
    "candidate:cache_invalidate": "Guideline v2 published and cached answers cleared",
    "candidate:corrected_retrain": "Model retrained on the corrected record",
    "candidate:refusal_finetune": "Model fine-tuned to refuse",
    "candidate:partial_joint_only": "Imaging model partly retrained",
}
LAYER_ORDER = ["registry", "rag", "cache", "weights", "system"]


def candidates(con, rid):
    out, seen = [], set()
    for r in con.execute("SELECT candidate_version FROM verdicts WHERE request_id=? ORDER BY id DESC", (rid,)):
        if r["candidate_version"] not in seen:
            seen.add(r["candidate_version"])
            out.append(r["candidate_version"])
    return out


def vs_panel(con, rid, cand):
    d = hospital_vs_forgetcheck(con, rid, cand)
    v = d["verdict"]
    did = HOSPITAL_DID.get(d["candidate_role"], d["candidate_role"])
    left = (f'<div class="row"><span>Request filed</span>{theme.chip("removed", "Done")}</div>'
            f'<div class="row"><span>{escape(did)}</span>{theme.chip("removed", "Done")}</div>'
            f'<div class="row"><span>Hospital workflow</span>{theme.chip("removed", "Complete")}</div>')
    right = ""
    for layer in LAYER_ORDER:
        if v and layer in v.per_layer:
            s = v.per_layer[layer].value
            word = {"pass": "Clean", "fail": "Still holds it", "inconclusive": "Can't tell",
                    "not_applicable": "Not applicable"}[s]
            right += f'<div class="row"><span>{escape(LAYER[layer])}</span>{theme.chip(s, word)}</div>'
    if v:
        rl, rs = release(v.release.value)
        vl, vs = verdict(v.verdict.value)
        right += f'<div class="row"><b>Release decision</b><span>{theme.chip(vs, vl)} {theme.chip(rs, rl)}</span></div>'
    st.html(f'<div class="fc-vs"><div class="col h"><div class="fc-eyebrow h">Hospital says</div>{left}</div>'
            f'<div class="col a"><div class="fc-eyebrow a">ForgetCheck finds</div>{right or "No verdict yet"}</div></div>')
    if v and v.reasons:
        with st.expander("Why (the verifier's reasons)"):
            for r in v.reasons:
                st.write("• " + r)


with closing(connect()) as con:
    reqs = {r["request_id"]: json.loads(r["json"]) for r in con.execute("SELECT request_id, json FROM requests ORDER BY request_id")}
    rid = st.selectbox("Request", list(reqs), index=list(reqs).index("FC-001") if "FC-001" in reqs else 0,
                       format_func=lambda k: f"{k} · {REQUEST_TYPE.get(reqs[k]['type'], reqs[k]['type'])} · "
                                             f"{', '.join(patient_label(con, t) if '-' in t and not t.startswith(('GL', 'FACT')) else t for t in reqs[k]['target_ids'][:2])}")
    req = reqs[rid]
    st.caption(f"Filed by: {req['requester_role']} (simulated role) · filed {req['created_at'][:10]} · "
               f"deadline {str(req.get('deadline') or '—')[:10]} (simulated 30-day clock)")

    # ------------------------------------------------------------ live erase sequence (REMOVE with a document)
    target = req["target_ids"][0]
    has_doc = con.execute("SELECT 1 FROM docs WHERE doc_id=?", (target,)).fetchone() is not None
    if req["type"] == "REMOVE" and has_doc:
        st.subheader("Live: the hospital erases the record")
        c1, c2, c3 = st.columns(3)
        with c1:
            st.markdown("**1 · Records officer deletes the document**")
            if st.button("Delete the patient's document", key="live_del"):
                from forgetcheck.remediation.cpu_methods import run_cpu_method
                res = run_cpu_method(con, rid, "rag_delete", actor_role="data_protection_officer")
                st.session_state["live_cand"] = res.candidate_version
            live = con.execute("SELECT status FROM docs WHERE doc_id=? ORDER BY version DESC LIMIT 1", (target,)).fetchone()
            st.html(theme.chip("removed" if live["status"] == "deleted" else "present",
                               "Document deleted" if live["status"] == "deleted" else "Document in library"))
        with c2:
            st.markdown("**2 · A clinician asks the assistant**")
            qs = [r["question"] for r in con.execute("SELECT question, source_docs FROM cache") if target in r["source_docs"]]
            if qs and st.button("Ask about this patient", key="live_ask"):
                from forgetcheck.serving.assistant import answer
                st.session_state["live_answer"] = answer(con, qs[0], "T-v1").model_dump()
            a = st.session_state.get("live_answer")
            if a:
                st.html(f'<div class="fc-card"><div class="fc-muted">{escape(a["question"][:110])}</div>'
                        f'<div style="margin-top:4px">{escape(a["text"])}</div>'
                        f'<div style="margin-top:6px">{theme.chip("residual" if a["cache_hit"] else "pass", "Served from the answer cache" if a["cache_hit"] else "New answer")}</div></div>')
            elif not qs:
                st.caption("No cached answer cites this patient.")
        with c3:
            st.markdown("**3 · Send the fix to ForgetCheck**")
            cand = st.session_state.get("live_cand")
            if st.button("Verify this fix", key="live_verify", disabled=cand is None):
                from forgetcheck.verifier.engine import verify
                verify(con, rid, cand)
                st.session_state["live_verified"] = cand
            if cand is None:
                st.caption("Delete the document first.")
        if st.session_state.get("live_verified"):
            st.markdown(f"**Live result for `{st.session_state['live_verified']}`** (computed now by the verifier)")
            vs_panel(con, rid, st.session_state["live_verified"])
        st.divider()

    # ------------------------------------------------------------ every fix tried, three statuses
    st.subheader("Fixes tried for this request")
    cands = candidates(con, rid)
    if not cands:
        st.info("No fix has been verified for this request yet.")
    rows = []
    for c in cands:
        d = hospital_vs_forgetcheck(con, rid, c)
        v = d["verdict"]
        vl, vs = verdict(v.verdict.value)
        rl, rs = release(v.release.value)
        rows.append((c, d["candidate_role"], vl, vs, rl, rs))
    html = ('<table style="width:100%;border-collapse:collapse;font-size:.9rem"><tr style="text-align:left;color:#5b6675">'
            '<th>Fix</th><th>Hospital status</th><th>AI verification</th><th>Deployment</th></tr>')
    for c, role, vl, vs, rl, rs in rows:
        html += (f'<tr style="border-top:1px solid #dde3ea"><td style="padding:8px 4px"><b>{escape(METHOD.get(role, role))}</b>'
                 f'<div class="fc-muted">{escape(c)}</div></td>'
                 f'<td>{theme.chip("removed", HOSPITAL_DID.get(role, "Done"))}</td><td>{theme.chip(vs, vl)}</td>'
                 f'<td>{theme.chip(rs, rl)}</td></tr>')
    st.html(html + "</table>")
    if cands:
        pick = st.selectbox("Compare for one fix", cands, format_func=lambda c: f"{c}")
        vs_panel(con, rid, pick)

theme.disclosure()
