"""One visual language for the whole app: CSS, status chips, the request-pathway strip, cards, the real/simulated
strip and a Plotly template.

Look: soft lavender canvas, white cards, indigo for the hospital, dark ink + lime for ForgetCheck.
Status colours (green approve / red block / amber hold / grey) are RESERVED for verdicts and checks and are ALWAYS
shown with an icon and a word, never colour alone. Lime is decoration only (current step, selection), never a result.
"""
from __future__ import annotations

from html import escape

import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

INDIGO, INDIGO_SOFT = "#5b5fd9", "#eef0ff"
LIME, LIME_SOFT = "#d4f26a", "#f4fbd9"
HOSPITAL = INDIGO        # hospital workspace accent
AUDITOR = "#1b2130"      # ForgetCheck accent (dark ink, paired with lime)
INK, INK_2, LINE, SURFACE, CANVAS = "#151b28", "#5b6477", "#e4e8f1", "#ffffff", "#f3f6fc"

# status -> (icon, word, fg, bg). Codes are display-level; verdict codes in the rules never change.
STATUS = {
    "pass":         ("✓", "Pass",                       "#0b6b1d", "#e3f5e6"),
    "approve":      ("✓", "APPROVE",                    "#0b6b1d", "#e3f5e6"),
    "forgotten":    ("✓", "Forgotten (by our criteria)", "#0b6b1d", "#e3f5e6"),
    "corrected":    ("✓", "Corrected (by our criteria)", "#0b6b1d", "#e3f5e6"),
    "removed":      ("✓", "Removed",                    "#0b6b1d", "#e3f5e6"),
    "fail":         ("✗", "Fail",                       "#a32122", "#fbe4e4"),
    "block":        ("✗", "BLOCK",                      "#a32122", "#fbe4e4"),
    "residual":     ("✗", "Residual information",       "#a32122", "#fbe4e4"),
    "old_answer":   ("✗", "Old answer still served",    "#a32122", "#fbe4e4"),
    "present":      ("●", "Holds this record",          "#3f44b8", "#eef0ff"),
    "hold":         ("?", "HOLD",                       "#7a5200", "#fdf1d6"),
    "inconclusive": ("?", "Can't tell",                 "#7a5200", "#fdf1d6"),
    "not_in_data":  ("○", "Not in registered training data", "#4b5563", "#eef1f5"),
    "not_tested":   ("–", "Not tested",                 "#4b5563", "#eef1f5"),
    "not_applicable": ("–", "Not applicable",           "#4b5563", "#eef1f5"),
    "not_covered":  ("–", "Not covered",                "#4b5563", "#eef1f5"),
}

CSS = f"""
<style>
:root {{ --hosp:{HOSPITAL}; --aud:{AUDITOR}; --ink:{INK}; --ink2:{INK_2}; --line:{LINE}; --indigo:{INDIGO};
        --indigo-soft:{INDIGO_SOFT}; --lime:{LIME}; --lime-soft:{LIME_SOFT}; }}
.stApp {{ background: radial-gradient(1200px 500px at 85% -10%, #e2ecff 0%, rgba(226,236,255,0) 60%),
                      linear-gradient(180deg, #eef3fd 0%, {CANVAS} 45%, {CANVAS} 100%); }}
.block-container {{ padding-top: 2.4rem; max-width: 1280px; }}
header[data-testid="stHeader"] {{ background: transparent; }}
h1, h2, h3 {{ letter-spacing: -0.02em; color: var(--ink); }}
h1 {{ font-weight: 800 !important; }}
@keyframes fcUp {{ from {{ opacity: 0; transform: translateY(10px); }} to {{ opacity: 1; transform: none; }} }}
@keyframes fcGlow {{ 0%,100% {{ box-shadow: 0 0 0 0 rgba(91,95,217,.35); }} 50% {{ box-shadow: 0 0 0 6px rgba(91,95,217,0); }} }}
@keyframes fcDash {{ to {{ stroke-dashoffset: -24; }} }}
.fc-eyebrow {{ font-size: .72rem; font-weight: 700; letter-spacing: .09em; text-transform: uppercase;
               display:inline-flex; align-items:center; gap:6px; }}
.fc-eyebrow.h {{ color: var(--hosp); }}
.fc-eyebrow.a {{ color: var(--aud); }}
.fc-eyebrow.a::before {{ content:""; width:8px; height:8px; border-radius:4px; background: var(--lime);
                         box-shadow: 0 0 0 2px var(--aud); }}
.fc-card {{ background: #fff; border: 1px solid var(--line); border-radius: 16px; padding: 16px 18px;
           box-shadow: 0 1px 2px rgba(16,24,40,.04), 0 6px 20px rgba(60,70,140,.05); animation: fcUp .45s both; }}
.fc-card h4 {{ margin: 0 0 4px 0; font-size: .98rem; }}
.fc-muted {{ color: var(--ink2); font-size: .88rem; }}
.fc-chip {{ display:inline-flex; align-items:center; gap:.35rem; border-radius: 999px; padding: .16rem .65rem;
           font-size: .79rem; font-weight: 650; white-space: nowrap; }}
.fc-kpi {{ background:#fff; border:1px solid var(--line); border-radius:16px; padding:14px 16px; animation: fcUp .45s both; }}
.fc-kpi .v {{ font-size: 1.9rem; font-weight: 800; color: var(--ink); line-height: 1.1; }}
.fc-kpi .l {{ font-size: .80rem; color: var(--ink2); }}
.fc-banner {{ display:flex; gap:18px; align-items:flex-start; background:#fff; border:1px solid var(--line);
             border-left: 5px solid var(--hosp); border-radius: 16px; padding: 14px 18px; animation: fcUp .45s both; }}
.fc-banner .id {{ font-size: 1.25rem; font-weight: 750; }}
.fc-kv {{ display:grid; grid-template-columns: max-content 1fr; gap: 2px 12px; font-size: .86rem; }}
.fc-kv dt {{ color: var(--ink2); }} .fc-kv dd {{ margin: 0; }}
.fc-strip {{ margin-top: 28px; padding: 10px 14px; border-top: 1px solid var(--line); color: var(--ink2); font-size: .78rem; }}
.fc-vs {{ display:grid; grid-template-columns: 1fr 1fr; gap: 14px; }}
.fc-vs .col {{ background:#fff; border:1px solid var(--line); border-radius:16px; padding:14px 16px; animation: fcUp .45s both; }}
.fc-vs .col.h {{ border-top: 4px solid var(--hosp); }} .fc-vs .col.a {{ border-top: 4px solid var(--aud); }}
.fc-vs .row {{ display:flex; justify-content:space-between; align-items:center; gap:10px; padding:8px 0;
              border-bottom:1px dashed var(--line); font-size:.92rem; }}
.fc-vs .row:last-child {{ border-bottom: 0; }}
.fc-usecase h4 {{ margin:0 0 4px 0; font-size:1.02rem; }}
.fc-objective {{ font-size: 1.02rem; line-height: 1.5; padding: 14px 18px; border-radius: 16px;
                background: #fff; border: 1px solid var(--line); border-left: 5px solid var(--lime);
                animation: fcUp .45s both; }}
/* request pathway strip (Porter et al. 2026, Box 2) */
.fc-path {{ margin: 0 0 14px 0; animation: fcUp .4s both; }}
.fc-path .hd {{ font-size:.72rem; color: var(--ink2); margin-bottom:6px; display:flex; gap:14px; align-items:center; }}
.fc-path .key {{ display:inline-flex; align-items:center; gap:5px; }}
.fc-path .key i {{ width:12px; height:12px; border-radius:6px; background: var(--aud); box-shadow: inset 0 0 0 3px var(--aud), inset 0 0 0 6px var(--lime); }}
.fc-path .row {{ display:flex; align-items:center; gap:0; flex-wrap:nowrap; overflow-x:auto; }}
.fc-path .ps {{ display:inline-flex; align-items:center; gap:7px; padding:4px 9px 4px 4px; border-radius:999px;
               background:#fff; border:1px solid var(--line); font-size:.74rem; color: var(--ink2); white-space:nowrap; }}
.fc-path .ps .n {{ width:20px; height:20px; border-radius:10px; display:inline-flex; align-items:center;
                  justify-content:center; font-size:.7rem; font-weight:700; background:#eef1f6; color: var(--ink2); }}
.fc-path .ps.fc .n {{ background: var(--aud); color: var(--lime); }}
.fc-path .ps.on {{ background: var(--indigo); border-color: var(--indigo); color:#fff; font-weight:650;
                  animation: fcGlow 2.4s ease-in-out infinite; }}
.fc-path .ps.on .n {{ background:#fff; color: var(--indigo); }}
.fc-path .ps.on.fc .n {{ background: var(--lime); color: var(--aud); }}
.fc-path .ln {{ flex:1 1 6px; min-width:6px; max-width:18px; height:2px; background: var(--line); }}
.fc-path .ln.on {{ background: var(--indigo); }}
/* member-style cards: st.container(key="fccard_...") */
div[class*="st-key-fccard"] {{ background:#fff; border:1px solid var(--line); border-radius:18px; padding:16px 18px;
    box-shadow: 0 1px 2px rgba(16,24,40,.04); transition: transform .18s ease, box-shadow .18s ease, border-color .18s;
    animation: fcUp .5s both; }}
div[class*="st-key-fccard"]:hover {{ transform: translateY(-4px); border-color:#cfd5ff;
    box-shadow: 0 14px 30px rgba(60,70,160,.12); }}
div[class*="st-key-fccard"] .fc-arrow {{ opacity:0; transform: translateX(-6px); transition: all .2s ease;
    color: var(--indigo); font-weight:700; }}
div[class*="st-key-fccard"]:hover .fc-arrow {{ opacity:1; transform:none; }}
.fc-mc-top {{ display:flex; justify-content:space-between; align-items:flex-start; }}
.fc-avatar {{ width:44px; height:44px; border-radius:22px; display:flex; align-items:center; justify-content:center;
             background: var(--indigo-soft); color: var(--indigo); border:1px solid #dfe2ff; }}
.fc-avatar.a {{ background: var(--aud); color: var(--lime); border-color: var(--aud); }}
.fc-mc-title {{ font-size:1.05rem; font-weight:700; color: var(--ink); margin-top:10px; }}
.fc-mc-sub {{ font-size:.86rem; color: var(--ink2); }}
.fc-mc-kv {{ display:grid; grid-template-columns: 1fr 1fr; gap:6px 12px; margin-top:10px; }}
.fc-mc-kv .k {{ font-size:.7rem; color: var(--ink2); }} .fc-mc-kv .v {{ font-size:.86rem; color: var(--ink); }}
.fc-tag {{ font-size:.72rem; padding:2px 8px; border-radius:999px; background:#eef1f6; color: var(--ink2); white-space:nowrap; }}
.fc-tag.lime {{ background: var(--lime-soft); color:#4a5a00; }} .fc-tag.indigo {{ background: var(--indigo-soft); color:#3f44b8; }}
/* sidebar */
section[data-testid="stSidebar"] {{ background: #fff; border-right: 1px solid var(--line); }}
[data-testid="stSidebarNavLink"] {{ border-radius: 10px; }}
[data-testid="stSidebarNavLink"][aria-current="page"] {{ background: var(--lime-soft) !important; }}
[data-testid="stSidebarNavLink"][aria-current="page"] span {{ color: var(--ink) !important; font-weight: 650; }}
.stButton button, .stDownloadButton button {{ border-radius: 10px; }}
[data-testid="stExpander"] details {{ border-radius: 14px; background:#fff; }}
</style>
"""

DISCLOSURE = ("<b>Real:</b> models, training runs, retrains, scores, verdicts, document search, cache and live answers; "
              "case reports are public, de-identified (PMC-Patients, MultiCaRe). "
              "<b>Simulated:</b> the hospital, its four sites, staff roles and patient IDs. "
              "<b>Synthetic:</b> the planted wrong drugs (FC-002). <b>Fictional:</b> the clinical guidelines (FC-003). "
              "<b>Stored</b> = computed on Colab GPUs and imported; <b>live</b> = computed by this app now.")

# The guided demo, in order: (page file, page title, short label). Titles must match theme.page() calls.
DEMO = [
    ("pages/h1_Hospital_Overview.py", "The hospital", "1 Hospital"),
    ("pages/h2_Patients.py", "The patient", "2 Patient"),
    ("pages/d3_Trace.py", "Trace the data", "3 Trace"),
    ("pages/d4_Erase.py", "Erase the record", "4 Erase"),
    ("pages/c1_Model_Probe.py", "The proper fix", "5 Proper fix"),
    ("pages/h5_Imaging.py", "Images", "6 Images"),
    ("pages/h4_Assistant.py", "Guideline change", "7 Guideline"),
    ("pages/c3_Inventory.py", "Release", "8 Release"),
    ("pages/6_Audit_Challenge_Lab.py", "Challenge lab", "9 Challenge"),
]
STORY = [(label, title) for _, title, label in DEMO]

# Porter et al., npj Digit Med 9:876 (2026), Box 2 "Governance pathway for unlearning in deployed clinical AI",
# in plain words. True = a step ForgetCheck performs (impact mapping, validation, release gate).
PATHWAY = [("Request received", False), ("Find every copy", True), ("Contain", False), ("Approve the plan", False),
           ("Choose the fix", False), ("Apply the fix", False), ("Check the fix", True), ("Release", True)]
PAGE_STEPS = {
    "The hospital": [], "The patient": [1, 2], "Trace the data": [2], "Erase the record": [5, 6, 7],
    "The proper fix": [5, 6, 7], "Images": [7], "Guideline change": [1, 6, 7], "Release": [8],
    "Challenge lab": [7], "Requests": [1], "Command centre": [1], "Lineage graph": [2],
    "Remediation studio": [3, 4, 5, 6], "Verification centre": [7], "Release & certificates": [8],
}


def apply() -> None:
    st.html(CSS)


def chip(status: str, text: str | None = None) -> str:
    icon, word, fg, bg = STATUS.get(status, STATUS["not_tested"])
    return (f'<span class="fc-chip" style="color:{fg};background:{bg}">'
            f'<span aria-hidden="true">{icon}</span>{escape(text or word)}</span>')


def eyebrow(text: str, side: str = "h") -> None:
    st.html(f'<div class="fc-eyebrow {side}">{escape(text)}</div>')


def kpi(value, label: str) -> str:
    return f'<div class="fc-kpi"><div class="v">{escape(str(value))}</div><div class="l">{escape(label)}</div></div>'


def kpis(items: list[tuple]) -> None:
    cols = st.columns(len(items))
    for col, (v, l) in zip(cols, items):
        col.html(kpi(v, l))


def disclosure() -> None:
    next_step()
    st.html(f'<div class="fc-strip">{DISCLOSURE}</div>')


def next_step() -> None:
    """A 'Next step' link at the bottom of every demo page."""
    cur = st.session_state.get("_fc_page")
    titles = [t for _, t, _ in DEMO]
    if cur in titles and titles.index(cur) + 1 < len(DEMO):
        path, title, label = DEMO[titles.index(cur) + 1]
        st.write("")
        st.page_link(path, label=f"Next step · {label.split(' ', 1)[0]} · {title}", icon=":material/arrow_forward:")


def badge(kind: str) -> str:
    """LIVE = computed by the app now; STORED = computed on Colab and imported (official)."""
    if kind == "live":
        return ('<span class="fc-chip" style="color:#fff;background:#151b28" title="computed by this app now">'
                '● LIVE</span>')
    return ('<span class="fc-chip" style="color:#4b5563;background:#fff;border:1px solid #9aa4b2" '
            'title="computed on Colab GPUs and imported; the official result">◆ STORED</span>')


def pathway(current: str) -> None:
    """The 8-step request pathway on every page; the steps this page shows are lit."""
    if not st.session_state.get("demo_mode", True):
        return
    lit = set(PAGE_STEPS.get(current, []))
    parts = []
    for i, (name, fc) in enumerate(PATHWAY, start=1):
        if i > 1:
            parts.append(f'<span class="ln{" on" if i in lit and i - 1 in lit else ""}"></span>')
        parts.append(f'<span class="ps{" fc" if fc else ""}{" on" if i in lit else ""}"><span class="n">{i}</span>'
                     f'{escape(name)}</span>')
    st.html('<div class="fc-path"><div class="hd"><span>Every request follows this pathway '
            '(Porter et al., npj Digit Med 2026, Box 2)</span><span class="key"><i></i>ForgetCheck&rsquo;s steps'
            '</span></div><div class="row">' + "".join(parts) + '</div></div>')


story_bar = pathway     # old name kept for any caller


def card(key: str):
    """A member-style card (white, rounded, lifts on hover). Use as: with theme.card("x"): ..."""
    return st.container(key=f"fccard_{key}")


def card_head(icon_svg: str, title: str, sub: str = "", tag: str = "", tag_kind: str = "",
              fc: bool = False) -> str:
    t = f'<span class="fc-tag {tag_kind}">{escape(tag)}</span>' if tag else ""
    return (f'<div class="fc-mc-top"><div class="fc-avatar{" a" if fc else ""}">{icon_svg}</div>{t}</div>'
            f'<div class="fc-mc-title">{escape(title)}</div>'
            + (f'<div class="fc-mc-sub">{escape(sub)}</div>' if sub else ""))


def objective() -> None:
    st.html('<div class="fc-objective"><b>Deleting a record does not make the AI forget it.</b> ForgetCheck checks '
            'the AI components we support and approves an update only when the evidence says the information is '
            'gone and the model still works. When the evidence cannot decide, it says so.</div>')


def page(title: str, side: str, subtitle: str = "", label: str | None = None) -> None:
    st.session_state["_fc_page"] = title
    apply()
    pathway(title)
    eyebrow(label or ("Hospital workspace" if side == "h" else "ForgetCheck"), side)
    st.title(title)
    if subtitle:
        st.caption(subtitle)


# ---------------------------------------------------------------- charts
SERIES = {"ref": "#257de0", "orig": "#f47230", "cand": "#00a383", "base": "#8a94a3"}  # slots 1-3 + neutral

_tmpl = go.layout.Template()
_tmpl.layout = go.Layout(
    font=dict(family="Segoe UI, Inter, system-ui, sans-serif", size=13, color=INK),
    paper_bgcolor=SURFACE, plot_bgcolor=SURFACE,
    xaxis=dict(showgrid=True, gridcolor="#eef1f5", zeroline=False, linecolor=LINE, ticks="outside", tickcolor=LINE),
    yaxis=dict(showgrid=False, zeroline=False, linecolor=LINE),
    margin=dict(l=10, r=20, t=48, b=40),
    hoverlabel=dict(bgcolor="#fff", bordercolor=LINE, font=dict(color=INK)),
    legend=dict(orientation="h", y=-0.22, x=0, font=dict(size=12)),
    title=dict(font=dict(size=15), x=0, xanchor="left"),
)
pio.templates["forgetcheck"] = _tmpl


def fig_defaults(fig: go.Figure, height: int = 280) -> go.Figure:
    fig.update_layout(template="forgetcheck", height=height)
    return fig
