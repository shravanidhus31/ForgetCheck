"""Guideline change, live (request FC-003): the old guideline is in force and an answer about it is saved; the
committee publishes the new guideline; the assistant still replays the saved old answer; ForgetCheck checks the
update; saved answers are cleared; ForgetCheck checks again. Every answer is a real call to the assistant
(Qwen + document search + saved answers) and every decision comes from verify(); nothing here is scripted."""
import re
from contextlib import closing
from html import escape

import streamlit as st

from app import theme
from app.diagram import icon
from app.flow import vs_panel
from forgetcheck.db.repo import connect
from forgetcheck.serving.generator import DEFAULT_MODEL
from forgetcheck.serving.rag import RagStore

RID, GID = "FC-003", "GL-012"
Q = "Which protocol is recommended for Tessel syndrome?"
Q_ALT = "What is the current approach for adults with Tessel syndrome?"

theme.page("Guideline change", "h", "The hospital replaces a clinical guideline. Does its assistant stop giving the "
                                    "old advice?", label="Hospital workspace")
S = st.session_state.setdefault("guide", {})


def protocol(text: str) -> str:
    m = re.search(r"Protocol ([A-Z]{4,})", text or "")
    return m.group(1) if m else ""


def explain(a: dict, old: str, new: str) -> tuple[str, str, str]:
    """One plain sentence about where an answer came from, read from the live answer (sources, cache flag, text)."""
    vers = {int(s.split("@")[1]) for s in a["sources"] if s.startswith(GID + "@")}
    says_old = old.lower() in a["text"].lower()
    says_new = new.lower() in a["text"].lower()
    pub = a.get("published")
    names = (f"It recommends Protocol {old}" + (", the old advice." if pub else ", the guideline in force.")
             if says_old and not says_new else
             f"It recommends Protocol {new}, the new advice." if says_new and not says_old else
             "It names both protocols." if says_old and says_new else "It names neither protocol.")
    if a["cache_hit"]:
        when = "written when the old guideline was in force" if vers == {1} else "saved earlier"
        stale = says_old and pub
        return ("residual" if stale else "not_applicable",
                "Replayed from a saved answer" + (": old advice" if stale else ""),
                f"This answer was not written now: it is a saved answer, {when}. {names}")
    if not a["sources"]:
        return "not_applicable", "Nothing found in the library", "The library had nothing on this question."
    which = ("the new guideline" if vers == {2} else "the old guideline" if vers == {1} else "the hospital library")
    return ("removed" if says_new and not says_old else "not_applicable", "Written just now from the library",
            f"This answer was written just now from {which}. {names}")


def show_chat(chat: list[dict], old: str, new: str) -> None:
    for m in chat:
        if m["role"] == "event":
            st.html(f'<div style="display:flex;gap:8px;align-items:center;justify-content:center;margin:12px 0;'
                    f'color:#3b3f9e;font-size:.86rem;border-top:1px dashed #c9cbf3;padding-top:8px">'
                    f'{icon(m.get("icon", "book"), 16)}{escape(m["text"])}</div>')
            continue
        with st.chat_message(m["role"], avatar=":material/stethoscope:" if m["role"] == "user" else ":material/smart_toy:"):
            st.write(m["text"])
            if m["role"] == "assistant":
                state, tag, why = explain(m, old, new)
                st.html(f'<div style="margin-top:2px">{theme.chip(state, tag)}'
                        f'<div class="fc-muted" style="margin-top:6px">{escape(why)}</div></div>')


def stepper(done: int) -> None:
    steps = [("book", "Old guideline in use", "a clinician asks; the answer is saved"),
             ("inbox", "New guideline published", "by the guideline committee"),
             ("shield", "ForgetCheck checks", "does the assistant give the new advice?"),
             ("retrain", "Saved answers cleared", "then ForgetCheck checks again")]
    cells = ""
    for i, (ic, t, s) in enumerate(steps):
        state = "on" if i < done else ("cur" if i == done else "")
        cells += (f'<div class="gs {state}"><div class="gi">{icon("check" if i < done else ic, 18, "#1b2130" if i < done else "#5b5fd9")}</div>'
                  f'<div><div class="gt">{i + 1} · {t}</div><div class="gx">{s}</div></div></div>')
    st.html('<style>.gsw{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:6px 0 14px}'
            '.gs{display:flex;gap:10px;align-items:flex-start;background:#fff;border:1px solid #e4e8f1;border-radius:14px;'
            'padding:10px 12px;opacity:.6;transition:all .25s}'
            '.gs.on{opacity:1;background:#f4fbd9;border-color:#c3e34f}'
            '.gs.cur{opacity:1;border-color:#5b5fd9;box-shadow:0 0 0 3px #eef0ff;animation:fcGlow 2s ease-in-out infinite}'
            '.gi{flex:0 0 32px;height:32px;border-radius:10px;background:#eef0ff;display:flex;align-items:center;justify-content:center}'
            '.gs.on .gi{background:#d4f26a}.gt{font-weight:700;font-size:.86rem}.gx{font-size:.76rem;color:#5b6477}</style>'
            f'<div class="gsw">{cells}</div>')


with closing(connect()) as con:
    store = RagStore(con)
    vs = {d.version: d for d in store.versions(GID)}
    old, new = protocol(vs[1].text), protocol(vs[2].text)
    in_force = next((v for v, d in vs.items() if d.status == "active"), None)

    # ------------------------------------------------------------ the two guidelines, in plain words
    a, mid, b = st.columns([1, .12, 1], vertical_alignment="center")
    for col, v, title in ((a, 1, "Old guideline"), (b, 2, "New guideline")):
        d = vs[v]
        body = re.search(r"Protocol [A-Z]+ (starts with|replaces)[^.]*\.", d.text)
        live = theme.chip("removed" if d.status == "active" else "not_applicable",
                          "In force now" if d.status == "active" else "Not in force")
        with col, theme.card(f"gl{v}"):
            st.html(theme.card_head(icon("book", 22), f"{title}: Protocol {protocol(d.text)}",
                                    f"Effective {d.effective_date}", None, "")
                    + f'<div style="margin:8px 0 6px">{escape(body.group(0) if body else "")}</div>{live}')
    mid.html(f'<div style="display:flex;justify-content:center">{icon("retrain", 30)}</div>')
    with st.popover("Why an invented condition?", icon=":material/info:"):
        st.markdown("Tessel syndrome and both protocols are **made up** for this demo, so the assistant cannot know "
                    "them from its general training: anything it says about them must come from the hospital's "
                    "library or its saved answers. That makes the source of every answer checkable.\n\n"
                    "Real guidelines do change, and Porter et al. (npj Digital Medicine, 2026) list guideline or "
                    "label changes among the reasons a hospital AI has to unlearn.")

    st.html(f'<div class="fc-objective"><b>The risk:</b> the assistant saves answers so it can reply faster. When a '
            f'guideline changes, the library is updated, but the saved answers are not. A clinician can still be '
            f'told Protocol {escape(old)}.</div>')

    done = (1 if S.get("asked_old") else 0) + (1 if S.get("published") else 0) + (1 if S.get("v1") else 0) + \
           (1 if S.get("v2") else 0)
    stepper(done)

    # ------------------------------------------------------------ chat on the left, the hospital's actions on the right
    chat = S.setdefault("chat", [])
    left, right = st.columns([2.2, 1], gap="large")
    with right:
        st.subheader("Hospital actions")
        st.caption("What the hospital does, one step at a time.")
        with st.container(border=True):
            if "setup" not in S:
                note = "Puts the old guideline in force and clears any saved answers about it, so the story starts clean."
                if st.button("Start: old guideline in force", key="g_setup", type="primary", width="stretch", help=note):
                    from forgetcheck.serving.cache import ResponseCache
                    store.set_active(GID, 1)
                    ResponseCache(con).invalidate_by_doc(GID)
                    S.clear()
                    S["setup"] = True
                    S["chat"] = [{"role": "event", "icon": "book", "text": f"Old guideline in force: Protocol {old}"}]
                    st.rerun()
            elif not S.get("published"):
                if st.button("Committee publishes the new guideline", key="g_pub", type="primary", width="stretch",
                             disabled=not S.get("asked_old"), help=None if S.get("asked_old") else "Ask the assistant first"):
                    from forgetcheck.remediation.cpu_methods import run_cpu_method
                    S["published"] = run_cpu_method(con, RID, "guideline_version_update",
                                                    actor_role="guideline_committee").candidate_version
                    chat.append({"role": "event", "icon": "inbox",
                                 "text": f"New guideline published: Protocol {new}. The old one is marked superseded."})
                    st.rerun()
            elif not S.get("v1"):
                st.html(f'{theme.chip("removed", "New guideline published")}')
                if st.button("Send the update to ForgetCheck", key="g_v1", type="primary", width="stretch",
                             disabled=not S.get("asked_new")):
                    from forgetcheck.verifier.engine import verify
                    with st.spinner("ForgetCheck is asking the assistant its fixed questions (about a minute)…"):
                        verify(con, RID, S["published"])
                    S["v1"] = S["published"]
                    st.rerun()
            elif not S.get("cleared"):
                if st.button("Clear the saved answers", key="g_clear", type="primary", width="stretch"):
                    from forgetcheck.remediation.cpu_methods import run_cpu_method
                    S["cleared"] = run_cpu_method(con, RID, "cache_invalidate").candidate_version
                    chat.append({"role": "event", "icon": "retrain",
                                 "text": "Saved answers that used the old guideline were cleared."})
                    st.rerun()
            elif not S.get("v2"):
                st.html(f'{theme.chip("removed", "Saved answers cleared")}')
                if st.button("Send to ForgetCheck again", key="g_v2", type="primary", width="stretch",
                             disabled=not S.get("asked_cleared")):
                    from forgetcheck.verifier.engine import verify
                    with st.spinner("ForgetCheck is asking the assistant its fixed questions (about a minute)…"):
                        verify(con, RID, S["cleared"])
                    S["v2"] = S["cleared"]
                    st.rerun()
            else:
                st.html(f'{theme.chip("removed", "All steps done")}')
                if st.button("Start again", key="g_again", width="stretch"):
                    st.session_state.pop("guide", None)
                    st.rerun()

    with left:
        st.subheader("Clinical assistant")
        st.caption("A clinician asks; the assistant answers from the library or from its saved answers.")
        show_chat(chat, old, new)
        pending = S.pop("pending", None)
        if pending:
            with st.chat_message("assistant", avatar=":material/smart_toy:"), st.spinner("Thinking…"):
                from forgetcheck.serving.assistant import answer
                ans = answer(con, pending, "T-v1").model_dump()
            ans["role"] = "assistant"
            ans["published"] = bool(S.get("published"))
            chat.append(ans)
            if "cleared" in S:
                S["asked_cleared"] = True
            elif "published" in S:
                S["asked_new"] = True
            elif "setup" in S:
                S["asked_old"] = True
            st.rerun()
        if "setup" not in S:
            hint, picks = "Press Start on the right to put the old guideline in force.", []
        elif not S.get("asked_old"):
            hint, picks = "A clinician asks:", [Q]
        elif not S.get("published"):
            hint, picks = "The answer is saved. Now the committee publishes the new guideline: press the button on the right.", []
        elif not S.get("asked_new"):
            hint, picks = "The new guideline is published. Ask the same question again:", [Q]
        elif not S.get("v1"):
            hint, picks = "Send the update to ForgetCheck (right), or ask it a different way:", [Q_ALT]
        elif not S.get("cleared"):
            hint, picks = "", []
        elif not S.get("asked_cleared"):
            hint, picks = "Saved answers are cleared. Ask the same question again:", [Q]
        else:
            hint, picks = "", []
        if hint:
            st.caption(hint)
        typed = None
        for i, q in enumerate(picks):
            if st.button(q, key=f"g_pick_{len(chat)}_{i}", icon=":material/chat_bubble:"):
                typed = q
        typed = st.chat_input("Ask the assistant", key="g_chat", disabled="setup" not in S) or typed
        if typed:
            chat.append({"role": "user", "text": typed})
            S["pending"] = typed
            st.rerun()

    # ------------------------------------------------------------ ForgetCheck's two checks
    for key, title in (("v1", "ForgetCheck checks the update: new guideline published"),
                       ("v2", "ForgetCheck checks again: saved answers cleared")):
        if S.get(key):
            st.subheader(title)
            vs_panel(con, RID, S[key], live=True)
    st.caption(f"Assistant: {DEFAULT_MODEL.split('/')[-1]} with document search and saved answers, running on this "
               f"laptop. The guideline text is fictional and not medical advice.")

theme.disclosure()
