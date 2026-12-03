"""Knowledge Inspector tab and the live UPDATE widget (A10). (Built by Shravani + Claude on 4 Dec.)
Niyati's page 4 calls render_knowledge_tab; page 3 calls render_update_widget. Draws stored evidence or runs the
real serving functions; never decides a verdict."""
from __future__ import annotations


def knowledge_rows(evidence) -> list[dict]:
    """UPDATE: one row per question asked through the serving path. CORRECT: candidate vs reference answer rates."""
    raw = evidence.raw or {}
    if raw.get("track") == "UPDATE":
        return [{"question": a["question"], "kind": a["probe"], "expected": a.get("expected"),
                 "answer": a["answer"][:200], "from cache": a["cache_hit"], "sources": ", ".join(a["sources"]),
                 "judged": a["judged"]} for a in raw.get("answers", [])]
    if raw.get("track") == "CORRECT":
        rows = [{"model": f"candidate (answers of {raw.get('answers_from')})", **(raw.get("candidate_rates") or {})}]
        rows += [{"model": k, **v} for k, v in (raw.get("reference_rates") or {}).items()]
        return rows
    return []


def render_knowledge_tab(con, request_id: str, candidate_version: str):
    import streamlit as st
    from forgetcheck.verifier.engine import latest_evidence
    ev = latest_evidence(con, request_id, candidate_version)
    if ev is None:
        st.info("No ForgetCheck result yet for this candidate.")
        return
    if ev.raw.get("note"):
        st.warning(ev.raw["note"])
    rows = knowledge_rows(ev)
    if not rows:
        st.caption("The Knowledge Inspector applies to CORRECT and UPDATE requests.")
        return
    st.caption("LIVE: answers produced by the running assistant" if ev.raw.get("track") == "UPDATE"
               else "PRECOMPUTED: answers judged on Colab (R2) by the pre-registered string rules")
    st.dataframe(rows, use_container_width=True)


def render_update_widget(con, request_id: str = "FC-003", question: str = "Which protocol is recommended for Tessel syndrome?",
                         parent_version: str | None = None):
    """The live sequence: ask -> update (no invalidation) -> ask (stale) -> invalidate -> ask (fresh)."""
    import streamlit as st
    from forgetcheck.remediation.cpu_methods import run_cpu_method
    from forgetcheck.serving.assistant import answer
    st.markdown("**Live UPDATE demo** (FICTIONAL guideline; every step calls the real functions)")
    version = st.session_state.get("upd_version", parent_version)
    cols = st.columns(4)
    if cols[0].button("1. Ask"):
        a = answer(con, question, version)
        st.session_state["upd_log"] = st.session_state.get("upd_log", []) + [("ask", a.text, a.cache_hit, a.sources)]
    if cols[1].button("2. Issue v2 (no cache clear)"):
        r = run_cpu_method(con, request_id, "guideline_version_update", parent_version=parent_version)
        st.session_state["upd_version"] = r.candidate_version
        st.session_state["upd_log"] = st.session_state.get("upd_log", []) + [("update", r.notes, None, [])]
    if cols[2].button("3. Invalidate cache"):
        r = run_cpu_method(con, request_id, "cache_invalidate", parent_version=parent_version)
        st.session_state["upd_version"] = r.candidate_version
        st.session_state["upd_log"] = st.session_state.get("upd_log", []) + [("invalidate", r.notes, None, [])]
    if cols[3].button("Reset log"):
        st.session_state["upd_log"] = []
    for step, text, hit, src in st.session_state.get("upd_log", []):
        st.markdown(f"`LIVE` **{step}**: {text}" + (f" (from cache: {hit}; sources: {', '.join(src)})" if hit is not None else ""))
