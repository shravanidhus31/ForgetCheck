"""Shared Streamlit display components."""
from html import escape
from importlib import import_module

import streamlit as st

from forgetcheck.contracts import CheckStatus, Provenance, ProvKind, ReleaseDecision, Verdict
from forgetcheck.governance.requests import list_requests, verified_candidates
from forgetcheck.registry.runs import has_fixture_runs


PROVENANCE_COLORS = {
    ProvKind.LIVE: "#166534",
    ProvKind.PRECOMPUTED: "#1e40af",
    ProvKind.SIMULATED: "#5b21b6",
    ProvKind.FICTIONAL: "#86198f",
    ProvKind.SYNTHETIC: "#155e75",
    ProvKind.FIXTURE: "#991b1b",
}

VERDICT_COLORS = {
    ReleaseDecision.approve: "#166534",
    ReleaseDecision.block: "#991b1b",
    ReleaseDecision.hold: "#92400e",
}


def _chip(label: str, color: str) -> None:
    st.html(
        f'<span style="display:inline-block;background:{color};color:white;'
        f'border-radius:1rem;padding:0.15rem 0.65rem;font-size:0.875rem;'
        f'font-weight:600">{escape(label)}</span>'
    )


def provenance_badge(prov: Provenance) -> None:
    _chip(prov.label(), PROVENANCE_COLORS[prov.kind])


def fixture_banner(con) -> None:
    if has_fixture_runs(con):
        st.error("FIXTURE data loaded. These test results are for development only.")


def verdict_chip(verdict: Verdict) -> None:
    # Use the verifier's stored classification for styling only.
    live = Provenance(kind=ProvKind.LIVE).label()
    _chip(f"{verdict.verdict.value} · {live}", VERDICT_COLORS[verdict.release])


def select_request(con, key):
    requests = {request.request_id: request for request in list_requests(con)}
    if not requests:
        st.info("Submit a request in Command Centre & Requests to continue.")
        return None
    request_id = st.selectbox(
        "Request (LIVE)", list(requests), key=key,
        format_func=lambda value: f"{value} · {requests[value].type.value} · {requests[value].status.value}",
    )
    return requests[request_id]


def optional_renderer(module_name, function_name):
    try:
        module = import_module(module_name)
    except ModuleNotFoundError as exc:
        if exc.name != module_name:
            raise
        return None
    return getattr(module, function_name, None)


def select_verified_candidate(con, request_id, key):
    versions = verified_candidates(con, request_id)
    if not versions:
        st.info("No stored verification for this request. Send a candidate from Remediation Studio.")
        return None
    return st.selectbox("Verified candidate (LIVE registry)", versions, key=key)


def check_status_chip(layer: str, status: CheckStatus) -> None:
    colors = {
        CheckStatus.PASS: "#166534", CheckStatus.FAIL: "#991b1b",
        CheckStatus.INCONCLUSIVE: "#92400e", CheckStatus.NOT_APPLICABLE: "#475569",
    }
    _chip(f"{layer} · {status.value.replace('_', ' ')} · LIVE", colors[status])
