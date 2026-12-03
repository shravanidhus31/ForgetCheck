"""Track M-Lite tests (all FIXTURE data).

1. Known-answer tests of the per-head verifier on a hand-made bundle with clean numbers.
2. A smoke test that the real M-Lite training code (colab/fc_mm.py) runs end to end on synthetic features,
   writes a bundle the importer accepts, and the verifier answers NOT IN MODEL for a never-trained case.
"""
import hashlib
import json
import random
import sys
from pathlib import Path

import pytest

from forgetcheck.contracts import Request, RequestType
from forgetcheck.db.repo import connect, init_db
from forgetcheck.remediation.import_bundle import import_bundle
from forgetcheck.verifier.engine import verify
from forgetcheck.verifier.rules import load_rules

HEADS = ("img", "txt", "joint")
MEMBER, NONMEMBER, NOISE = 0.05, 1.4, 0.03      # made-up loss levels


def write_mm_fixture(out: Path, f1m_pass=None, heads=HEADS, partial=("joint",)):
    """Hand-made M-Lite bundle: M-v1 (original), 5 refs, M-v2-exact, M-v2-partial (only `partial` heads retrained)."""
    HEADS = heads
    f1m_pass = f1m_pass or {h: True for h in HEADS}
    out.mkdir(parents=True, exist_ok=True)
    r = random.Random(0)
    layout = [("site_M", 8), ("decoy", 4), ("calibration", 6), ("heldout", 2)]
    cases, i = [], 0
    for pool, n in layout:
        for _ in range(n):
            cases.append({"case_uid": f"MMFIX-{i:03d}", "pmid": "", "year": 2024, "pool": pool,
                          "site": "M" if pool == "site_M" else None, "title": "",
                          "text_sha256": hashlib.sha256(f"mm {i}".encode()).hexdigest(), "gender": "F"})
            i += 1
    site = [c["case_uid"] for c in cases if c["pool"] == "site_M"]
    target, minus = site[0], site[1:]
    manifest = {"cases": cases, "training_sets": {"M-train-full": {"site": "M", "case_uids": site},
                                                  "M-train-minus-target": {"site": "M", "case_uids": minus}}}
    adapters, versions, scores = [], [], []

    def V(vid, amap, role, parent=None, excl=()):
        versions.append({"version_id": vid, "base_model": "FIXTURE M-Lite", "adapters": amap, "role": role,
                         "parent_version": parent, "excluded_ids": list(excl), "status": "candidate"})

    def score(vid, members):
        for c in cases:
            loss = (MEMBER if c["case_uid"] in members else NONMEMBER) + r.gauss(0, NOISE)
            scores.append({"model_version": vid, "case_uid": c["case_uid"], "pool": c["pool"], "loss": loss,
                           "conf": 2.718 ** -loss, "entropy": 0.5})

    V("M-v1", {h: f"M-{h}-v1" for h in HEADS}, "original")
    V("M-v2-exact", {h: f"M-{h}-v2" for h in HEADS}, "candidate:exact_retrain", "M-v1", [target])
    V("M-v2-partial", {h: f"M-{h}-v2" if h in partial else f"M-{h}-v1" for h in HEADS}, "candidate:partial",
      "M-v1", [target])
    for h in HEADS:
        adapters.append({"adapter_id": f"M-{h}-v1", "site": "M", "manifest_id": "M-train-full", "seed": 0,
                         "role": "original"})
        V(f"M-v1@{h}", {h: f"M-{h}-v1"}, "original")
        score(f"M-v1@{h}", site)
        for s in range(1, 6):
            adapters.append({"adapter_id": f"M-{h}-ref{s}", "site": "M", "manifest_id": "M-train-minus-target",
                             "seed": s, "role": "reference"})
            V(f"M-ref{s}@{h}", {h: f"M-{h}-ref{s}"}, "reference", f"M-v1@{h}", [target])
            score(f"M-ref{s}@{h}", minus)
        adapters.append({"adapter_id": f"M-{h}-v2", "site": "M", "manifest_id": "M-train-minus-target", "seed": 6,
                         "role": "candidate:exact_retrain"})
        V(f"M-v2-exact@{h}", {h: f"M-{h}-v2"}, "candidate:exact_retrain", f"M-v1@{h}", [target])
        score(f"M-v2-exact@{h}", minus)
        V(f"M-v2-partial@{h}", {h: f"M-{h}-v2" if h in partial else f"M-{h}-v1"}, "candidate:partial",
          f"M-v1@{h}", [target])
    run_info = {"run_id": "FIXTURE_mm", "kind": "FIXTURE", "fixture": True, "model": "FIXTURE M-Lite",
                "settings": {"f1m": {h: {"PASS": f1m_pass[h]} for h in HEADS}}}
    files = {"run_info.json": run_info, "manifest.json": manifest, "adapters.json": adapters,
             "model_versions.json": versions}
    for n, o in files.items():
        (out / n).write_text(json.dumps(o), encoding="utf-8")
    (out / "scores.jsonl").write_text("\n".join(json.dumps(s) for s in scores) + "\n", encoding="utf-8")
    names = sorted(list(files) + ["scores.jsonl"])
    (out / "SHA256SUMS").write_text("".join(f"{hashlib.sha256((out / n).read_bytes()).hexdigest()}  {n}\n"
                                            for n in names), encoding="utf-8")
    return target, [c["case_uid"] for c in cases if c["pool"] == "decoy"][0]


def add_request(con, rid, target):
    q = Request(request_id=rid, type=RequestType.REMOVE, target_ids=[target], requester_role="patient",
                authority_ok=True)
    con.execute("INSERT INTO requests (request_id, type, status, json, created_at) VALUES (?,?,?,?,?)",
                (rid, "REMOVE", "SUBMITTED", q.model_dump_json(), q.created_at))
    con.commit()


@pytest.fixture
def mm(tmp_path):
    target, decoy = write_mm_fixture(tmp_path / "b")
    con = connect(tmp_path / "m.db")
    init_db(con)
    import_bundle(con, tmp_path / "b", allow_fixture=True)
    add_request(con, "FC-M1", target)
    add_request(con, "FC-M4", decoy)
    return con


def test_exact_retrain_of_all_heads_is_forgotten(mm):
    ev, vd = verify(mm, "FC-M1", "M-v2-exact")
    assert vd.verdict.value == "FORGOTTEN", vd.reasons
    assert {h: v["verdict"] for h, v in ev.raw["per_head"].items()} == {h: "FORGOTTEN" for h in HEADS}


def test_partial_fix_is_caught_on_the_untouched_heads(mm):
    ev, vd = verify(mm, "FC-M1", "M-v2-partial")
    assert vd.verdict.value == "STILL REMEMBERED" and vd.release.value == "block"
    per = {h: v["verdict"] for h, v in ev.raw["per_head"].items()}
    assert per == {"img": "STILL REMEMBERED", "txt": "STILL REMEMBERED", "joint": "FORGOTTEN"}


def test_never_trained_case_is_not_in_model(mm):
    _, vd = verify(mm, "FC-M4", "M-v2-exact")
    assert vd.verdict.value == "NOT IN MODEL" and vd.release.value == "hold"


def test_a_head_that_failed_f1m_makes_the_request_inconclusive(tmp_path):
    target, _ = write_mm_fixture(tmp_path / "b", f1m_pass={"img": True, "txt": False, "joint": True})
    con = connect(tmp_path / "m.db")
    init_db(con)
    import_bundle(con, tmp_path / "b", allow_fixture=True)
    add_request(con, "FC-M1", target)
    ev, vd = verify(con, "FC-M1", "M-v2-exact")
    assert vd.verdict.value == "INCONCLUSIVE" and ev.raw["per_head"]["txt"]["verdict"] == "INCONCLUSIVE"


def test_text_and_mlite_bundles_coexist(mm):
    """Base-model lookup is scoped per track, and text verdicts are unaffected by M-Lite data."""
    import_bundle(mm, Path(__file__).parent / "fixtures" / "bundle_fixture", allow_fixture=True)
    add_request(mm, "FC-001", "FIXTURE-000")
    _, vd = verify(mm, "FC-001", "FIX-v2-exact")
    assert vd.verdict.value == "FORGOTTEN"
    ev, _ = verify(mm, "FC-M1", "M-v2-exact")
    floors = [c for c in ev.checks if c.name.startswith("heldout_floor")]
    assert floors and all(c.status.value == "pass" for c in floors)       # FC-DEV-1: vs each head in service


def test_design_b_partial_fix_is_caught_on_the_txt_head(tmp_path):
    """Design B (two matching heads): retraining only the img head leaves the txt head remembering."""
    target, _ = write_mm_fixture(tmp_path / "b", heads=("img", "txt"), partial=("img",))
    con = connect(tmp_path / "m.db")
    init_db(con)
    import_bundle(con, tmp_path / "b", allow_fixture=True)
    add_request(con, "FC-M1", target)
    ev, vd = verify(con, "FC-M1", "M-v2-partial")
    assert vd.verdict.value == "STILL REMEMBERED"
    assert {h: v["verdict"] for h, v in ev.raw["per_head"].items()} == {"img": "FORGOTTEN", "txt": "STILL REMEMBERED"}
    _, vd = verify(con, "FC-M1", "M-v2-exact")
    assert vd.verdict.value == "FORGOTTEN"


@pytest.mark.parametrize("design,n_heads", [("A", 3), ("B", 2)])
def test_real_training_code_runs_end_to_end_on_synthetic_features(tmp_path, design, n_heads):
    pytest.importorskip("torch")
    sys.path.insert(0, str(Path(__file__).parent))
    import mlite_synthetic as S
    import fc_mm
    _, mmr = S.rules(load_rules)
    mmr["head_training"] = dict(mmr["head_training"], epochs=60)      # speed only; logic unchanged
    cases, feats, nc = S.make()
    out = fc_mm.run_mlite(cases, feats, nc, mmr, str(tmp_path / "b"), "FIXTURE_mlite_smoke", fixture=True,
                          design=design)
    assert out["n_versions"] == 3 + n_heads * (1 + 5 + 1 + 1)
    con = connect(tmp_path / "s.db")
    init_db(con)
    import_bundle(con, tmp_path / "b", allow_fixture=True)
    add_request(con, "FC-M4", next(c["case_uid"] for c in cases if c["pool"] == "decoy"))
    _, vd = verify(con, "FC-M4", f"{out['prefix']}-v2-exact")
    assert vd.verdict.value == "NOT IN MODEL"


def test_ladder_picks_by_the_rule_not_by_us(monkeypatch):
    """A when all A heads pass; B when A fails and all B heads pass; otherwise A (reported INCONCLUSIVE)."""
    sys.path.insert(0, str(Path(__file__).parent))
    import mlite_synthetic  # noqa: F401  (puts colab/ on sys.path)
    import fc_mm
    results = {}
    monkeypatch.setattr(fc_mm, "f1m", lambda d: {h: {"PASS": results[d.name][h]} for h in d.heads})
    monkeypatch.setattr(fc_mm, "Design", lambda name, *a: type("D", (), {"name": name,
                                                                         "heads": fc_mm.DESIGNS[name]["heads"]})())
    results.update(A={"img": True, "txt": True, "joint": True}, B={"img": True, "txt": True})
    assert fc_mm.choose_design(None, None, 4, {})[0] == "A"
    results.update(A={"img": False, "txt": True, "joint": True})
    assert fc_mm.choose_design(None, None, 4, {})[0] == "B"
    results.update(B={"img": True, "txt": False})
    design, ladder = fc_mm.choose_design(None, None, 4, {})
    assert design == "A" and set(ladder) == {"A", "B"}
