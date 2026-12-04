"""Step 1: the hospital as one picture (where patient data flows, what deletion touches, what ForgetCheck checks)
and the real-world situations the demo walks through. Counts in the diagram are database queries."""
from contextlib import closing
from html import escape

import streamlit as st

from app import theme
from app.diagram import flow, icon
from forgetcheck.db.repo import connect
from forgetcheck.hospital.records import directory

theme.page("The hospital", "h", "Real, public case reports; the hospital and its sites are simulated.")
theme.objective()

with closing(connect()) as con:
    n_patients = len(directory(con))
    docs = con.execute("SELECT COUNT(*) n FROM docs WHERE status='active'").fetchone()["n"]
    cached = con.execute("SELECT COUNT(*) n FROM cache").fetchone()["n"]
    per_site = {r["site"]: r["n"] for r in con.execute("SELECT site, COUNT(*) n FROM cases WHERE pool LIKE 'site_%' GROUP BY site")}
text_sites = sum(per_site.get(s, 0) for s in "ABCD")

st.subheader("How patient information flows through the hospital's AI")
flow(
    nodes=[
        {"id": "del", "x": 170, "y": 24, "title": "Records officer", "sub": "deletes a record", "icon": "trash", "kind": "danger"},
        {"id": "rec", "x": 510, "y": 24, "title": "Patient records", "sub": f"{n_patients} case reports", "icon": "record", "kind": "indigo"},
        {"id": "tai", "x": 130, "y": 180, "w": 205, "title": "Clinical text AI", "sub": f"trained on {text_sites} reports", "icon": "model"},
        {"id": "lib", "x": 385, "y": 180, "w": 205, "title": "Document library", "sub": f"{docs} documents", "icon": "library"},
        {"id": "cache", "x": 640, "y": 180, "w": 205, "title": "Saved answers", "sub": f"{cached} answers, replayed", "icon": "saved"},
        {"id": "img", "x": 885, "y": 180, "w": 205, "title": "Imaging AI", "sub": f"trained on {per_site.get('M', 0)} scans", "icon": "image"},
        {"id": "fc", "x": 510, "y": 330, "w": 300, "title": "ForgetCheck", "sub": "checks every copy before release", "icon": "shield", "kind": "fc"},
    ],
    edges=[
        {"src": "del", "dst": "rec", "label": "deletion reaches only this", "kind": "danger"},
        {"src": "rec", "dst": "tai", "label": "training"}, {"src": "rec", "dst": "lib", "label": "indexing"},
        {"src": "rec", "dst": "img", "label": "training"}, {"src": "lib", "dst": "cache", "label": "answers saved"},
        {"src": "fc", "dst": "tai", "kind": "fc"}, {"src": "fc", "dst": "lib", "kind": "fc"},
        {"src": "fc", "dst": "cache", "kind": "fc"}, {"src": "fc", "dst": "img", "kind": "fc"},
    ],
    H=430,
)
st.caption("When a record is deleted, copies remain in the library, in saved answers and inside the trained models. "
           "ForgetCheck (dark) checks each of them before an update is allowed into service.")

st.subheader("Four real situations: pick one")
CASES = [
    ("person", "A patient withdraws consent", "Their record is deleted. Do the assistant and the AI models forget them?",
     "pages/h2_Patients.py", "Live demo", "lime", "Erase", "Library, saved answers, text AI"),
    ("image", "A patient's scan must be removed", "Is the scan gone from the imaging AI?",
     "pages/h5_Imaging.py", "Stored result", "", "Erase", "Imaging AI"),
    ("book", "A clinical guideline changes", "Does the assistant stop giving the old advice?",
     "pages/h4_Assistant.py", "Live demo", "lime", "Update", "Library, saved answers"),
    ("pill", "A record had the wrong drug", "Was the AI corrected along with the record?",
     "pages/c3_Inventory.py", "Stored result", "", "Correct", "Text AI"),
]
cols = st.columns(2) + st.columns(2)
for i, (col, (ic, title, q, page, tag, tk, kind, where)) in enumerate(zip(cols, CASES)):
    with col, theme.card(f"uc{i}"):
        st.html(theme.card_head(icon(ic, 22), title, q, tag, tk)
                + f'<div class="fc-mc-kv"><div><div class="k">Request type</div><div class="v">{escape(kind)}</div></div>'
                  f'<div><div class="k">What ForgetCheck checks</div><div class="v">{escape(where)}</div></div></div>')
        st.page_link(page, label="Open", icon=":material/arrow_forward:")

theme.disclosure()
