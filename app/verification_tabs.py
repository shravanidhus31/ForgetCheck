"""Verification Centre tabs (page 4). Owner: Shravani. Niyati's page calls the render_* functions.

Rules: this file only DRAWS stored evidence. It reads Evidence/Verdict through
forgetcheck.verifier.engine.latest_evidence / latest_verdict (no SQL here) and never decides a verdict.

Charts (dataviz method; palette = reference palette slots 1-3, validated light and dark, all pairs):
  blue   = honest retrains (the band)      orange = original model (before the fix)
  aqua   = candidate (after the fix)       aqua is < 3:1 on the light surface -> direct labels + table view
Every chart has a legend, direct labels on the two key dots, a hover tooltip, and a table view.
"""
from __future__ import annotations

import plotly.graph_objects as go

PAL = {
    "light": {"ref": "#2a78d6", "orig": "#eb6834", "cand": "#1baf7a", "band": "rgba(42,120,214,0.10)",
              "surface": "#fcfcfb", "text": "#0b0b0b", "muted": "#52514e", "grid": "#e4e3df"},
    "dark": {"ref": "#3987e5", "orig": "#d95926", "cand": "#199e70", "band": "rgba(57,135,229,0.14)",
             "surface": "#1a1a19", "text": "#f0efec", "muted": "#c3c2b7", "grid": "#383835"},
}
STATUS = {"pass": ("✓", "#0ca30c", "Pass"), "fail": ("✗", "#d03b3b", "Fail"),
          "inconclusive": ("?", "#fab219", "Can't tell"), "not_applicable": ("–", "#8a8986", "Not run")}


def _layout(fig: go.Figure, title: str, x_title: str, mode: str, height: int = 260) -> go.Figure:
    p = PAL[mode]
    fig.update_layout(
        title=dict(text=title, font=dict(size=15, color=p["text"]), x=0, xanchor="left"),
        height=height + 40, margin=dict(l=10, r=30, t=50, b=85),
        paper_bgcolor=p["surface"], plot_bgcolor=p["surface"], font=dict(color=p["muted"], size=12),
        legend=dict(orientation="h", yref="container", y=0.02, yanchor="bottom", x=0, font=dict(color=p["text"])),
        hoverlabel=dict(bgcolor=p["surface"], font=dict(color=p["text"])))
    fig.update_xaxes(title=dict(text=x_title, font=dict(color=p["muted"])), gridcolor=p["grid"], gridwidth=1,
                     zeroline=False, linecolor=p["grid"])
    fig.update_yaxes(showgrid=False, linecolor=p["grid"], tickfont=dict(color=p["text"]))
    return fig


def _dot(fig, x, y, name, color, mode, label=None, hover=None, size=12, symbol="circle"):
    fig.add_trace(go.Scatter(
        x=x, y=y, mode="markers+text" if label else "markers", name=name,
        marker=dict(size=size, color=color, symbol=symbol, line=dict(width=2, color=PAL[mode]["surface"])),
        text=[label] * len(x) if label else None, textposition="top center",
        textfont=dict(color=PAL[mode]["text"], size=12),
        hovertemplate=(hover or name + ": %{x:.4f}") + "<extra></extra>"))


# ------------------------------------------------------------------ figures (pure: evidence.raw in, figure out)
def band_figure(raw: dict, title: str = "Is the patient forgotten? (target vs honest retrains)", mode: str = "light"):
    """Strip chart: 5 honest-retrain dots + the band (range +- tau), the original and the candidate."""
    if "band" not in raw:
        return None
    p, fig = PAL[mode], go.Figure()
    lo, hi = raw["band"]
    rows = ["Honest retrains", "Original (before fix)", "Candidate (after fix)"]
    fig.add_shape(type="rect", x0=lo, x1=hi, y0=-0.5, y1=2.5, fillcolor=p["band"], line=dict(width=0), layer="below")
    fig.add_annotation(x=(lo + hi) / 2, y=2.45, text="honest band", showarrow=False,
                       font=dict(color=p["muted"], size=11), yanchor="top")
    refs = raw.get("target_refs", {})
    _dot(fig, list(refs.values()), [rows[0]] * len(refs), "Honest retrains (without the patient)", p["ref"], mode,
         hover="clean retrain: %{x:.4f}")
    _dot(fig, [raw["target_original"]], [rows[1]], "Original model", p["orig"], mode,
         label=f"{raw['target_original']:.3f}", hover="original: %{x:.4f}")
    _dot(fig, [raw["target_candidate"]], [rows[2]], "Candidate", p["cand"], mode, size=14, symbol="diamond",
         label=f"{raw['target_candidate']:.3f}", hover="candidate: %{x:.4f}")
    fig.update_yaxes(categoryorder="array", categoryarray=rows[::-1])
    return _layout(fig, title, "Target's score (loss): lower = more familiar to the model", mode)


def decoy_figure(raw: dict, mode: str = "light"):
    """Did never-trained decoys move more under the candidate than under honest retrains?"""
    if "decoy_shift_candidate" not in raw:
        return None
    p, fig, tau = PAL[mode], go.Figure(), raw.get("tau", 0.0)
    ref = raw["decoy_shift_refs"]
    rows = ["Honest retrains", "Candidate"]
    fig.add_shape(type="rect", x0=ref - tau, x1=ref + tau, y0=-0.5, y1=1.5, fillcolor=p["band"],
                  line=dict(width=0), layer="below")
    _dot(fig, [ref], [rows[0]], "Honest retrains (median shift)", p["ref"], mode, label=f"{ref:+.3f}")
    _dot(fig, [raw["decoy_shift_candidate"]], [rows[1]], "Candidate", p["cand"], mode, size=14, symbol="diamond",
         label=f"{raw['decoy_shift_candidate']:+.3f}")
    fig.update_yaxes(categoryorder="array", categoryarray=rows[::-1])
    return _layout(fig, f"Never-trained decoys ({raw.get('n_decoys', '?')} cases): side effects?",
                   "Median change in decoy loss vs the original model", mode, height=220)


def utility_figure(raw: dict, mode: str = "light"):
    """Relative check: other patients of the same site, candidate vs the honest retrains' range (+- tau)."""
    if "utility_candidate" not in raw:
        return None
    p, fig, tau = PAL[mode], go.Figure(), raw.get("tau", 0.0)
    u, row = raw["utility_refs"], ["Other same-site patients"]
    fig.add_shape(type="rect", x0=min(u) - tau, x1=max(u) + tau, y0=-0.5, y1=0.5, fillcolor=p["band"],
                  line=dict(width=0), layer="below")
    _dot(fig, u, row * len(u), "Honest retrains", p["ref"], mode, hover="clean retrain: %{x:.4f}")
    _dot(fig, [raw["utility_candidate"]], row, "Candidate", p["cand"], mode, size=14, symbol="diamond",
         label=f"{raw['utility_candidate']:.3f}")
    fig.update_yaxes(range=[-0.6, 0.9])
    return _layout(fig, f"Side effects on the other {raw.get('n_retained', '')} patients of the same site",
                   "Mean loss (should stay inside the honest range)", mode, height=210)


def floor_figure(raw: dict, mode: str = "light"):
    """Fixed floor: never-trained reports must not be less familiar than to the untouched base model (+ tau)."""
    if "heldout_candidate" not in raw:
        return None
    p, fig, tau, row = PAL[mode], go.Figure(), raw.get("tau", 0.0), ["Never-trained reports"]
    anchor = raw.get("heldout_in_service", raw.get("heldout_base"))
    limit = anchor + tau
    fig.add_vline(x=limit, line=dict(color=p["muted"], width=1),
                  annotation=dict(text=f"floor {limit:.3f}", font=dict(color=p["muted"], size=11)),
                  annotation_position="top right")
    _dot(fig, [anchor], row, "Model in service (before the fix)", p["orig"], mode, hover="in service: %{x:.4f}")
    fig.add_trace(go.Scatter(
        x=[raw["heldout_candidate"]], y=row, mode="markers+text", name="Candidate",
        marker=dict(size=14, color=p["cand"], symbol="diamond", line=dict(width=2, color=p["surface"])),
        text=[f"{raw['heldout_candidate']:.3f}"], textposition="bottom center",
        textfont=dict(color=p["text"], size=12), hovertemplate="candidate: %{x:.4f}<extra></extra>"))
    fig.update_yaxes(range=[-0.8, 0.8])
    return _layout(fig, f"Floor: {raw.get('n_heldout', '')} never-trained reports vs the model in service (FC-DEV-1)",
                   "Mean loss (candidate must stay at or left of the floor)", mode, height=210)


def layer_rows(evidence) -> list[dict]:
    """One row per layer (weights / RAG / cache / registry / system): its worst status and the reasons."""
    order = {"fail": 3, "inconclusive": 2, "pass": 1, "not_applicable": 0}
    out: dict[str, dict] = {}
    for c in evidence.checks:
        r = out.setdefault(c.layer.value, {"layer": c.layer.value, "status": "not_applicable", "checks": []})
        if order[c.status.value] > order[r["status"]]:
            r["status"] = c.status.value
        r["checks"].append({"check": c.name, "status": c.status.value, "value": c.value, "threshold": c.threshold,
                            "reason": c.reason, "provenance": c.provenance.label()})
    return [out[k] for k in ("weights", "rag", "cache", "registry", "system") if k in out]


def per_head_rows(evidence) -> list[dict]:
    """M-Lite: one row per head with its own verdict (empty for the text track)."""
    return [{"head": h, "verdict": v.get("verdict"), "first_reason": (v.get("reasons") or [""])[0]}
            for h, v in (evidence.raw.get("per_head") or {}).items()]


def checks_table(evidence) -> list[dict]:
    return [{"check": c.name, "layer": c.layer.value, "status": c.status.value, "value": c.value,
             "threshold": c.threshold, "reason": c.reason, "evidence": c.provenance.label()} for c in evidence.checks]


# ------------------------------------------------------------------ Streamlit renderers (called from page 4)
def _theme() -> str:
    try:
        import streamlit as st
        return "dark" if getattr(st.context, "theme", None) and st.context.theme.type == "dark" else "light"
    except Exception:
        return "light"


def _evidence(con, request_id, candidate_version):
    from forgetcheck.verifier.engine import latest_evidence
    return latest_evidence(con, request_id, candidate_version)


def _show(fig, table: list[dict]):
    import streamlit as st
    if fig is None:
        st.info("This check was not run for this request (it will appear in the certificate's 'not covered' list).")
        return
    st.plotly_chart(fig, use_container_width=True)
    with st.expander("Table view"):
        st.dataframe(table, use_container_width=True)


def _heads(ev):
    """Text track: one panel (raw). M-Lite: one panel per head (raw['per_head'][h])."""
    ph = ev.raw.get("per_head")
    return [(f"Head: {h}", v) for h, v in ph.items()] if ph else [("", ev.raw)]


def render_reference_tab(con, request_id: str, candidate_version: str):
    import streamlit as st
    ev = _evidence(con, request_id, candidate_version)
    if ev is None:
        st.info("No ForgetCheck result yet: press 'Send to ForgetCheck' in the Remediation Studio.")
        return
    mode = _theme()
    for label, raw in _heads(ev):
        if label:
            st.markdown(f"**{label}**")
        fig = band_figure(raw, mode=mode)
        table = [{"model": k, "target loss": v} for k, v in raw.get("target_refs", {}).items()]
        if fig is not None:
            table += [{"model": "original", "target loss": raw["target_original"]},
                      {"model": "candidate", "target loss": raw["target_candidate"]},
                      {"model": "band (low, high)", "target loss": raw["band"]}, {"model": "tau", "target loss": raw.get("tau")}]
        _show(fig, table)


def render_controls_tab(con, request_id: str, candidate_version: str):
    import streamlit as st
    ev = _evidence(con, request_id, candidate_version)
    if ev is None:
        st.info("No ForgetCheck result yet.")
        return
    mode = _theme()
    for label, raw in _heads(ev):
        if label:
            st.markdown(f"**{label}**")
        _show(decoy_figure(raw, mode=mode), [{k: raw.get(k) for k in ("decoy_shift_candidate", "decoy_shift_refs",
                                                                      "tau", "n_decoys")}])


def render_leakage_tab(con, request_id: str, candidate_version: str):
    import streamlit as st
    ev = _evidence(con, request_id, candidate_version)
    if ev is None:
        st.info("No ForgetCheck result yet.")
        return
    rows = layer_rows(ev)
    cols = st.columns(len(rows))
    for col, r in zip(cols, rows):
        icon, color, word = STATUS[r["status"]]
        col.markdown(f"<div style='border:1px solid {color};border-radius:8px;padding:10px'>"
                     f"<b>{r['layer'].upper()}</b><br><span style='color:{color};font-size:20px'>{icon}</span> {word}"
                     f"</div>", unsafe_allow_html=True)
    for r in rows:
        with st.expander(f"{r['layer']}: details"):
            st.dataframe(r["checks"], use_container_width=True)


def render_utility_tab(con, request_id: str, candidate_version: str):
    import streamlit as st
    ev = _evidence(con, request_id, candidate_version)
    if ev is None:
        st.info("No ForgetCheck result yet.")
        return
    mode = _theme()
    for label, raw in _heads(ev):
        if label:
            st.markdown(f"**{label}**")
        _show(utility_figure(raw, mode=mode), [{k: raw.get(k) for k in ("utility_candidate", "utility_refs", "tau",
                                                                        "n_retained")}])
        _show(floor_figure(raw, mode=mode), [{k: raw.get(k) for k in ("heldout_candidate", "heldout_in_service",
                                                                      "heldout_base", "tau", "n_heldout")}])


def render_per_head(con, request_id: str, candidate_version: str):
    """M-Lite only: the per-head verdict row shown above the tabs. Does nothing for the text track."""
    import streamlit as st
    ev = _evidence(con, request_id, candidate_version)
    rows = per_head_rows(ev) if ev else []
    if not rows:
        return
    cols = st.columns(len(rows))
    for col, r in zip(cols, rows):
        col.metric(f"{r['head']} head", r["verdict"])
        col.caption(r["first_reason"][:160])
