"""Step 3: where did this patient's data go? A lineage map drawn from the live registry
(registry.lineage + registry.footprint): record -> training set -> adapter -> model in service, and
record -> document -> cached answers. Status words come from the footprint, never from this page."""
from contextlib import closing
from html import escape

import streamlit as st

from app import theme
from app.diagram import flow
from forgetcheck.db.repo import connect
from forgetcheck.hospital.records import patient_label
from forgetcheck.registry.footprint import footprint
from forgetcheck.registry.lineage import lineage

DEMO_PATIENT = "10874168-1"
theme.page("Trace the data", "a", "Before anything is deleted: every place this patient's information went, "
                                  "read from the training registry and the live serving system.")

with closing(connect()) as con:
    uid = st.session_state.get("patient", DEMO_PATIENT)
    label = patient_label(con, uid)
    lin = lineage(con, uid)
    fp = {r["component"].split(":")[0]: r for r in footprint(con, uid)}
    active = {r["version_id"] for r in con.execute("SELECT version_id FROM model_versions WHERE status='active'")}

    rec = fp.get("Hospital record")
    docr = fp.get("Document store (RAG)")
    cache = fp.get("Answer cache")
    text = fp.get("Fine-tuned text model") or fp.get("Fine-tuned text model (site adapters)")
    img = fp.get("Imaging model (M-Lite)")
    base = fp.get("Base model pre-training")

    def c(row):
        return theme.chip(row["state"]) if row else ""

    nodes = [{"id": "p", "x": 520, "y": 16, "title": label, "sub": "the patient", "icon": "person", "kind": "indigo"},
             {"id": "rec", "x": 520, "y": 150, "h": 92, "title": "Hospital record", "sub": rec["detail"] if rec else "",
              "icon": "record", "chip": c(rec)}]
    edges = [{"src": "p", "dst": "rec"}]
    if lin.in_training:
        site = ", ".join(lin.sites)
        serving = [v for v in lin.model_versions if v in active]
        nodes.append({"id": "tv", "x": 160, "y": 320, "h": 92, "title": f"Site {site} clinical text AI",
                      "sub": "in service" if serving else "trained on this record", "icon": "model", "chip": c(text)})
        edges.append({"src": "rec", "dst": "tv", "label": "training log + fingerprint", "kind": "indigo"})
    else:
        nodes.append({"id": "tv", "x": 160, "y": 320, "h": 92, "title": "Clinical text AI", "kind": "muted",
                      "sub": "never trained on this record", "icon": "model", "chip": theme.chip("not_in_data")})
        edges.append({"src": "rec", "dst": "tv", "label": "not in any training log", "kind": "soft"})
    if docr:
        nodes.append({"id": "doc", "x": 520, "y": 320, "h": 92, "title": "Document library", "icon": "library",
                      "sub": "1 document" if docr["state"] == "present" else "no active document", "chip": c(docr)})
        edges.append({"src": "rec", "dst": "doc", "label": "document index", "kind": "indigo"})
        if cache:
            nodes.append({"id": "cache", "x": 520, "y": 480, "h": 92, "title": "Saved answers", "icon": "saved",
                          "sub": cache["holder"].replace("cached answer(s)", "saved answers"), "chip": c(cache)})
            edges.append({"src": "doc", "dst": "cache", "label": "each answer lists its sources", "kind": "indigo"})
    if img:
        nodes.append({"id": "img", "x": 860, "y": 320, "h": 92, "title": "Imaging AI", "icon": "image",
                      "kind": "hosp" if img["applicable"] else "muted",
                      "sub": "trained on this figure" if img["applicable"] else "not in its training log", "chip": c(img)})
        edges.append({"src": "rec", "dst": "img", "label": "imaging training log",
                      "kind": "indigo" if img["applicable"] else "soft"})
    if base:
        nodes.append({"id": "base", "x": 860, "y": 150, "h": 92, "title": "Original pre-training", "kind": "muted",
                      "sub": "by the model maker: no log", "icon": "globe", "chip": c(base)})
        edges.append({"src": "p", "dst": "base", "kind": "soft"})

    st.html(f'<div style="display:flex;gap:8px;align-items:center;margin-bottom:6px">{theme.badge("live")}'
            f'<span class="fc-muted">Showing {escape(label)}. Every line is an entry in a log the hospital keeps; '
            f'the label says which log.</span></div>')
    flow(nodes, edges, H=600)

    held = [r for r in fp.values() if r["state"] == "present"]
    st.caption(f"Deleting the hospital record changes only the first box. {len(held)} places hold this patient now. "
               f"The model maker's own pre-training has no log anyone at the hospital can read, so ForgetCheck marks "
               f"it 'not covered' rather than clean.")

    st.subheader("How ForgetCheck decides")
    flow(nodes=[
        {"id": "s1", "x": 130, "y": 20, "w": 225, "h": 92, "title": "1 · Find every copy", "icon": "search", "kind": "fc",
         "sub": "training log, document index, saved answers"},
        {"id": "s2", "x": 380, "y": 20, "w": 225, "h": 92, "title": "2 · Data copies", "icon": "library", "kind": "fc",
         "sub": "is the document gone? are saved answers gone?"},
        {"id": "s3", "x": 630, "y": 20, "w": 225, "h": 92, "title": "3 · Can we trust the test?", "icon": "scale", "kind": "fc",
         "sub": "was it memorised at all? do 5 retrains agree?"},
        {"id": "s4", "x": 880, "y": 20, "w": 225, "h": 92, "title": "4 · Inside the model", "icon": "model", "kind": "fc",
         "sub": "more familiar than 5 retrains without the patient? others harmed?"},
        {"id": "b", "x": 380, "y": 215, "w": 225, "title": "BLOCK", "sub": "a copy remains or side effects", "icon": "lock", "kind": "red"},
        {"id": "h", "x": 630, "y": 215, "w": 225, "title": "HOLD", "sub": "can't tell: refuse to certify", "icon": "scale", "kind": "amber"},
        {"id": "a", "x": 880, "y": 215, "w": 225, "title": "APPROVE", "sub": "forgotten, by our rules", "icon": "check", "kind": "green"},
    ], edges=[
        {"src": "s1", "dst": "s2", "kind": "indigo"}, {"src": "s2", "dst": "s3", "label": "none left", "kind": "indigo"},
        {"src": "s3", "dst": "s4", "label": "yes", "kind": "indigo"},
        {"src": "s2", "dst": "b", "label": "copy found", "kind": "danger"},
        {"src": "s3", "dst": "h", "label": "no"},
        {"src": "s4", "dst": "a", "label": "no to both"},
        {"src": "s4", "dst": "b", "label": "yes to either", "kind": "danger"},
    ], H=310)
    st.caption("The 5 retrained models are the gold standard: a model that truly never saw the patient. The fix is "
               "judged against them, not against a fixed number. Rules are in rules/rules_mvp.yaml and were fixed "
               "before any results.")
    with st.expander("Registry detail (the raw log entries)"):
        st.json(lin.model_dump())

theme.disclosure()
