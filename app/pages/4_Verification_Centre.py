from contextlib import closing

import streamlit as st

from app.components import check_status_chip, optional_renderer, select_request, select_verified_candidate, verdict_chip
from forgetcheck.db.repo import connect
from forgetcheck.verifier.engine import latest_evidence, latest_verdict


TABS = (
    ("Reference band", "app.verification_tabs", "render_reference_tab"),
    ("Decoys", "app.verification_tabs", "render_controls_tab"),
    ("Leakage", "app.verification_tabs", "render_leakage_tab"),
    ("Utility", "app.verification_tabs", "render_utility_tab"),
    ("Knowledge", "app.knowledge_tab", "render_knowledge_tab"),
)


def show_checks(evidence):
    if not evidence.checks:
        st.info("No checks are recorded.")
        return
    st.dataframe([
        {"Check": check.name, "Layer": check.layer.value, "Status": check.status.value,
         "Value": check.value, "Threshold": check.threshold,
         "Reason": check.reason, "Provenance": check.provenance.label()}
        for check in evidence.checks
    ], hide_index=True)


def show_verification(con, request_id, candidate):
    verdict = latest_verdict(con, request_id, candidate)
    evidence = latest_evidence(con, request_id, candidate)
    if verdict is None or evidence is None:
        st.info("The stored verdict or evidence is unavailable for this candidate.")
        return
    st.subheader("Stored verdict")
    verdict_chip(verdict)
    for reason in verdict.reasons:
        st.text(reason)
    if verdict.per_layer:
        for column, (layer, status) in zip(st.columns(len(verdict.per_layer)), verdict.per_layer.items()):
            with column:
                check_status_chip(layer, status)
    labels = ", ".join(sorted({check.provenance.label() for check in evidence.checks}))
    st.caption(f"Evidence provenance: {labels or 'unrecorded'}")
    if heads := evidence.raw.get("per_head"):
        st.subheader("M-Lite per-head results")
        st.caption(f"LIVE verdicts · Evidence provenance: {labels or 'unrecorded'}")
        renderer = optional_renderer("app.verification_tabs", "render_per_head")
        if renderer is not None:
            try:
                renderer(con, request_id, candidate)
            except NotImplementedError:
                renderer = None
        if renderer is None:
            st.dataframe([
                {"Head": head, "Verdict": result.get("verdict"), "Provenance": "LIVE"}
                for head, result in heads.items()
            ], hide_index=True)
    with st.expander("All stored checks"):
        show_checks(evidence)
    for tab, (label, module_name, function_name) in zip(st.tabs([spec[0] for spec in TABS]), TABS):
        with tab:
            renderer = optional_renderer(module_name, function_name)
            if renderer is not None:
                try:
                    renderer(con, request_id, candidate)
                except NotImplementedError:
                    renderer = None
            if renderer is None:
                st.info(f"{label} is unavailable. Showing the stored checks.")
                show_checks(evidence)

from app import theme
theme.page('Verification centre', "a", 'Is the fix good enough to release? Stored evidence, verdicts and charts.')
with closing(connect()) as con:
    request = select_request(con, "verification_request")
    if request is not None:
        candidate = select_verified_candidate(con, request.request_id, "verification_candidate")
        if candidate is not None:
            show_verification(con, request.request_id, candidate)
