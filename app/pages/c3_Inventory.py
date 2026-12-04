"""C3 AI inventory & release: every AI component, its versions, lineage, hashes and release state.
Release state is read from the version registry and the stored verdicts (gate.py decides; this page never does)."""
import json
from contextlib import closing
from html import escape

import streamlit as st

from app import theme
from app.labels import METHOD, release, verdict
from forgetcheck.db.repo import connect, kv_get
from forgetcheck.governance.rollback import safe_rollback_target
from forgetcheck.serving.generator import DEFAULT_MODEL

theme.page("Release", "a", "Every situation in the demo, every fix the hospital tried, and what ForgetCheck "
                          "decided. Nothing reaches patients without passing.")

# Plain situations. Takeaways are a reading of the stored verdicts; the chips beside them come from the verdicts.
SITUATIONS = [
    ("FC-001", "person", "A patient withdraws consent", "Does the AI forget them?", "pages/c1_Model_Probe.py",
     "Deleting the document or adding a refusal left the model file unchanged, and it still remembered the patient. "
     "Only retraining without the patient passed the model test."),
    ("FC-003", "book", "A clinical guideline changes", "Does the assistant stop giving the old advice?",
     "pages/h4_Assistant.py",
     "Publishing the new guideline alone kept serving a saved old answer. Approved once saved answers were cleared."),
    ("FC-005", "image", "A patient's scan must be removed", "Is the scan gone from the imaging AI?",
     "pages/h5_Imaging.py",
     "The imaging AI never memorised this scan in a measurable way, so there is nothing to compare. ForgetCheck "
     "holds instead of certifying."),
    ("FC-002", "pill", "A record had the wrong drug", "Was the AI corrected along with the record?", None,
     "Even models retrained on the corrected records name the right drug only 17% of the time, so no fix can be "
     "judged. An honest limit of this experiment."),
    ("FC-004", "person", "A patient who was never used for training", "Asks to be forgotten anyway",
     "pages/d3_Trace.py",
     "No training log contains this patient. ForgetCheck says 'nothing to forget' instead of issuing a certificate."),
]
from app.diagram import icon  # noqa: E402
from app.flow import EARLY_NOTE, HOSPITAL_DID, checked_before_serving, latest_by_candidate  # noqa: E402

with closing(connect()) as con:
    roles = {r["version_id"]: r["role"] for r in con.execute("SELECT version_id, role FROM model_versions")}
    tally = {"approve": 0, "hold": 0, "block": 0}
    cards = []
    for rid, ic, title, sub, page, takeaway in SITUATIONS:
        per_role = {}
        for v in latest_by_candidate(con, rid):          # oldest first, so the latest run of each fix wins
            per_role[roles.get(v["candidate_version"], v["candidate_version"])] = v
        cards.append((rid, ic, title, sub, page, takeaway, per_role))
        for v in per_role.values():
            tally[v["release"]] = tally.get(v["release"], 0) + 1

    n = sum(tally.values())
    st.html(f'<div class="fc-objective"><b>{n} fixes checked:</b> {theme.chip("approve", f"{tally['approve']} approved")} '
            f'{theme.chip("hold", f"{tally['hold']} held: evidence cannot decide")} '
            f'{theme.chip("block", f"{tally['block']} blocked")} '
            f'<div class="fc-muted" style="margin-top:6px">Held and blocked updates never reach patients. Most fixes a '
            f'hospital would call done are not.</div></div>')

    for i, (rid, ic, title, sub, page, takeaway, per_role) in enumerate(cards):
        rows = ""
        for role, v in per_role.items():
            vl, vs = verdict(v["verdict"])
            rl, rs = release(v["release"])
            live = "+" in v["candidate_version"]
            note = (f'<div class="fc-muted" style="font-size:.76rem;margin-top:2px">{EARLY_NOTE}</div>'
                    if checked_before_serving(con, v) else "")
            rows += (f'<div class="row" style="align-items:flex-start"><div><span>{escape(HOSPITAL_DID.get(role, role))}</span>'
                     f' {theme.badge("live" if live else "stored")}{note}</div>'
                     f'<span style="white-space:nowrap">{theme.chip(vs, vl)} {theme.chip(rs, rl)}</span></div>')
        with theme.card(f"dec{i}"):
            a, b = st.columns([1, 1.35], gap="large")
            a.html(theme.card_head(icon(ic, 22), title, sub, "Live demo" if page == "pages/h4_Assistant.py" else "",
                                   "lime")
                   + f'<div style="margin-top:8px">{escape(takeaway)}</div>')
            if page:
                with a:
                    st.page_link(page, label="See this demo", icon=":material/arrow_forward:")
            b.html(f'<div class="fc-vs" style="grid-template-columns:1fr"><div class="col a" style="padding:6px 14px">'
                   f'<div class="fc-eyebrow a" style="margin:6px 0 2px">Fixes tried</div>'
                   f'{rows or "<div class=fc-muted>No fix checked yet</div>"}</div></div>')
    st.caption("Stored = computed on Colab GPUs and imported; live = run by this app. Gate details and the "
               "hash-chained certificates: Explore, Release gate & certificates.")

FAMILIES = {
    "T": ("Clinical text model", "Llama-3.2-1B-Instruct + one LoRA adapter per site (A-D)", "R1: patient erasure"),
    "K": ("Correction-study model", "Llama-3.2-1B-Instruct + Site C adapter with planted wrong drugs (SYNTHETIC)", "R2: record amendment"),
    "M": ("Imaging model (M-Lite)", "frozen ResNet18 + MiniLM encoders, MLP heads (image / caption / both)", "M1: imaging erasure"),
}
STATE = {"active": ("present", "In service"), "retired": ("not_applicable", "Retired"),
         "quarantined": ("block", "Quarantined")}


def latest(con):
    out = {}
    for r in con.execute("SELECT request_id, candidate_version, json FROM verdicts ORDER BY id"):
        out[r["candidate_version"]] = json.loads(r["json"])
    return out


def release_state(row, v):
    if row["status"] in STATE:
        return STATE[row["status"]]
    if row["role"] in ("reference", "reference_corrected"):
        return ("not_applicable", "Reference (evidence only)")
    if v is None:
        return ("not_tested", "Pending verification")
    return {"approve": ("approve", "Approved by ForgetCheck"), "block": ("block", "Blocked by ForgetCheck"),
            "hold": ("hold", "Held: evidence can't decide")}[v["release"]]


with closing(connect()) as con:
    vers = [dict(r) for r in con.execute("SELECT version_id, status, role, json, created_at FROM model_versions")]
    vd = latest(con)
    adapters = {r["adapter_id"]: dict(r) for r in con.execute("SELECT * FROM adapters")}
    docs = {r["status"]: r["n"] for r in con.execute("SELECT status, COUNT(*) n FROM docs GROUP BY status")}
    n_cache = con.execute("SELECT COUNT(*) n FROM cache").fetchone()["n"]
    epoch = kv_get(con, "cache_epoch", "0")

    st.divider()
    st.subheader("What is in service")
    st.caption("Every AI component, its versions and file fingerprints, read from the version registry.")
    # ------------------------------------------------------------ serving components
    cols = st.columns(3)
    cards = [
        ("Clinical assistant", DEFAULT_MODEL.split("/")[-1], "Answers clinicians from the document store; not fine-tuned on patients",
         theme.chip("present", "In service")),
        ("Document store (RAG)", f"{docs.get('active', 0)} active · {docs.get('deleted', 0)} deleted · {docs.get('superseded', 0)} superseded",
         "Every version kept; deletion marks, never overwrites", theme.chip("present", "In service")),
        ("Answer cache", f"{n_cache} saved answers · epoch {epoch}", "Keyed by question only (a deliberate weakness to test)",
         theme.chip("present", "In service")),
    ]
    for col, (t, v, d, c) in zip(cols, cards):
        col.html(f'<div class="fc-card"><h4>{t}</h4><div>{escape(v)}</div><div class="fc-muted">{escape(d)}</div>'
                 f'<div style="margin-top:6px">{c}</div></div>')

    # ------------------------------------------------------------ model families
    for fam, (name, arch, run) in FAMILIES.items():
        rows = [r for r in vers if r["version_id"].split("-")[0] == fam and "@" not in r["version_id"]]
        if not rows:
            continue
        st.subheader(name)
        st.caption(f"{arch} · evidence from run {run}")
        table = []
        for r in sorted(rows, key=lambda r: (r["status"] != "active", r["role"] in ("reference", "reference_corrected"), r["version_id"])):
            j = json.loads(r["json"])
            v = vd.get(r["version_id"])
            s, word = release_state(r, v)
            ads = j.get("adapters", {})
            shas = []
            for a in ads.values():
                sh = adapters.get(a, {}).get("sha256")
                try:
                    shas.append(json.loads(sh).get("adapter_model.safetensors", "")[:10] if sh and sh.startswith("{") else (sh or "")[:10])
                except json.JSONDecodeError:
                    shas.append("")
            table.append({
                "Version": r["version_id"],
                "What it is": METHOD.get(r["role"], {"original": "Original model", "base": "Base model, no adapter",
                                                     "reference": "Reference retrain (never saw the target)",
                                                     "reference_corrected": "Reference retrain on corrected data"}.get(r["role"], r["role"])),
                "Adapters": ", ".join(f"{k}:{a}" for k, a in sorted(ads.items())) or "—",
                "Adapter SHA-256": ", ".join(s for s in shas if s) or "—",
                "Removed IDs": ", ".join(j.get("excluded_ids", [])) or "—",
                "Release state": word,
                "ForgetCheck": verdict(v["verdict"])[0] if v else "—",
            })
        st.dataframe(table, hide_index=True, width="stretch",
                     column_config={"Release state": st.column_config.TextColumn(width="medium")})
        active = next((r["version_id"] for r in rows if r["status"] == "active"), None)
        if active:
            tgt = safe_rollback_target(con, same_track_as=active)
            st.caption(f"Safe rollback target for this family (live check against the do-not-ingest list): "
                       f"**{tgt or 'none eligible'}**")

    excluded = [r["case_uid"] for r in con.execute("SELECT case_uid FROM exclusions")]
    st.subheader("Do-not-ingest list")
    st.caption("Records erased by approved requests. No retrain, rollback or re-import may use them.")
    st.write(", ".join(excluded) if excluded else "Empty: no erasure has been approved and applied yet.")

theme.disclosure()
