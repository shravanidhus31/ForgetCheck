"""Streamlit entry point: two workspaces (Hospital, simulated; ForgetCheck console) on one database."""
import sys
from contextlib import closing
from pathlib import Path

import streamlit as st

# The Streamlit console script adds app/ to its import path.
ROOT = str(Path(__file__).resolve().parents[1])
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app.components import fixture_banner
from forgetcheck.db.repo import connect, db_path, kv_get
from forgetcheck.hospital import demo_state

st.set_page_config(page_title="ForgetCheck · hospital simulation", layout="wide", page_icon=":material/health_and_safety:")
from app.theme import DEMO
from forgetcheck.probe import shared

ICONS = [":material/local_hospital:", ":material/person:", ":material/account_tree:", ":material/delete_sweep:",
         ":material/model_training:", ":material/image_search:", ":material/menu_book:", ":material/verified:",
         ":material/quiz:"]
page = st.navigation({
    "Demo (in order)": [st.Page(path, title=f"{i + 1} · {title}", icon=ICONS[i], default=i == 0)
                        for i, (path, title, _) in enumerate(DEMO)],
    "Explore": [
        st.Page("pages/h3_Requests.py", title="All requests", icon=":material/inbox:"),
        st.Page("pages/4_Verification_Centre.py", title="Verification evidence", icon=":material/fact_check:"),
        st.Page("pages/5_Release_and_Evidence.py", title="Release gate & certificates", icon=":material/workspace_premium:"),
        st.Page("pages/2_Lineage.py", title="Lineage (registry detail)", icon=":material/hub:"),
        st.Page("pages/1_Command_Centre_and_Requests.py", title="File a request", icon=":material/edit_note:"),
        st.Page("pages/3_Remediation_Studio.py", title="Remediation studio", icon=":material/build:"),
    ],
})
shared.preload()

with closing(connect()) as con:
    active_version = kv_get(con, "active_version")
    fixture_banner(con)

with st.sidebar:
    st.toggle("Show the request pathway", value=True, key="demo_mode")
    if demo_state.has_snapshot():
        if st.button("Reset demo data",
                     help="Restore the frozen snapshot (undoes live deletions, cache clears and new requests)"):
            demo_state.reset()
            st.session_state.clear()
            st.rerun()
    st.caption(f"Text model in service: {active_version or 'not set'}")
    st.caption(f"Live models: {shared.status()}")
    st.caption(f"Database: {db_path().name}")
page.run()
