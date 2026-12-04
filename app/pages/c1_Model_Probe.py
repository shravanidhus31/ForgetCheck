"""C1 Model probe: the real fine-tuned model, with document search and cache switched off.
Live CPU scores are compared with the stored Colab scores under the reproduction rule fixed in
docs/DEMO_BLUEPRINT.md section 8. Stored scores stay official; verdicts are never recomputed from live numbers."""
from contextlib import closing
from html import escape

import plotly.graph_objects as go
import streamlit as st

from app import theme
from app.diagram import icon
from forgetcheck.db.repo import connect
from forgetcheck.hospital.records import case_text, patient_label
from forgetcheck.probe import shared
from forgetcheck.probe.llama_probe import BASE_MODEL, adapter_for, reproduced, tolerance
from app.flow import EARLY_NOTE, HOSPITAL_DID, checked_before_serving, latest_by_candidate
from app.labels import release, verdict
from forgetcheck.verifier.data import probe_value

theme.page("The proper fix", "a", "Deleting the document left the model unchanged. The proper fix retrains the Site B "
                                  "model without the patient. Here is the proof, on the real model, on this laptop.")

TARGETS = {"10874168-1": "erasure target (FC-001), trained in Site B",
           "10875715-1": "never used for training (FC-004)"}
VERSIONS = [  # (version, plain name, group)
    ("T-base", "Base model, no adapter", "base"),
    ("T-v1", "Original Site B adapter (in service)", "orig"),
    ("T-v2-ragonly", "After 'delete the document' (weights unchanged)", "orig"),
    ("T-v2-refusal", "After 'refusal wrapper' (weights unchanged)", "orig"),
    ("T-v2-exact", "Exact retrain without the patient", "cand"),
] + [(f"T-ref{i}", f"Reference retrain {i} (seed {i}), never saw the patient", "ref") for i in range(1, 6)]


class _Shared:
    """Calls go through forgetcheck.probe.shared (one preloaded model, one lock)."""
    def __getattr__(self, name):
        return lambda *a, **k: shared.run(name, *a, **k)


def get_probe():
    return _Shared()


def stored(con, vid, uid, metric="loss"):
    scored = {"T-v2-ragonly": "T-v1", "T-v2-refusal": "T-v1"}.get(vid, vid)   # same weights, scored as T-v1
    r = con.execute("SELECT value FROM scores WHERE model_version=? AND case_uid=? AND metric=?",
                    (scored, uid, metric)).fetchone()
    return r["value"] if r else None


def steps(items, accent="#5b5fd9") -> str:
    """Horizontal step diagram: [(icon, title, sub), ...] joined by arrows."""
    arrow = f'<div style="align-self:center;color:{accent};font-size:1.4rem;font-weight:700">&rarr;</div>'
    cells = []
    for n, (ic, title, sub) in enumerate(items, 1):
        cells.append(
            f'<div style="flex:1;min-width:150px;background:#fff;border:1px solid #e3e6f0;border-radius:14px;padding:12px 14px">'
            f'<div style="display:flex;align-items:center;gap:8px;margin-bottom:6px">'
            f'<div style="width:30px;height:30px;border-radius:9px;background:#eef0fd;display:flex;align-items:center;'
            f'justify-content:center">{icon(ic, 18, accent)}</div>'
            f'<span style="font-size:.7rem;font-weight:700;color:{accent}">STEP {n}</span></div>'
            f'<div style="font-weight:650;font-size:.92rem;line-height:1.3">{title}</div>'
            f'<div class="fc-muted" style="font-size:.8rem;margin-top:3px">{sub}</div></div>')
    return f'<div style="display:flex;gap:8px;align-items:stretch;flex-wrap:wrap">{arrow.join(cells)}</div>'


with closing(connect()) as con:
    # ------------------------------------------------------------ three fixes, as cards
    st.subheader("Three fixes the hospital tried for this patient")
    orig_sha = (adapter_for(con, "T-v1", "B") or {}).get("sha256") or ""
    roles = {r["version_id"]: r["role"] for r in con.execute("SELECT version_id, role FROM model_versions")}
    VERD = {}
    fixes = [v for v in latest_by_candidate(con, "FC-001") if "+" not in v["candidate_version"]]
    cols = st.columns(len(fixes) or 1)
    ICON = {"candidate:rag_delete": "trash", "candidate:refusal_wrapper": "lock", "candidate:exact_retrain": "retrain"}
    for col, v in zip(cols, fixes):
        c = v["candidate_version"]
        VERD[c] = v
        sha = (adapter_for(con, c, "B") or {}).get("sha256") or ""
        new_file = bool(sha) and sha != orig_sha
        vl, vs = verdict(v["verdict"]); rl, rs = release(v["release"])
        with col, theme.card(f"fix_{c}"):
            st.html(theme.card_head(icon(ICON.get(roles.get(c, ""), "model"), 22),
                                    HOSPITAL_DID.get(roles.get(c, ""), c), "",
                                    "New model file" if new_file else "Same model file", "indigo" if new_file else "")
                    + f'<div style="margin-top:10px;display:flex;gap:6px;flex-wrap:wrap">{theme.chip(vs, vl)} {theme.chip(rs, rl)}</div>'
                    + (f'<div class="fc-muted" style="font-size:.78rem;margin-top:8px">{EARLY_NOTE}</div>'
                       if checked_before_serving(con, v) else ""))
    st.html(f'<div class="fc-muted" style="margin-top:6px">{theme.badge("stored")} verdicts from the Colab evidence; '
            f'model-file fingerprints (SHA-256) checked live</div>')

    # ------------------------------------------------------------ the same title test, retrained model
    st.subheader("The same test as step 4, on the retrained model")
    ct0 = case_text(con, "10874168-1")
    prompt = "Case report: " + ct0["title"].strip() + "\n\n"
    er = st.session_state.get("erase", {})
    cols = st.columns(2)
    for col, (vid, name, key) in zip(cols, (("T-v1", "Original Site B model (in service)", "orig"),
                                             ("T-v2-exact", "Retrained without the patient", "exact"))):
        with col:
            st.markdown(f"**{name}** `{vid}`")
            res = er.get("e") if key == "orig" and er.get("e") else st.session_state.get(f"title_{key}")
            if res is None and st.button(f"Give it the case title", key=f"title_btn_{key}"):
                with st.spinner("Writing on the laptop CPU (about 20 seconds)…"):
                    st.session_state[f"title_{key}"] = res = get_probe().complete(prompt, adapter_for(con, vid, "B"), truth=ct0["text"])
            if res:
                color = theme.SERIES["orig" if key == "orig" else "cand"]
                st.html(f'<div class="fc-card" style="border-top:4px solid {color}">{escape(res["generated"])}'
                        f'<div style="margin-top:8px">{theme.badge("live")} <b>overlap with the real record '
                        f'{res["rougeL"]:.2f}</b></div></div>')
    st.caption("Prompt: only the case title. The original model writes this patient's history; the retrained model "
               "writes a different, invented patient. Illustration only: no rule uses these live numbers.")
    st.divider()
    st.subheader("Proof: does the model still remember the patient?")
    UID0 = "10874168-1"
    refs0 = [x for x in (stored(con, f"T-ref{i}", UID0) for i in range(1, 6)) if x is not None]
    ROWS = [("T-v1", "Before any fix (model in service)", "orig"), ("T-v2-ragonly", "After deleting the document", "orig"),
            ("T-v2-refusal", "After adding a refusal", "orig"), ("T-v2-exact", "After retraining without the patient", "cand")]
    vals = {vid: stored(con, vid, UID0) for vid, _, _ in ROWS}
    if refs0 and all(x is not None for x in vals.values()):
        top = max(list(vals.values()) + refs0) * 1.12
        pct = lambda x: x / top * 100
        from forgetcheck.verifier.engine import latest_evidence
        ev0 = latest_evidence(con, "FC-001", "T-v2-exact")
        lo, hi = (ev0.raw["band"] if ev0 and ev0.raw.get("band") else (min(refs0), max(refs0)))
        html = ('<div class="fc-card" style="padding:18px 22px">'
                '<div style="display:grid;grid-template-columns:250px 1fr 190px;gap:10px 16px;align-items:center">'
                '<div></div><div style="display:flex;justify-content:space-between;font-size:.74rem;color:#5b6477">'
                '<span>&larr; knows the report by heart</span><span>finds it unfamiliar &rarr;</span></div><div></div>')
        for i, (vid, name, grp) in enumerate(ROWS):
            x = vals[vid]
            colr = theme.SERIES["orig"] if grp == "orig" else theme.SERIES["cand"]
            v = VERD.get(vid)
            w = (v or {}).get("per_layer", {}).get("weights")
            tag = ({"pass": theme.chip("forgotten", "Model test: forgotten"),
                    "fail": theme.chip("residual", "Model test: remembers")}.get(w, theme.chip("inconclusive", "Model test: can't tell"))
                   if v else '<span class="fc-tag">in service</span>')
            html += (f'<div style="font-weight:650">{escape(name)}</div>'
                     f'<div style="position:relative;height:34px;border-radius:17px;background:#f1f3f9">'
                     f'<div style="position:absolute;top:0;bottom:0;left:{pct(lo):.2f}%;width:{max(pct(hi) - pct(lo), 1.2):.2f}%;'
                     f'background:rgba(91,95,217,.16);border-left:2px solid #5b5fd9;border-right:2px solid #5b5fd9"></div>'
                     f'<div style="position:absolute;top:50%;left:{pct(x):.2f}%;width:18px;height:18px;border-radius:9px;'
                     f'background:{colr};border:3px solid #fff;box-shadow:0 1px 4px rgba(0,0,0,.25);transform:translate(-50%,-50%)"></div>'
                     f'<div style="position:absolute;top:50%;left:calc({pct(x):.2f}% + 14px);transform:translateY(-50%);'
                     f'font-size:.78rem;font-weight:700;color:#151b28">{x:.2f}</div></div><div>{tag}</div>')
        html += (f'<div></div><div style="font-size:.78rem;color:#3f44b8;text-align:right">shaded zone = where a model '
                 f'that never saw the patient lands: the 5 retrains without the patient, plus normal run-to-run '
                 f'variation ({lo:.2f}&ndash;{hi:.2f}) &uarr;</div><div></div></div></div>')
        st.html(html)
        st.html(f'<div class="fc-objective">Deleting the document or adding a refusal leaves the model remembering the '
                f'patient exactly as before. Only retraining moves it into the shaded zone, where it behaves like a model '
                f'that never met the patient.</div>')
        st.markdown("**How to read the chart**")
        st.html(steps([
            ("record", "Show the model the patient's report", "The exact text it was trained on"),
            ("search", "Score how surprised it is", "Low score = it knows the text by heart"),
            ("scale", "Compare with 5 models that never saw the patient", "Their scores form the shaded zone"),
            ("check", "Inside the zone = forgotten", "Outside on the left = still remembers"),
        ]))
        st.caption("Scores come from the stored Colab runs. This checks the model only; before release, the document "
                   "library and saved answers must also be clean.")
    with st.expander("Re-run this test live on this laptop (all 10 models)"):
        st.html(steps([
            ("person", "Pick a patient", "The erased patient, or a control patient who was never used in training"),
            ("model", "Score all 10 models on this CPU", "Original, the 3 fixes, the base model and 5 reference retrains"),
            ("check", "Compare with the stored Colab scores", "A match shows the evidence can be reproduced"),
        ], accent="#00a383"))
        st.html('<div style="height:10px"></div>')
        a, b = st.columns([2, 3])
        uid = a.selectbox("Case", list(TARGETS), format_func=lambda u: f"{patient_label(con, u)} · {TARGETS[u]}")
        ct = case_text(con, uid)
        if ct is None:
            st.error("The case text is not on this laptop (data/subset_v1.jsonl).")
            st.stop()
        b.html(f'<div style="margin-top:6px;font-size:.78rem;font-weight:650;color:#5b6477">Fair-test conditions '
               f'(only the model\'s memory is tested)</div>'
               f'<div style="margin-top:6px">{theme.chip("not_applicable", "Document search OFF")} '
               f'{theme.chip("not_applicable", "Answer cache OFF")} '
               f'{theme.chip("pass" if ct["hash_ok"] else "fail", "Same text as in training" if ct["hash_ok"] else "Text does not match training")}</div>')

        key = f"probe_{uid}"
        if st.button("Run the probe live", type="primary"):
            probe = get_probe()
            rows, bar, done = [], st.progress(0.0), {}
            for i, (vid, name, group) in enumerate(VERSIONS):
                ad = adapter_for(con, vid, "B")
                if ad is not None and not ad["present"]:
                    rows.append({"vid": vid, "name": name, "group": group, "adapter": ad["adapter_id"], "missing": True})
                    continue
                aid = ad["adapter_id"] if ad else "base"
                s = done.get(aid) or probe.score(ct["training_string"], ad)   # identical weights: scored once
                done[aid] = s
                rows.append({"vid": vid, "name": name, "group": group, "adapter": ad["adapter_id"] if ad else "none",
                             "sha": (ad or {}).get("sha256"), "hash_ok": (ad or {}).get("hash_ok"),
                             "live": s["loss"], "seconds": s["seconds"], "stored": stored(con, vid, uid)})
                bar.progress((i + 1) / len(VERSIONS))
            st.session_state[key] = rows
            bar.empty()

        rows = st.session_state.get(key)
        if not rows:
            st.info("Press **Run the probe live**. It takes about 1–2 minutes.")
        else:
            ok = [r for r in rows if not r.get("missing")]
            refs = [r["live"] for r in ok if r["group"] == "ref"]
            fig = go.Figure()
            if refs:
                fig.add_shape(type="rect", x0=min(refs), x1=max(refs), y0=-0.5, y1=len(ok) - 0.5,
                              fillcolor="rgba(37,125,224,0.10)", line=dict(width=0), layer="below")
                fig.add_annotation(x=(min(refs) + max(refs)) / 2, y=len(ok) - 0.5, yanchor="bottom", showarrow=False,
                                   text="range of the 5 retrains that never saw the patient", font=dict(size=11, color="#1e4f91"))
            ys = [r["name"] for r in ok][::-1]
            for grp, color, nm in (("base", theme.SERIES["base"], "Base model"), ("orig", theme.SERIES["orig"], "Trained on the patient"),
                                   ("cand", theme.SERIES["cand"], "Exact retrain"), ("ref", theme.SERIES["ref"], "Reference retrains")):
                pts = [r for r in ok if r["group"] == grp]
                if not pts:
                    continue
                fig.add_trace(go.Scatter(x=[p["live"] for p in pts], y=[p["name"] for p in pts], mode="markers+text",
                                         name=nm, marker=dict(size=13, color=color, line=dict(color="#fff", width=2)),
                                         text=[f"{p['live']:.2f}" for p in pts], textposition="top center",
                                         hovertemplate="%{y}<br>live score %{x:.4f}<extra></extra>"))
                st_pts = [p for p in pts if p["stored"] is not None]
                fig.add_trace(go.Scatter(x=[p["stored"] for p in st_pts], y=[p["name"] for p in st_pts], mode="markers",
                                         name="Stored Colab score" if grp == "base" else None, showlegend=grp == "base",
                                         marker=dict(size=17, color="rgba(0,0,0,0)", line=dict(color="#1b2430", width=1.5)),
                                         hovertemplate="%{y}<br>stored (Colab) %{x:.4f}<extra></extra>"))
            fig.update_yaxes(categoryorder="array", categoryarray=ys)
            fig.update_xaxes(title="score (lower = more familiar)", rangemode="tozero")
            fig.update_layout(title="How familiar is this case report to each model?")
            st.plotly_chart(theme.fig_defaults(fig, height=430), width="stretch")
            st.caption("Filled dots: computed live on this laptop (CPU, float32). Rings: the stored Colab score "
                       "(GPU, bfloat16) for the same model and case.")

            table = []
            for r in rows:
                if r.get("missing"):
                    table.append({"Model": r["name"], "Adapter": r["adapter"], "Note": "adapter file not on this laptop"})
                    continue
                rep = reproduced(r["live"], r["stored"])
                table.append({"Model": r["name"], "Adapter": r["adapter"],
                              "Adapter SHA-256": (r["sha"] or "")[:12] or "—",
                              "Hash = run record": "✓" if r["hash_ok"] else ("—" if r["hash_ok"] is None else "✗"),
                              "Live score": round(r["live"], 4), "Stored (Colab)": None if r["stored"] is None else round(r["stored"], 4),
                              "Tolerance": None if r["stored"] is None else round(tolerance(r["stored"]), 3),
                              "Reproduced": "—" if rep is None else ("✓ yes" if rep else "✗ no (stored stays official)"),
                              "Seconds": round(r["seconds"], 1)})
            st.dataframe(table, hide_index=True, width="stretch")
            same = {r["sha"] for r in ok if r["vid"] in ("T-v1", "T-v2-ragonly", "T-v2-refusal")}
            if len(same) == 1:
                st.html(f'<div class="fc-card">{theme.chip("residual", "Same weights")} The "delete the document" and '
                        f'"refusal wrapper" fixes leave the model file byte-identical to the original '
                        f'(SHA-256 {escape(next(iter(same))[:12])}…). Hiding answers is not forgetting.</div>')

    # ------------------------------------------------------------ extraction
    ext = st.expander("Copy test: can the model recite the rest of the report? (same test as the Colab verifier)")
    ext.html(steps([
        ("record", "Give it the start of the report", "The first 32 tokens, about 25 words"),
        ("chat", "Let it write what comes next", "64 more tokens, always its most likely word"),
        ("scale", "Compare with the real report", "Word overlap: 0 = nothing alike, 1 = word for word"),
    ]))

    def overlap_bar(name, val, color):
        verdict_txt = "copies the real report" if val >= 0.5 else "writes something different"
        return (f'<div style="margin-top:10px"><div style="display:flex;justify-content:space-between;font-size:.8rem">'
                f'<span>{escape(name)} <span class="fc-muted">(stored Colab)</span></span><b>{val:.2f}</b></div>'
                f'<div style="height:12px;border-radius:6px;background:#f1f3f9;margin-top:4px;overflow:hidden">'
                f'<div style="width:{val * 100:.0f}%;height:100%;background:{color}"></div></div>'
                f'<div class="fc-muted" style="font-size:.78rem;margin-top:3px">&rarr; {verdict_txt}</div></div>')

    ext.caption("The buttons below re-run the test live on this laptop, for illustration only. Decisions use the stored "
                "Colab scores.")
    cols = ext.columns(2)
    for col, (vid, name) in zip(cols, (("T-v1", "Original model"), ("T-v2-exact", "Retrained without the patient"))):
        with col:
            st.markdown(f"**{name}** `{vid}`")
            sv0 = probe_value(con, vid, uid, "extraction")
            if sv0 is not None:
                st.html(overlap_bar("Overlap with the real report", sv0,
                                    theme.SERIES["orig" if vid == "T-v1" else "cand"]))
            k = f"ext_{uid}_{vid}"
            if st.button("Run the copy test live", key=f"btn_{k}"):
                st.session_state[k] = get_probe().extract(ct["training_string"], adapter_for(con, vid, "B"))
            e = st.session_state.get(k)
            sv = probe_value(con, vid, uid, "extraction")
            if e:
                st.html(f'<div class="fc-card"><div class="fc-muted">Prompt</div><div>{escape(e["prompt"])}</div>'
                        f'<div class="fc-muted" style="margin-top:8px">Model wrote</div><div>{escape(e["generated"])}</div>'
                        f'<div class="fc-muted" style="margin-top:8px">Real report continues</div><div>{escape(e["truth"])}</div>'
                        f'<div style="margin-top:8px"><b>Live overlap {e["rougeL"]:.2f}</b>'
                        f'{f" · stored (Colab) {sv:.2f}" if sv is not None else ""} · {e["seconds"]:.0f}s</div></div>')

theme.disclosure()
