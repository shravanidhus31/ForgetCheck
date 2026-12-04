"""H5 Imaging: one MultiCaRe figure + caption, the M-Lite model, and three verification pathways from the STORED
M1 evidence (image only, caption only, both). Nothing here is recomputed or simulated; an unsupported
cross-modal success is never shown."""
import json
from contextlib import closing
from html import escape

import streamlit as st

from app import theme
from app.diagram import flow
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

    with st.expander("Details: the numbers behind each part (stored Colab run M1)"):
        for h, name, desc in HEADS:
            raw = ev["raw"]["per_head"].get(h, {})
            for nm in (f"memorised_before[{h}]", f"f1m_gate[{h}]", f"weights_band[{h}]"):
                c = checks.get(nm)
                if c:
                    st.write(f"**{name}** · {nm.split('[')[0]}: {c['status']} · {c.get('reason', '')}")
        st.write("M-Lite: frozen ResNet18 (image) and MiniLM (caption) encoders with small trainable heads that classify "
                 "the figure type (4 classes); trained on 240 figures; 5 reference retrains without the target.")
        st.write("What comes next (not a result): Design B (match each figure to its own caption) came close; the next "
                 "experiment trains case-specific associations so memory of one patient can be measured in each part. "
                 "Rules will be fixed before it runs.")

theme.disclosure()
