from contextlib import closing

import streamlit as st

from app.components import optional_renderer, select_request, verdict_chip
from forgetcheck.contracts import RequestType
from forgetcheck.db.repo import connect
from forgetcheck.governance.remediation import METHODS, record_method_choice, run_selected_method
from forgetcheck.governance.rollback import contain
from forgetcheck.registry.runs import version_records
from forgetcheck.verifier.engine import verify


def show_containment(con, request):
    st.subheader("Containment")
    with st.form("containment"):
        action = st.selectbox("Action", ("continue", "restrict", "suspend", "rollback"), key="containment_action")
        reason = st.text_area("Containment reason", key="containment_reason")
        submitted = st.form_submit_button("Apply containment")
    if submitted:
        if not reason.strip():
            st.error("Enter a containment reason.")
            return
        contain(con, request.request_id, action, reason.strip())
        st.success(f"{action.capitalize()} recorded for {request.request_id} (LIVE).")


def show_method(con, request):
    st.subheader("Method choice")
    methods = METHODS[request.type]
    method = st.selectbox("Method", list(methods), format_func=lambda item: methods[item][0])
    _, approach, cpu = methods[method]
    st.caption(f"Approach: {approach}")
    with st.form("method_choice"):
        rationale = st.text_area("Rationale", key="method_rationale")
        save = st.form_submit_button("Record method choice")
        run = st.form_submit_button("Run CPU method", disabled=not cpu)
    if save or run:
        if not rationale.strip():
            st.error("Enter the reason for this method.")
        elif run:
            try:
                result = run_selected_method(con, request, method, rationale.strip())
            except NotImplementedError:
                st.info("This CPU method is unavailable in this checkout. The method choice was recorded.")
            else:
                st.success(f"Registered candidate {result.candidate_version} ({result.provenance.label()}).")
        else:
            record_method_choice(con, request, method, rationale.strip())
            st.success("Method choice recorded (LIVE).")


def show_candidates(con, request):
    st.subheader("Stored candidates")
    records = version_records(con, candidates_only=True)
    if not records:
        st.info("No candidate versions are stored.")
        return
    st.dataframe(records, hide_index=True)
    candidate = st.selectbox("Candidate version (LIVE registry)", [row["Version"] for row in records],
                             index=None, key="studio_candidate")
    if st.button("Send to ForgetCheck", type="primary", disabled=candidate is None):
        try:
            _, verdict = verify(con, request.request_id, candidate)
        except ModuleNotFoundError as exc:
            if exc.name != "forgetcheck.verifier.checks_replace":
                raise
            st.info("The CORRECT and UPDATE verifier is unavailable in this checkout.")
        except NotImplementedError:
            st.info("Verification for this request type is unavailable in this checkout.")
        else:
            st.success("Verification stored (LIVE). Open Verification Centre to inspect the evidence.")
            verdict_chip(verdict)

from app import theme
theme.page('Remediation studio', "a", '')
with closing(connect()) as con:
    request = select_request(con, "studio_request")
    if request is not None:
        if not request.authority_ok:
            st.warning("Intake blocked this request. Choose an authorized request to continue.")
        else:
            containment, method = st.columns(2)
            with containment:
                show_containment(con, request)
            with method:
                show_method(con, request)
            show_candidates(con, request)
            if request.type == RequestType.UPDATE:
                renderer = optional_renderer("app.knowledge_tab", "render_update_widget")
                if renderer is None:
                    st.info("The live guideline update widget is unavailable in this checkout.")
                else:
                    try:
                        renderer(con)
                    except NotImplementedError:
                        st.info("The live guideline update widget is unavailable in this checkout.")
