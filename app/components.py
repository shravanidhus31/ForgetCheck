"""Shared Streamlit display components."""
from html import escape

import streamlit as st

from forgetcheck.contracts import Provenance, ProvKind, ReleaseDecision, Verdict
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
