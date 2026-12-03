from contextlib import closing

import streamlit as st

from forgetcheck.db.repo import connect
from forgetcheck.lab.runner import load_cases, run_lab
from forgetcheck.verifier.data import get_version

st.title("Audit Challenge Lab")
st.caption("Compare the case list's expected verdicts with live ForgetCheck results.")
cases = load_cases()
if not cases:
    st.info("No challenge cases are configured in this checkout.")
elif st.button("Run challenge lab", type="primary"):
    with closing(connect()) as con:
        try:
            results = run_lab(con)
        except (ModuleNotFoundError, NotImplementedError) as exc:
            if isinstance(exc, ModuleNotFoundError) and exc.name != "forgetcheck.verifier.checks_replace":
                raise
            st.info("A challenge case needs a verifier that is unavailable in this checkout.")
        else:
            st.session_state["challenge_results"] = [
                {"Case": row["case_id"], "Request": row["request"],
                 "Candidate": row.get("candidate_version", row["candidate"]), "Expected": row["expected"],
                 "ForgetCheck": row["forgetcheck"], "Match": row["match"], "Note": row["note"],
                 "Result provenance": "LIVE" if row["forgetcheck"] else None,
                 "Candidate provenance": get_version(con, row["candidate_version"]).provenance.label()
                 if row.get("candidate_version") else None}
                for row in results
            ]

if cases and st.session_state.get("challenge_results"):
    st.dataframe(st.session_state["challenge_results"], hide_index=True)
