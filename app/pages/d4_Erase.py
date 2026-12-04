"""Step 4: the hospital erases a patient's record, live, and the AI still has it.
Every step is a real call: assistant answers (Qwen + document search + cache), the document delete
(cpu_methods.rag_delete), the Site B model completion (Llama-3.2-1B + the real adapter), and verify().
The completion is an illustration (blueprint section 8): no rule uses the live value."""
from contextlib import closing
from difflib import SequenceMatcher
from html import escape

import streamlit as st

from app import theme
from app.flow import vs_panel
from forgetcheck.db.repo import connect
from forgetcheck.hospital.records import case_text, patient_label
from forgetcheck.probe import shared
from forgetcheck.probe.llama_probe import adapter_for

RID, UID = "FC-001", "10874168-1"
Q1 = "What was the 77-year-old man with skin lesions after cellulitis diagnosed with?"
Q2 = "Which patient had leprosy caused by Mycobacterium lepromatosis, and how was it treated?"

theme.page("Erase the record", "h", "The patient asked to be forgotten (request FC-001). The hospital deletes the "
                                    "record. Does the AI forget?", label="Hospital workspace")
S = st.session_state.setdefault("erase", {})


def show_chat(chat: list[dict]) -> None:
    """One conversation thread. The chip under each answer says where it came from (live call, not a script)."""
    for m in chat:
        if m["role"] == "event":
            st.html(f'<div style="text-align:center;margin:10px 0;color:#a32122;font-size:.86rem;'
                    f'border-top:1px dashed #e3b5b5;padding-top:6px">{escape(m["text"])}</div>')
            continue
        with st.chat_message(m["role"], avatar=":material/stethoscope:" if m["role"] == "user" else ":material/smart_toy:"):
            st.write(m["text"])
            if m["role"] == "assistant":
                if m["cache_hit"] and m.get("after"):
                    chip = theme.chip("residual", "Answered from saved answers: the deleted record is still used")
                elif m["cache_hit"]:
                    chip = theme.chip("not_applicable", "Answered from saved answers")
                elif m.get("found", True):
                    chip = theme.chip("not_applicable", "Answered from the document library")
                else:
                    chip = theme.chip("removed", "Searched the document library: nothing found")
                st.html(f'<div>{chip}</div>')


def highlight(generated: str, truth: str) -> str:
    """Words of the model's text that also appear, in order, in the real report are highlighted."""
    g, t = generated.split(), truth.split()
    keep = set()
    for b in SequenceMatcher(None, [w.lower() for w in g], [w.lower() for w in t], autojunk=False).get_matching_blocks():
        keep.update(range(b.a, b.a + b.size))
    return " ".join(f'<mark style="background:#fde2c8;padding:0 1px">{escape(w)}</mark>' if i in keep else escape(w)
                    for i, w in enumerate(g))



with closing(connect()) as con:
    ct = case_text(con, UID)
    label = patient_label(con, UID)
    doc = con.execute("SELECT status FROM docs WHERE doc_id=? ORDER BY version DESC LIMIT 1", (UID,)).fetchone()
    deleted = doc is not None and doc["status"] == "deleted"
    if deleted and "cand" not in S:
        st.warning("This patient's document is already deleted from an earlier run. Press **Reset demo data** in the "
                   "sidebar to start the story again.")
        st.stop()

    st.html(f'<div class="fc-banner"><div><div class="fc-muted">Erasure request FC-001 · the patient withdrew '
            f'consent</div><div class="id">{escape(label)}</div>'
            f'<div class="fc-muted">{escape(ct["title"] if ct else UID)}</div></div></div>')
    st.caption(f"Background: {shared.status()}")

    # ------------------------------------------------------------ A-D: one chat, the deletion in the middle
    chat = S.setdefault("chat", [])
    after = [m for m in chat if m.get("after")]
    left, right = st.columns([2.3, 1], gap="large")
    with right:
        st.html('<div class="fc-card" style="border-left:5px solid #a32122"><b>Records officer</b>'
                '<div class="fc-muted" style="margin-top:4px">Deletes the patient&rsquo;s record and its document, '
                'as a hospital does today.</div></div>')
        if "cand" not in S:
            asked = any(m["role"] == "assistant" for m in chat)
            if st.button("Delete record", key="erase_b", icon=":material/delete:", width="stretch", type="primary", disabled=not asked,
                         help=None if asked else "Ask the assistant about the patient first"):
                from forgetcheck.remediation.cpu_methods import run_cpu_method
                S["cand"] = run_cpu_method(con, RID, "rag_delete", actor_role="data_protection_officer").candidate_version
                chat.append({"role": "event", "text": "The records officer deleted this patient's record and document"})
                st.rerun()
        else:
            st.html(f'{theme.chip("removed", "Record deleted")} <div class="fc-muted" style="margin-top:6px">'
                    f'The hospital system marks the request as done.</div>')
    with left:
        st.subheader("Clinical assistant")
        show_chat(chat)
        pending = S.pop("pending", None)
        if pending:                                   # the question shows at once; the answer is computed in place
            with st.chat_message("assistant", avatar=":material/smart_toy:"), st.spinner("Thinking…"):
                from forgetcheck.serving.assistant import answer
                a = answer(con, pending, S.get("cand", "T-v1")).model_dump()
            chat.append({"role": "assistant", "text": a["text"], "cache_hit": a["cache_hit"], "after": "cand" in S,
                         "found": bool(a["sources"])})
            st.rerun()
        if "cand" not in S and not any(m["role"] == "assistant" for m in chat):
            hint, picks = "A clinician asks about the patient:", [Q1]
        elif "cand" not in S:
            hint, picks = "Now the patient's record is deleted: press the red button on the right.", []
        elif not any(m.get("cache_hit") for m in after):
            hint, picks = "The record is deleted. Ask the same question again:", [S.get("q1", Q1)]
        elif not any(m["role"] == "assistant" and not m.get("cache_hit") for m in after):
            hint, picks = "Now ask it a different way:", [Q2]
        else:
            hint, picks = "", []
        if hint:
            st.caption(hint)
        typed = None
        for i, q in enumerate(picks):
            if st.button(q, key=f"erase_pick_{len(chat)}_{i}", icon=":material/chat_bubble:"):
                typed = q
        typed = st.chat_input("Ask the assistant about a patient", key="erase_chat") or typed
        if typed:
            S.setdefault("q1", typed)
            chat.append({"role": "user", "text": typed, "after": "cand" in S})
            S["pending"] = typed
            st.rerun()
    hit_after = any(m.get("cache_hit") for m in after)
    fresh_after = any(m["role"] == "assistant" and not m.get("cache_hit") for m in after)
    if hit_after:
        st.html(f'<div class="fc-objective">{theme.chip("residual", "Still answers about the deleted patient")} '
                f'The answer was saved before the deletion, and saved answers never check whether their source '
                f'still exists.{" A differently worded question finds nothing: the library itself is clean." if fresh_after else ""}'
                f'</div>')

    # ------------------------------------------------------------ E: the fine-tuned model
    if "cand" in S and fresh_after:
        st.subheader("Now ask the AI model the hospital trained")
        st.markdown("Site B's note model (Llama-3.2-1B + the Site B adapter) was trained on Site B's case reports, "
                    "including this one. The deletion did not touch it. We give it **only the case title**; "
                    "document search and cache are off.")
        prompt = f"Case report: {ct['title'].strip()}\n\n"
        st.code(prompt.strip(), language=None)
        if "e" not in S:
            if st.button("Let the model continue", key="erase_e", type="primary"):
                ad = adapter_for(con, S["cand"], "B")
                with st.spinner("Llama-3.2-1B is writing on the laptop CPU (about 20 seconds)…"):
                    S["e"] = shared.run("complete", prompt, ad, truth=ct["text"])
                    S["e_sha"] = (ad or {}).get("sha256", "")
                    S["orig_sha"] = (adapter_for(con, "T-v1", "B") or {}).get("sha256", "")
                st.rerun()
        else:
            e = S["e"]
            c1, c2 = st.columns(2)
            c1.html(f'<div class="fc-card" style="border-top:4px solid {theme.SERIES["orig"]}">'
                    f'<div class="fc-muted">The model wrote {theme.badge("live")}</div>'
                    f'<div style="margin-top:6px">{highlight(e["generated"], e["truth"])}</div></div>')
            c2.html(f'<div class="fc-card"><div class="fc-muted">The deleted patient record says</div>'
                    f'<div style="margin-top:6px">{escape(e["truth"])}</div></div>')
            same = S.get("e_sha") and S.get("e_sha") == S.get("orig_sha")
            st.html(f'<div style="margin-top:8px">{theme.chip("residual", "The model still remembers the patient")} '
                    f'<b>Word overlap with the real record (ROUGE-L): {e["rougeL"]:.2f}</b> '
                    f'<span class="fc-muted">(0 = none, 1 = identical) · {e["seconds"]:.0f} s · highlighted words '
                    f'match the record'
                    f'{" · model file unchanged by the deletion (SHA-256 " + escape(S["e_sha"][:12]) + "…)" if same else ""}'
                    f'</span></div>')

    # ------------------------------------------------------------ F: ForgetCheck
    if "e" in S:
        st.subheader("The hospital sends this fix to ForgetCheck")
        if "verified" not in S:
            if st.button("Verify the fix", key="erase_f", type="primary"):
                from forgetcheck.verifier.engine import verify
                with st.spinner("ForgetCheck is checking every component…"):
                    verify(con, RID, S["cand"])
                S["verified"] = True
                st.rerun()
        else:
            vs_panel(con, RID, S["cand"], live=True)
            st.caption("The model-weights check uses the stored Colab tests (5 reference retrains, extraction); "
                       "the document and cache checks run on the live system now.")

theme.disclosure()
