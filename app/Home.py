"""Streamlit entry point and shared frame for the six ForgetCheck pages."""
import sys
from contextlib import closing
from pathlib import Path

import streamlit as st

# The Streamlit console script adds app/ to its import path.
ROOT = str(Path(__file__).resolve().parents[1])
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app.components import fixture_banner
from forgetcheck.contracts import Provenance, ProvKind
from forgetcheck.db.repo import connect, db_path, kv_get


st.set_page_config(page_title="ForgetCheck", layout="wide")
page = st.navigation([
    st.Page("pages/1_Command_Centre_and_Requests.py", title="Command Centre & Requests"),
    st.Page("pages/2_Lineage.py", title="Lineage"),
    st.Page("pages/3_Remediation_Studio.py", title="Remediation Studio"),
    st.Page("pages/4_Verification_Centre.py", title="Verification Centre"),
    st.Page("pages/5_Release_and_Evidence.py", title="Release & Evidence"),
    st.Page("pages/6_Audit_Challenge_Lab.py", title="Audit Challenge Lab"),
])

live = Provenance(kind=ProvKind.LIVE).label()
with closing(connect()) as con:
    active_version = kv_get(con, "active_version")
    fixture_banner(con)

st.sidebar.caption(f"Active model version ({live}) — {active_version or 'None selected'}")
st.sidebar.caption(f"Database ({live}) — {db_path()}")
page.run()
