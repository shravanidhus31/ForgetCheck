from contextlib import closing

import streamlit as st

from app.components import select_request, select_verified_candidate, verdict_chip
from forgetcheck.db.repo import connect
from forgetcheck.governance.certificate import certificate, latest_certificate, render_markdown
from forgetcheck.governance.gate import apply_decision, decide
from forgetcheck.governance.regression import regression_failures, rerun_history
from forgetcheck.governance.rollback import safe_rollback_target
from forgetcheck.registry.runs import version_records
from forgetcheck.verifier.engine import latest_verdict


def show_release(con, request, verdict):
    st.subheader("Release gate")
    verdict_chip(verdict)
    st.write(f"Gate decision (computed now from the stored verdict): **{decide(verdict).value.upper()}**")
    if not request.authority_ok:
        st.info("Intake blocked this request.")
    if st.button("Apply stored-verdict decision", type="primary", disabled=not request.authority_ok):
        try:
            outcome = apply_decision(con, request.request_id, verdict)
        except (ModuleNotFoundError, NotImplementedError) as exc:
            if isinstance(exc, ModuleNotFoundError) and exc.name != "forgetcheck.verifier.checks_replace":
                raise
            st.info("Release could not run a required verifier in this checkout.")
        except ValueError as exc:
            st.error(str(exc))
        else:
            st.success(f"Release gate outcome (LIVE): {outcome.value.upper()}.")


def show_regression(con, candidate):
    st.subheader("Rollback and regression")
    with st.container():
        if st.button("Run historical checks"):
            try:
                results = rerun_history(con, candidate)
            except (ModuleNotFoundError, NotImplementedError) as exc:
                if isinstance(exc, ModuleNotFoundError) and exc.name != "forgetcheck.verifier.checks_replace":
                    raise
                st.info("A historical request needs a verifier that is unavailable in this checkout.")
            else:
                if results:
                    st.dataframe([
                        {"Request": result.request_id, "Verdict": result.verdict.value,
                         "Reasons": result.reasons, "Provenance": "LIVE"}
                        for result in results
                    ], hide_index=True)
                else:
                    st.info("No approved requests to recheck.")
        failures = regression_failures(con, candidate)
        if failures:
            with st.expander("Stored regression failures"):
                st.dataframe(failures, hide_index=True)
        target = safe_rollback_target(con, same_track_as=candidate)
        st.text(f"Safe rollback target (LIVE): {target or 'No eligible release'}")


def show_certificate(con, request_id, candidate):
    st.subheader("Evidence certificate")
    latest = latest_verdict(con, request_id)
    is_latest = latest is not None and latest.candidate_version == candidate
    if not is_latest:
        st.caption("Select the latest verified candidate to generate a new certificate.")
    if st.button("Generate certificate", disabled=not is_latest):
        try:
            certificate(con, request_id)
        except ValueError as exc:
            st.error(str(exc))
    cert = latest_certificate(con, request_id, candidate)
    if cert is not None:
        st.caption(f"LIVE registry · Stored certificate generated {cert.created_at} (UTC)")
        st.code(cert.sha256, language=None)
        if cert.prev_cert_sha256:
            st.caption("Previous certificate SHA-256")
            st.code(cert.prev_cert_sha256, language=None)
        st.download_button("Download Markdown", render_markdown(cert), f"{request_id}-certificate.md",
                           mime="text/markdown")
        st.download_button("Download JSON", cert.model_dump_json(indent=2), f"{request_id}-certificate.json",
                           mime="application/json")

from app import theme
theme.page('Release & certificates', "a", 'The gate applies the stored verdict; certificates are hash-chained and state their limits.')
with closing(connect()) as con:
    request = select_request(con, "release_request")
    if request is not None:
        candidate = select_verified_candidate(con, request.request_id, "release_candidate")
        if candidate is not None:
            verdict = latest_verdict(con, request.request_id, candidate)
            if verdict is not None:
                show_release(con, request, verdict)
                show_regression(con, candidate)
                show_certificate(con, request.request_id, candidate)
    st.subheader("Version history")
    history = version_records(con)
    if history:
        st.dataframe(history, hide_index=True)
    else:
        st.info("No model versions are stored.")
