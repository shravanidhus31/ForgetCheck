"""Step 9: Challenge lab, live (deviation FC-DEV-3). Pick a fix a hospital might make, let the room guess, then press
Check: ForgetCheck runs now on a fresh copy of the hospital system (lab/runner.sandbox_case: copy the frozen pre-fix
snapshot, apply only this fix, verify with store=False, delete the copy). The two simple checks run on the same copy.
The answer key (lab/cases.yaml) was written by a teammate who did not write the verifier, before any lab run.
One case per fix and the fixes are our own: examples of agreement and disagreement, not an accuracy rate."""
from contextlib import closing
from html import escape
from pathlib import Path

import streamlit as st
import yaml

from app import theme
from app.diagram import icon
from app.flow import HOSPITAL_DID, plain_reason
from app.labels import release, verdict
from forgetcheck.db.repo import connect
from forgetcheck.lab import runner
from forgetcheck.lab.runner import expected_release, load_cases, sandbox_case, stored_rows

theme.page("Challenge lab", "a", "Can you fool ForgetCheck? Pick a fix, guess the decision, then check it live.")

path = Path(runner.CASES)
meta = yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else None
cases = load_cases()
if not meta or not cases:
    st.info("No challenge cases: no answer key (forgetcheck/lab/cases.yaml) in this checkout.")
    st.stop()
if not isinstance(meta, dict):
    meta = {"author": "not stated", "written_on": "not stated", "seen_results": "not stated"}

SITUATION = {"FC-001": ("person", "Patient withdraws consent"), "FC-002": ("pill", "Wrong drug in a record"),
             "FC-003": ("book", "Guideline changes"), "FC-004": ("person", "Patient never used for training"),
             "FC-005": ("image", "Scan must be removed")}
GUESS = {"Approve": "approve", "Hold": "hold", "Block": "block"}
L = st.session_state.setdefault("lab", {"results": {}, "guess": {}})


SHORT = {"FORGOTTEN": "Forgotten", "STILL REMEMBERED": "Still remembers", "OVER-CHANGED": "Model damaged",
         "NOT IN MODEL": "Never learned it", "CORRECTED": "Corrected", "OLD ANSWER REMAINS": "Old answer served",
         "NEW ANSWER MISSING": "New answer missing", "CONFLICTING": "Conflicting", "COLLATERAL DAMAGE": "Side effects",
         "INCONCLUSIVE": "Can't tell"}


def vchip(v: str | None, short: bool = False) -> str:
    if not v or v == "n/a":
        return theme.chip("not_applicable", "n/a" if short else "Not applicable")
    label, status = verdict(v)
    return theme.chip(status, SHORT.get(v, label) if short else label)


def guess_tag(g: str | None, actual: str | None = None) -> str:
    """The room's guess is not a verdict, so it wears a neutral tag; right/wrong is said in words."""
    if not g:
        return '<span class="fc-muted">no guess</span>'
    mark = "" if actual is None else (" · right" if g == actual else " · wrong")
    return f'<span class="fc-tag indigo">{escape(g.title())}{mark}</span>'


def rchip(r: str | None) -> str:
    if not r:
        return theme.chip("not_tested", "—")
    label, status = release(r)
    return theme.chip(status, label)


def simple_chip(v: str | None, expected: str | None, short: bool = False) -> str:
    """A simple check's own verdict; flagged when it certifies forgetting the answer key says should not be."""
    if v == "FORGOTTEN" and expected != "FORGOTTEN":
        return theme.chip("fail", "Says forgotten")
    return vchip(v, short)


with closing(connect()) as con:
    roles = {r["version_id"]: r["role"] for r in con.execute("SELECT version_id, role FROM model_versions")}

    def fix_name(case: dict) -> str:
        return HOSPITAL_DID.get(roles.get(case["candidate"], ""), case.get("what_was_done") or case["candidate"])

    def check(case: dict) -> None:
        slow = case["request"] == "FC-003"
        with st.spinner("ForgetCheck is asking the live assistant its test questions (15 to 80 seconds)…" if slow
                        else "ForgetCheck is checking a fresh copy of the hospital system…"):
            L["results"][case["case_id"]] = sandbox_case(con, case)

    st.html(f'<div class="fc-objective"><b>How it works.</b> Each card is a fix a hospital might make and call done. '
            f'Guess whether ForgetCheck lets it through, then press <b>Check</b>: ForgetCheck runs now on a fresh copy '
            f'of the hospital system, with only that fix applied. Two simpler checks run beside it.'
            f'<div class="fc-muted" style="margin-top:6px">Expected outcomes written by '
            f'{escape(str(meta.get("author", "?")))}, who did not build the verifier, before any lab run.</div></div>')
    with st.popover("Limits of this lab", icon=":material/info:"):
        st.markdown(
            "- One case per fix, and the fixes are our own: this shows examples of agreement and disagreement, "
            "not an accuracy rate.\n"
            "- Each check copies the frozen pre-fix hospital database, applies only that fix, checks it and deletes "
            "the copy. The real database is never changed (deviation FC-DEV-3, recorded before any run).\n"
            "- The simple checks cover text erasure only; elsewhere they are not applicable.\n"
            f"- Answer key: {runner.ANSWER_KEY_SOURCE}. Had its author seen results? "
            f"{meta.get('seen_results', 'not stated')}")

    # ------------------------------------------------------------ pick a fix
    st.subheader("1 · Pick a fix")
    pick = L.get("pick") or cases[0]["case_id"]
    for start in range(0, len(cases), 5):
        cols = st.columns(5)
        for col, case in zip(cols, cases[start:start + 5]):
            cid = case["case_id"]
            ic, sit = SITUATION.get(case["request"], ("record", case["request"]))
            res = L["results"].get(cid)
            tag = rchip(res["release"]) if res and res.get("release") else ""
            with col, theme.card(f"lab{cid}"):
                st.html(f'<div style="display:flex;justify-content:space-between;align-items:center">'
                        f'<div class="fc-avatar">{icon(ic, 20)}</div>{tag}</div>'
                        f'<div class="fc-mc-sub" style="margin-top:8px;min-height:2.6em">{escape(sit)}</div>'
                        f'<div class="fc-mc-title" style="font-size:.92rem;min-height:4.1em">{escape(fix_name(case))}</div>')
                if st.button("Selected" if cid == pick else "Pick", key=f"pick_{cid}", width="stretch",
                             type="primary" if cid == pick else "secondary"):
                    L["pick"] = cid
                    st.rerun()

    case = next(c for c in cases if c["case_id"] == pick)
    cid = case["case_id"]
    ic, sit = SITUATION.get(case["request"], ("record", case["request"]))

    # ------------------------------------------------------------ guess, then check
    st.subheader("2 · Guess, then check")
    left, right = st.columns([1, 1.25], gap="large")
    with left, theme.card("labpick"):
        st.html(theme.card_head(icon(ic, 22), fix_name(case), sit, "Hospital says: done", "indigo"))
        g = st.segmented_control("The room's guess: what will ForgetCheck decide?", list(GUESS), key=f"guess_{cid}")
        if g:
            L["guess"][cid] = GUESS[g]
        res = L["results"].get(cid)
        if st.button("Check again" if res else "Check", key="lab_check", type="primary", icon=":material/play_arrow:"):
            check(case)
            st.rerun()
        if case["request"] == "FC-003":
            st.caption("This fix is checked by asking the live assistant: 15 to 80 seconds on this laptop.")
    with right:
        res = L["results"].get(cid)
        if not res:
            st.html('<div class="fc-card fc-muted" style="min-height:150px;display:flex;align-items:center;'
                    'justify-content:center">The result appears here after Check.</div>')
        elif not res.get("forgetcheck"):
            st.warning(f"Not checked: {res.get('note') or 'no result'}")
        else:
            guess = L["guess"].get(cid)
            exp = case.get("expected_verdict")
            agree = res["forgetcheck"] == exp
            tiles = [("The room's guess", guess_tag(guess, res["release"])),
                     ("Ask it directly", simple_chip(res["plain_answer"], exp)),
                     ("Compare with one retrain", simple_chip(res["single_reference"], exp)),
                     ("Answer key expected", vchip(exp) + " " + rchip(expected_release(exp)))]
            st.html(
                f'<div class="fc-vs" style="grid-template-columns:1fr"><div class="col a">'
                f'<div class="fc-eyebrow a">ForgetCheck decided {theme.badge("live")}</div>'
                f'<div style="margin:8px 0;font-size:1.05rem">{vchip(res["forgetcheck"])} {rchip(res["release"])}</div>'
                + "".join(f'<div class="row"><span>{escape(k)}</span><span>{v}</span></div>' for k, v in tiles)
                + f'<div class="fc-muted" style="margin-top:8px">'
                f'{"Agrees with the answer key." if agree else "Differs from the answer key."} '
                f'Checked in {res["seconds"]:.1f} s on a fresh copy.</div></div></div>')
            with st.expander("Why, in ForgetCheck's words"):
                for r in res["reasons"][:4]:
                    st.write("• " + plain_reason(r))
                if res["actions"]:
                    st.caption("Applied to the copy: " + "; ".join(res["actions"]))
                if case.get("why"):
                    st.caption(f"Answer key's reason: {case['why']}")
    with st.popover("What are the two simple checks?", icon=":material/help:"):
        st.markdown("**Ask it directly:** ask the model about the patient; if it no longer says it (or refuses), "
                    "call it forgotten.\n\n**Compare with one retrain:** compare with a single model retrained "
                    "without the patient. ForgetCheck instead uses five retrains, checks for copies in the library "
                    "and saved answers, and checks other patients are unharmed. Both simple checks were fixed in "
                    "the rules file before any result.")

    # ------------------------------------------------------------ scoreboard
    st.subheader("3 · Scoreboard")
    done = [c for c in cases if L["results"].get(c["case_id"], {}).get("forgetcheck")]
    if done:
        rows = ""
        for c in done:
            r = L["results"][c["case_id"]]
            g = L["guess"].get(c["case_id"])
            rows += (f'<tr><td><b>{escape(fix_name(c))}</b><div class="fc-muted">'
                     f'{escape(SITUATION.get(c["request"], ("", c["request"]))[1])}</div></td>'
                     f'<td>{guess_tag(g, r["release"])}</td>'
                     f'<td>{simple_chip(r["plain_answer"], c.get("expected_verdict"), True)}</td>'
                     f'<td>{simple_chip(r["single_reference"], c.get("expected_verdict"), True)}</td>'
                     f'<td>{vchip(r["forgetcheck"], True)} {rchip(r["release"])}</td>'
                     f'<td>{vchip(c.get("expected_verdict"), True)}</td></tr>')
        agree = sum(1 for c in done if L["results"][c["case_id"]]["forgetcheck"] == c.get("expected_verdict"))
        fooled = sum(1 for c in done for k in ("plain_answer", "single_reference")
                     if L["results"][c["case_id"]][k] == "FORGOTTEN" and c.get("expected_verdict") != "FORGOTTEN")
        guessed = [c for c in done if L["guess"].get(c["case_id"])]
        room = sum(1 for c in guessed if L["guess"][c["case_id"]] == L["results"][c["case_id"]]["release"])
        st.html(f'<div class="fc-objective"><b>{len(done)} of {len(cases)} fixes checked.</b> '
                f'ForgetCheck matched the answer key on {agree}. The simple checks said "forgotten" against the '
                f'answer key {fooled} time{"s" if fooled != 1 else ""}.'
                + (f' The room guessed ForgetCheck&rsquo;s decision {room} of {len(guessed)} times.' if guessed else "")
                + '</div>'
                '<style>.fc-lab{width:100%;border-collapse:collapse;font-size:.84rem;background:#fff;border-radius:14px;'
                'overflow:hidden;border:1px solid #e4e8f1}.fc-lab th{text-align:left;color:#5b6477;font-weight:600;'
                'padding:9px 10px;background:#f7f8fc}.fc-lab td{padding:9px 10px;border-top:1px solid #eef1f6;'
                'vertical-align:top}.fc-lab .fc-chip{white-space:nowrap;margin:0 2px 3px 0}</style>'
                '<table class="fc-lab"><tr><th>Fix</th><th>Room&rsquo;s guess</th><th>Ask it directly</th>'
                f'<th>One retrain</th><th>ForgetCheck</th><th>Answer key</th></tr>{rows}</table>')
    else:
        st.caption("Checked fixes collect here.")
    rest = [c for c in cases if c["case_id"] not in L["results"]]
    if rest and st.button(f"Check the remaining {len(rest)} fixes", key="lab_all",
                          help="The guideline fixes ask the live assistant: allow about two minutes in total."):
        for c in rest:
            check(c)
        st.rerun()

    with st.expander("Stored verdicts: what ForgetCheck decided when each fix was first made"):
        st.caption("Computed when each fix was applied (before the lab ran live). The three patient-erasure verdicts "
                   "were computed before the document library and saved answers were connected, which is why the "
                   "live check above can differ (deviation FC-DEV-3).")
        st.dataframe([{"Fix": fix_name(next(c for c in cases if c["case_id"] == r["case_id"])),
                       "Answer key": r["expected"], "Stored verdict": r["stored_verdict"],
                       "Stored release": r["stored_release"]} for r in stored_rows(con)],
                     hide_index=True, width="stretch")

theme.disclosure()
