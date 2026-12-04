"""Node-card flow diagrams on a dotted canvas (the look of the owner's reference designs), drawn as HTML + SVG so
they need no network and no extra package. Positions are in a fixed design space (W x H px) that scales with the
page width. Pure drawing: every number shown in a node comes from the calling page."""
from __future__ import annotations

import base64
from html import escape

import streamlit as st

from app import theme

# Simple 24x24 line icons (drawn for this app; stroke = currentColor).
_P = {
    "record": '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4"/><path d="M9 12h6M9 16h6"/>',
    "library": '<ellipse cx="12" cy="6" rx="7" ry="3"/><path d="M5 6v12c0 1.7 3.1 3 7 3s7-1.3 7-3V6"/>'
               '<path d="M5 12c0 1.7 3.1 3 7 3s7-1.3 7-3"/>',
    "chat": '<path d="M4 5h16v11H9l-5 4z"/><path d="M8 10h8"/>',
    "model": '<rect x="7" y="7" width="10" height="10" rx="2"/><path d="M10 3v4M14 3v4M10 17v4M14 17v4M3 10h4M3 14h4M17 10h4M17 14h4"/>',
    "image": '<rect x="3" y="5" width="18" height="14" rx="2"/><circle cx="9" cy="10" r="2"/><path d="M3 17l5-5 4 4 3-3 6 6"/>',
    "person": '<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 4-6 8-6s8 2 8 6"/>',
    "trash": '<path d="M4 7h16"/><path d="M9 7V4h6v3"/><path d="M6 7l1 14h10l1-14"/>',
    "shield": '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/><path d="M8.5 12l2.5 2.5 4.5-5"/>',
    "saved": '<path d="M5 3h11l3 3v15H5z"/><path d="M8 3v5h7V3"/><path d="M8 21v-7h8v7"/>',
    "book": '<path d="M5 4h11a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3z"/><path d="M5 17a3 3 0 0 1 3-3h11"/>',
    "hospital": '<path d="M4 21V7l8-4 8 4v14z"/><path d="M10 21v-5h4v5"/><path d="M12 8v5M9.5 10.5h5"/>',
    "globe": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18"/><path d="M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18"/>',
    "retrain": '<path d="M20 11a8 8 0 1 0-2.3 5.7"/><path d="M20 4v7h-7"/>',
    "check": '<path d="M5 12l4 4 10-10"/>',
    "search": '<circle cx="11" cy="11" r="6"/><path d="M20 20l-4.5-4.5"/>',
    "gate": '<path d="M4 21V5h16v16"/><path d="M4 9h16"/><path d="M9 13l2 2 4-4"/>',
    "pill": '<rect x="3" y="9" width="18" height="6" rx="3" transform="rotate(-35 12 12)"/><path d="M12 8.5l3.5 5"/>',
    "scale": '<path d="M12 3v18M5 21h14M6 7h12"/><path d="M6 7l-3 6h6zM18 7l-3 6h6z"/>',
    "lock": '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
    "inbox": '<path d="M3 13l3-8h12l3 8v6H3z"/><path d="M3 13h5l1 3h6l1-3h5"/>',
}


def _img(svg: str, style: str = "") -> str:
    """st.html strips inline <svg>, so SVG is embedded as a data image (allowed on <img>)."""
    b = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return f'<img alt="" src="data:image/svg+xml;base64,{b}" style="{style}">'


def icon(name: str, size: int = 20, color: str = "#5b5fd9") -> str:
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" '
           f'stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
           f'{_P.get(name, _P["record"])}</svg>')
    return _img(svg, f"width:{size}px;height:{size}px;display:block")


KINDS = {  # node background, border, title colour, sub colour, icon tile bg, icon colour
    "hosp":   ("#ffffff", "#e4e8f1", "#151b28", "#5b6477", "#eef0ff", "#5b5fd9"),
    "indigo": ("#5b5fd9", "#5b5fd9", "#ffffff", "#e3e5ff", "rgba(255,255,255,.18)", "#ffffff"),
    "fc":     ("#1b2130", "#1b2130", "#ffffff", "#c9cfdb", "#d4f26a", "#1b2130"),
    "lime":   ("#d4f26a", "#c3e34f", "#151b28", "#3d4a00", "#ffffff", "#151b28"),
    "danger": ("#ffffff", "#efc3c3", "#151b28", "#8a2a2a", "#fbe4e4", "#a32122"),
    "muted":  ("#f7f8fb", "#d6dbe5", "#4b5563", "#6b7280", "#eef1f5", "#6b7280"),
    # outcome boxes only (verdict colours)
    "green":  ("#ffffff", "#b9dfc2", "#0b6b1d", "#2f6b3a", "#e3f5e6", "#0b6b1d"),
    "amber":  ("#fffdf6", "#efd79f", "#7a5200", "#7a5200", "#fdf1d6", "#7a5200"),
    "red":    ("#fff9f9", "#efc3c3", "#a32122", "#8a2a2a", "#fbe4e4", "#a32122"),
}
EDGE = {"solid": ("#9aa3b5", ""), "fc": ("#1b2130", "6 5"), "danger": ("#a32122", ""), "soft": ("#c3c9d6", "4 5"),
        "indigo": ("#5b5fd9", "")}


def flow(nodes: list[dict], edges: list[dict], W: int = 1000, H: int = 520, min_width: int = 760) -> None:
    """nodes: {id, x (centre), y (top), w=210, h=70, title, sub, icon, kind, chip (html)}.
    edges: {src, dst, label, kind (solid|fc|danger|soft|indigo), animate}."""
    by = {n["id"]: {"w": 210, "h": 70, "kind": "hosp", "sub": "", "icon": "record", "chip": "", **n} for n in nodes}
    paths, labels, dots = [], [], []
    for e in edges:
        a, b = by[e["src"]], by[e["dst"]]
        if b["y"] >= a["y"] + a["h"] - 1:                      # downwards
            x1, y1, x2, y2 = a["x"], a["y"] + a["h"], b["x"], b["y"]
            d = f"M{x1} {y1} C{x1} {(y1 + y2) / 2} {x2} {(y1 + y2) / 2} {x2} {y2}"
        elif b["y"] + b["h"] <= a["y"] + 1:                     # upwards
            x1, y1, x2, y2 = a["x"], a["y"], b["x"], b["y"] + b["h"]
            d = f"M{x1} {y1} C{x1} {(y1 + y2) / 2} {x2} {(y1 + y2) / 2} {x2} {y2}"
        else:                                                   # sideways
            right = b["x"] > a["x"]
            x1 = a["x"] + (a["w"] / 2 if right else -a["w"] / 2)
            x2 = b["x"] + (-b["w"] / 2 if right else b["w"] / 2)
            y1, y2 = a["y"] + a["h"] / 2, b["y"] + b["h"] / 2
            d = f"M{x1} {y1} C{(x1 + x2) / 2} {y1} {(x1 + x2) / 2} {y2} {x2} {y2}"
        color, dash = EDGE.get(e.get("kind", "solid"), EDGE["solid"])
        anim = ' class="mv"' if e.get("animate", e.get("kind") == "fc") and dash else ""
        paths.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{2.2 if e.get("kind") in ("danger", "indigo") else 1.8}" '
                     f'stroke-dasharray="{dash}" vector-effect="non-scaling-stroke"{anim}/>')
        dots.append(f'<span class="fd" style="left:{x2 / W * 100:.3f}%;top:{y2}px;border-color:{color}"></span>')
        if e.get("label"):
            mx, my = (x1 + x2) / 2, (y1 + y2) / 2
            labels.append(f'<span class="fl" style="left:{mx / W * 100:.3f}%;top:{my}px;color:{color if e.get("kind") in ("danger", "fc", "indigo") else "#4b5563"}">'
                          f'{escape(e["label"])}</span>')
    cards = []
    for i, n in enumerate(by.values()):
        bg, bd, tc, sc, ib, ic = KINDS.get(n["kind"], KINDS["hosp"])
        cards.append(
            f'<div class="fn" style="left:{(n["x"] - n["w"] / 2) / W * 100:.3f}%;width:{n["w"] / W * 100:.3f}%;top:{n["y"]}px;'
            f'height:{n["h"]}px;background:{bg};border-color:{bd};animation-delay:{i * 70}ms">'
            f'<div class="ft" style="background:{ib}">{icon(n["icon"], 20, ic)}</div>'
            f'<div class="fx"><div class="fh" style="color:{tc}">{escape(n["title"])}</div>'
            + (f'<div class="fs" style="color:{sc}">{escape(n["sub"])}</div>' if n["sub"] else "")
            + (f'<div style="margin-top:4px">{n["chip"]}</div>' if n["chip"] else "")
            + '</div></div>')
    st.html(
        '<style>@keyframes fcDash{to{stroke-dashoffset:-22}}@keyframes fcUp{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}'
        '.fcv{overflow-x:auto;padding-bottom:4px}'
        '.fcc{position:relative;border-radius:20px;border:1px solid #e4e8f1;background-color:#fbfcff;'
        'background-image:radial-gradient(#d5dbe8 1.1px,transparent 1.2px);background-size:18px 18px}'
        '.fcc > img{position:absolute;inset:0;width:100%;height:100%}'
        '.fn{position:absolute;box-sizing:border-box;border:1px solid;border-radius:16px;padding:10px 12px;display:flex;gap:10px;'
        'align-items:flex-start;box-shadow:0 1px 2px rgba(16,24,40,.05),0 8px 22px rgba(60,70,140,.07);'
        'animation:fcUp .5s both;transition:transform .18s, box-shadow .18s}'
        '.fn:hover{transform:translateY(-3px);box-shadow:0 14px 30px rgba(60,70,160,.14)}'
        '.ft{flex:0 0 36px;height:36px;border-radius:11px;display:flex;align-items:center;justify-content:center}'
        '.fx{min-width:0}.fh{font-weight:700;font-size:.9rem;line-height:1.2}.fs{font-size:.76rem;line-height:1.25;margin-top:2px}'
        '.fl{position:absolute;transform:translate(-50%,-50%);background:#fff;border:1px solid #e4e8f1;border-radius:999px;'
        'padding:2px 9px;font-size:.72rem;font-weight:600;white-space:nowrap;box-shadow:0 1px 2px rgba(16,24,40,.05)}'
        '.fd{position:absolute;width:9px;height:9px;border-radius:5px;background:#fff;border:2px solid;transform:translate(-50%,-50%)}'
        '</style>'
        f'<div class="fcv"><div class="fcc" style="height:{H}px;min-width:{min_width}px">'
        + _img(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" preserveAspectRatio="none">'
               '<style>@keyframes d{to{stroke-dashoffset:-22}}.mv{animation:d 1.1s linear infinite}</style>'
               f'{"".join(paths)}</svg>')
        + "".join(cards) + "".join(dots) + "".join(labels) + '</div></div>')


def status_chip(state: str, text: str | None = None) -> str:
    return theme.chip(state, text)
