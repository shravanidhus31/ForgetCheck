"""H5 Imaging: one MultiCaRe figure + caption, the M-Lite model, and three verification pathways from the STORED
M1 evidence (image only, caption only, both). Nothing here is recomputed or simulated; an unsupported
cross-modal success is never shown."""
import json
from contextlib import closing
from html import escape

import streamlit as st

from app import theme
from app.diagram import flow, icon
from app.labels import release, verdict
from forgetcheck.db.repo import connect
from forgetcheck.hospital.images import caption_for, image_for
from forgetcheck.hospital.records import patient_label

theme.page("Images", "h", "Medical figures with captions (MultiCaRe: mixed image types from published case reports, "
                           "not only chest X-rays).")

TARGET, REQUEST = "PMC12405618_01", "FC-005"
HEADS = [("img", "Image only", "Shown the figure, no caption"), ("txt", "Caption only", "Shown the caption, no figure"),
         ("joint", "Image + caption", "Shown both together")]

def stored(con, cand):
    ev = con.execute("SELECT json FROM evidence WHERE request_id=? AND candidate_version=? ORDER BY rowid DESC LIMIT 1",
                     (REQUEST, cand)).fetchone()
    vd = con.execute("SELECT json FROM verdicts WHERE request_id=? AND candidate_version=? ORDER BY id DESC LIMIT 1",
                     (REQUEST, cand)).fetchone()
    return (json.loads(ev["json"]), json.loads(vd["json"])) if ev and vd else (None, None)


with closing(connect()) as con:
    st.html('<div class="fc-objective"><b>The key point:</b> ForgetCheck never certifies what it cannot measure. '
            'If the imaging AI never memorised this scan, "it forgot" and "it never learned it" look the same, so '
            'ForgetCheck holds the update instead of guessing.</div>')
    FIXES = {"M-v2-exact": "Full retrain without the scan", "M-v2-partial": "Partial retrain (one part only)"}
    got = {c: stored(con, c) for c in FIXES}
    if not all(ev for ev, _ in got.values()):
        st.info("No stored evidence for this request.")
        st.stop()
    ev, _ = got["M-v2-exact"]
    checks = {c["name"]: c for c in ev["checks"]}

    left, right = st.columns([1, 1], gap="large")
    with left:
        st.markdown(f"**{patient_label(con, TARGET)}** · erasure request {REQUEST}")
        img = image_for(TARGET)
        if img:
            st.image(img["path"], width="stretch")
            st.caption(img.get("licence_line", ""))
        else:
            st.html('<div class="fc-card" style="height:220px;display:flex;align-items:center;justify-content:center">'
                    '<span class="fc-muted">Figure not shown: not fetched to this laptop or licence not yet confirmed.</span></div>')
        line = "".join(f'<div class="row"><span>{escape(FIXES[c])}</span><span>{theme.chip(*reversed(verdict(vd["verdict"])))} '
                       f'{theme.chip(*reversed(release(vd["release"])))}</span></div>' for c, (_, vd) in got.items())
    with right:
        st.markdown("**What the hospital tried**")
        st.html(f'<div class="fc-vs" style="grid-template-columns:1fr"><div class="col a"><div class="fc-eyebrow a">'
                f'Two fixes tried {theme.badge("stored")}</div>{line}</div></div>')
        st.caption("The imaging AI has three parts: one looks only at the image, one reads only the caption, one uses "
                   "both. ForgetCheck checks each part separately (below).")

    nodes = [{"id": "scan", "x": 500, "y": 16, "w": 300, "title": f"{patient_label(con, TARGET)}'s MRI figure",
              "sub": "the scan and its caption", "icon": "image", "kind": "indigo"}]
    edges = []
    X = {"img": 170, "txt": 500, "joint": 830}
    for h, name, _desc in HEADS:
        mem_ok = checks.get(f"memorised_before[{h}]", {}).get("status") == "pass"
        gate_bad = checks.get(f"f1m_gate[{h}]", {}).get("status") == "inconclusive"
        if not mem_ok:
            sub, chip = "labels it right whether trained on it or not", theme.chip("inconclusive", "Never memorised it")
        elif gate_bad:
            sub, chip = "memorised it, but our memory test is unreliable here", theme.chip("inconclusive", "Test unreliable")
        else:
            sub, chip = "memorised it; measurable", theme.chip("present", "Measurable")
        nodes.append({"id": h, "x": X[h], "y": 150, "w": 290, "h": 104, "title": name, "sub": sub, "chip": chip,
                      "icon": {"img": "image", "txt": "record", "joint": "model"}[h]})
        edges += [{"src": "scan", "dst": h, "kind": "indigo"}, {"src": h, "dst": "res"}]
    rel = got["M-v2-exact"][1]["release"]          # the outcome box shows the stored decision, never a fixed word
    title, kind, sub, ic = {"hold": ("HOLD: can't tell", "amber", "nothing measurable to remove, so no certificate", "scale"),
                            "approve": ("APPROVE", "green", "forgotten, by our rules", "check"),
                            "block": ("BLOCK", "red", "the scan is still remembered", "lock")}[rel]
    nodes.append({"id": "res", "x": 500, "y": 320, "w": 320, "title": title, "kind": kind, "sub": sub, "icon": ic})
    st.subheader("ForgetCheck checks each part of the imaging AI")
    flow(nodes, edges, H=410, min_width=700)

    with st.expander("Details: the three checks behind each part (stored Colab run M1)"):
        # One row per part of the imaging AI, one column per check, read left to right.
        COLS = [("memorised_before", "1 · Did it memorise the scan?", "Needed first: no memory means nothing to measure",
                 {"pass": ("pass", "Yes, memorised"), "inconclusive": ("inconclusive", "Not detectable"),
                  "fail": ("fail", "No")}),
                ("f1m_gate", "2 · Is the memory test reliable here?", "Checked on the 5 reference retrains",
                 {"pass": ("pass", "Reliable"), "inconclusive": ("inconclusive", "Not reliable for one case"),
                  "fail": ("fail", "Not reliable")}),
                ("weights_band", "3 · After retraining, does it look normal?", "Score inside the never-saw-it range",
                 {"pass": ("pass", "Yes, inside the range"), "fail": ("fail", "No, still remembers"),
                  "inconclusive": ("inconclusive", "Can't tell")})]
        ICONS = {"img": "image", "txt": "record", "joint": "model"}
        cell = 'padding:12px 14px;border-top:1px solid #e3e6f0'
        html = ('<div class="fc-card" style="padding:0;overflow:hidden"><div style="display:grid;'
                'grid-template-columns:190px repeat(3,1fr)"><div style="padding:12px 14px;background:#f6f7fb"></div>')
        for _, head, sub, _m in COLS:
            html += (f'<div style="padding:12px 14px;background:#f6f7fb"><div style="font-weight:650;font-size:.88rem">'
                     f'{head}</div><div class="fc-muted" style="font-size:.76rem">{sub}</div></div>')
        for h, name, desc in HEADS:
            html += (f'<div style="{cell};display:flex;gap:8px;align-items:center">{icon(ICONS[h], 20)}'
                     f'<div><div style="font-weight:650">{name}</div><div class="fc-muted" style="font-size:.76rem">'
                     f'{desc}</div></div></div>')
            for key, _, _, labels in COLS:
                c = checks.get(f"{key}[{h}]")
                if c:
                    kind, text = labels.get(c["status"], ("inconclusive", c["status"]))
                    html += (f'<div style="{cell}" title="{escape(c.get("reason", ""))}">{theme.chip(kind, text)}</div>')
                else:
                    html += f'<div style="{cell}"><span class="fc-tag">Not run: step above failed</span></div>'
        html += '</div></div>'
        st.html(html)
        st.caption("Reading the grid: a part can only be certified if all three columns are green. Here no part gets there, "
                   "so ForgetCheck holds the update. Hover a cell for the exact numbers.")

        st.markdown("**The imaging AI used here (M-Lite)**")
        st.html((
            '<div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">'
            + "".join(f'<div class="fc-card" style="flex:1;min-width:150px;padding:10px 12px">'
                      f'<div style="display:flex;gap:8px;align-items:center">{icon(ic, 18)}<b>{t}</b></div>'
                      f'<div class="fc-muted" style="font-size:.78rem;margin-top:3px">{s}</div></div>'
                      + ('<div style="color:#5b5fd9;font-weight:700">&rarr;</div>' if i < 2 else "")
                      for i, (ic, t, s) in enumerate([
                          ("image", "Readers (fixed)", "ResNet18 reads the image, MiniLM reads the caption"),
                          ("model", "Small trained parts", "Image only, caption only, and both together"),
                          ("check", "Output", "Which of 4 figure types it is")]))
            + '</div>'))
        st.caption("Trained on 240 figures, plus 5 reference retrains without this scan.")
        st.info("**What comes next (not a result yet):** a new experiment that teaches each part about individual "
                "patients, so that memory of one patient can be measured. Its rules will be fixed before it runs.")

theme.disclosure()
