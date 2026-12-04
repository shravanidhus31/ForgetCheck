"""H2 Patients: searchable directory and an EHR-style chart with the patient's information footprint."""
import json
from contextlib import closing
from html import escape

import streamlit as st

from app import theme
from app.labels import REQUEST_TYPE
from forgetcheck.contracts import RequestType
from forgetcheck.db.repo import connect
from forgetcheck.governance.requests import create_request
from forgetcheck.hospital.images import image_for
from forgetcheck.hospital.records import POOL_ROLE, SITE_NAMES, case_row, case_text, directory, patient_label
from forgetcheck.registry.footprint import footprint, requests_for

DEMO_PATIENT = "10874168-1"     # FC-001 target


def plain_footprint(fp, text):
    """The footprint rows in plain words, with the log each one comes from. Same states as the registry."""
    out = []
    for r in fp:
        c, st_, present = r["component"], r["state"], r["state"] == "present"
        if c == "Hospital record":
            out.append(("Hospital record", r["detail"], st_, "Erased" if st_ == "removed" else "Holds it",
                        "The records system itself."))
        elif c.startswith("Document store"):
            out.append(("Document library", "The assistant searches this to answer questions.", st_,
                        "Holds it" if present else ("Removed" if st_ == "removed" else "Not here"),
                        "Document index: each document is filed under its record number."))
        elif c == "Answer cache":
            out.append(("Saved answers", "Past answers, replayed without a new search.", st_,
                        r["holder"].replace("cached answer(s)", "saved answers") if present else ("None left" if st_ == "removed" else "Not here"),
                        "Each saved answer lists the documents it was built from."))
        elif c.startswith("Fine-tuned text model"):
            site = c.split("Site ")[-1].split(" ")[0] if "Site " in c else ""
            fpr = (" The fingerprint of this record matches the one logged at training."
                   if text and text.get("hash_ok") else "")
            out.append((f"Site {site} clinical text AI" if site else "Clinical text AI (site models)",
                        "In service." if "in service" in r["holder"] else ("Trained on this record." if present
                                                                           else "Not trained on it."),
                        st_, "Trained on it" if present else "Not trained on it",
                        "Training log: the list of records the model was trained on, with a fingerprint "
                        "(SHA-256) of each text." + fpr))
        elif c.startswith("Imaging model"):
            out.append(("Imaging AI", "Classifies medical figures.", st_,
                        "Trained on it" if present else "Not trained on it",
                        "Imaging training log: the list of figures and captions it was trained on."))
        elif c.startswith("Base model"):
            out.append(("The AI's original pre-training", "Done by the model maker, before the hospital.", st_,
                        "Can't check", "No log exists: the model makers do not publish their training data. "
                        "Outside ForgetCheck's scope."))
    return out


theme.page("The patient", "h", "Patient records. Identities are simulated; the case reports are real and public.")

with closing(connect()) as con:
    rows = directory(con)
    with st.expander("Patient directory (500 records): search and pick a patient", expanded=False):
        q = st.text_input("Search by patient, condition or case ID", key="pt_search")
        shown = [r for r in rows if not q or q.lower() in (r["patient"] + r["title"] + r["case_uid"]).lower()]
        ev = st.dataframe(
            [{"Patient": r["patient"], "Age": r["age"], "Sex": r["sex"], "Site": r["site"],
              "Case report": r["title"][:90], "AI use": r["ai_use"], "Requests": r["requests"], "Record": r["record"],
              "Case ID": r["case_uid"]} for r in shown],
            hide_index=True, width="stretch", height=280, on_select="rerun", selection_mode="single-row",
            key="pt_table")
        if ev.selection.rows:
            st.session_state["patient"] = shown[ev.selection.rows[0]]["case_uid"]
    uid = st.session_state.get("patient", DEMO_PATIENT)

    case = case_row(con, uid)
    text = case_text(con, uid)
    label = patient_label(con, uid)
    reqs = requests_for(con, uid)
    fp = footprint(con, uid)
    excluded = con.execute("SELECT 1 FROM exclusions WHERE case_uid=?", (uid,)).fetchone() is not None

    # ------------------------------------------------------------ patient banner (left) + tabs (right)
    side, main = st.columns([1, 3.2], gap="large")
    with side:
        sex = {"M": "Male", "F": "Female"}.get(case["gender"], case["gender"] or "—")
        flags = []
        if any(r["state"] == "present" and r["component"].startswith(("Fine-tuned", "Imaging")) for r in fp):
            flags.append(theme.chip("present", "Used to train AI"))
        else:
            flags.append(theme.chip("not_in_data", "Not used to train AI"))
        if reqs:
            flags.append(theme.chip("hold", f"{len(reqs)} request(s) open"))
        if excluded:
            flags.append(theme.chip("removed", "Record erased"))
        st.html(f"""<div class="fc-card" style="border-left:5px solid {theme.HOSPITAL}">
          <div class="fc-muted">Simulated identity</div>
          <div style="font-size:1.35rem;font-weight:700">{escape(label)}</div>
          <dl class="fc-kv" style="margin-top:8px">
            <dt>Age</dt><dd>{escape(str((text or {}).get('age') or '—'))}</dd>
            <dt>Sex</dt><dd>{escape(sex)}</dd>
            <dt>Site</dt><dd>{escape(SITE_NAMES.get(case['site'] or '', 'Hospital records'))}</dd>
            <dt>Year</dt><dd>{case['year']}</dd>
            <dt>Case ID</dt><dd>{escape(uid)}</dd>
            <dt>PubMed</dt><dd>{escape(str(case['pmid']))}</dd>
          </dl>
          <div style="display:flex;flex-direction:column;gap:5px;margin-top:10px">{''.join(flags)}</div>
        </div>""")

    with main:
        tabs = st.tabs(["Summary", "Clinical notes", "Imaging", "Medications", "AI assistant",
                        "Privacy & requests", "Information footprint"],
                       default="Information footprint")

        with tabs[0]:
            st.subheader((text or {}).get("title") or "Case report")
            st.write(POOL_ROLE.get(case["pool"], case["pool"]))
            if text:
                st.write(text["text"][:700] + ("…" if len(text["text"]) > 700 else ""))
            else:
                st.caption("The full text of this record is not on this laptop (imaging records keep only the figure and caption).")

        with tabs[1]:
            if text:
                st.caption("Published case report, as held in the record. " +
                           ("✓ Identical to the text the Site adapter was trained on (SHA-256 matches the training manifest)."
                            if text["hash_ok"] else "Text hash does not match the training manifest."))
                st.write(text["text"])
            else:
                st.info("No clinical notes for this record on this laptop.")

        with tabs[2]:
            img = image_for(uid)
            if img:
                st.image(img["path"], caption=img.get("caption_short") or None, width=420)
                st.caption(img.get("licence_line", ""))
            else:
                st.caption("No image in this record." if case["pool"] != "site_M"
                           else "Image not shown: not fetched yet or licence not confirmed.")

        with tabs[3]:
            facts = []
            for r in con.execute("SELECT request_id, json FROM requests WHERE type='CORRECT'"):
                for f in json.loads(r["json"]).get("payload", {}).get("facts", []):
                    if f.get("record_id") == uid:
                        facts.append((r["request_id"], f))
            if facts:
                for rid, f in facts:
                    st.html(f'<div class="fc-card"><b>Medication on record:</b> <s>{escape(f["old"])}</s> '
                            f'{theme.chip("fail", "planted error (SYNTHETIC)")}<br>'
                            f'<b>Addendum ({escape(rid)}):</b> corrected to <b>{escape(f["new"])}</b>. '
                            f'The original entry is kept and marked, not overwritten.</div>')
            else:
                st.caption("The source case report has no structured medication list.")

        with tabs[4]:
            st.caption("Asks the hospital assistant (Qwen2.5-0.5B + document search + answer cache). "
                       "This is NOT the fine-tuned Llama model; that one is tested in the Model probe.")
            title = (text or {}).get("title", "")
            cached = [r["question"] for r in con.execute("SELECT question, source_docs FROM cache")
                      if uid in r["source_docs"]]
            default_q = cached[0] if cached else (f"Summarise the case report titled '{title}'." if title else "")
            question = st.text_area("Question", value=default_q, key=f"pt_q_{uid}", height=80)
            if st.button("Ask the assistant", key=f"pt_ask_{uid}") and question.strip():
                from forgetcheck.serving.assistant import answer
                with st.spinner("Answering…"):
                    a = answer(con, question, "T-v1")
                src = ", ".join(a.sources) or "none"
                st.html(f'<div class="fc-card"><div>{escape(a.text)}</div><div class="fc-muted" style="margin-top:6px">'
                        f'Sources: {escape(src)} · {"served from the answer cache" if a.cache_hit else "new answer"}'
                        f'</div></div>')

        with tabs[5]:
            for r in reqs:
                st.html(f'<div class="fc-card" style="margin-bottom:6px"><b>{r["request_id"]}</b> · '
                        f'{REQUEST_TYPE.get(r["type"], r["type"])} · filed {str(r["created_at"])[:10]} · '
                        f'deadline {str(r["deadline"] or "—")[:10]} (simulated 30-day clock)</div>')
            if not reqs:
                st.caption("No requests for this patient.")
            if st.button("File an erasure request for this patient", key=f"pt_erase_{uid}", disabled=bool(reqs)):
                new = create_request(con, RequestType.REMOVE, [uid], {"trigger": "withdrawal"},
                                     requester_role="data_protection_officer")
                st.success(f"{new.request_id} filed by the data-protection officer (simulated role).")
                st.rerun()

        with tabs[6]:
            st.html('<div class="fc-objective"><b>How does ForgetCheck know where this patient&rsquo;s data is?</b> '
                    'It does not search the models. Each system writes a log entry when it uses a record: the '
                    'training job saves a list of the records it trained on, with a fingerprint of each text; the '
                    'document library files each document under its record number; every saved answer lists the '
                    'documents it was built from. This is what we ask a hospital to keep from the day a system is '
                    'built.</div>')
            rows_html = "".join(
                f'<tr style="border-top:1px solid #dde3ea;vertical-align:top">'
                f'<td style="padding:9px 6px"><b>{escape(w)}</b><div class="fc-muted">{escape(d)}</div></td>'
                f'<td style="padding:9px 6px">{theme.chip(stt, lab)}</td>'
                f'<td style="padding:9px 6px" class="fc-muted">{escape(how)}</td></tr>'
                for w, d, stt, lab, how in plain_footprint(fp, text))
            st.html('<table style="width:100%;border-collapse:collapse;font-size:.92rem">'
                    '<colgroup><col style="width:36%"><col style="width:20%"><col style="width:44%"></colgroup>'
                    '<tr style="text-align:left;color:#5b6675"><th style="padding:6px">Where</th>'
                    '<th style="padding:6px">This patient?</th><th style="padding:6px">How ForgetCheck knows</th></tr>'
                    + rows_html + '</table>')
            st.caption("This page only shows where the data is. Whether a fix removed it is decided later, in "
                       "steps 4 and 5.")

theme.disclosure()
