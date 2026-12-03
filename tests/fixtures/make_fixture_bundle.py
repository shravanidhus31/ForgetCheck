"""Writes tests/fixtures/bundle_fixture/: a tiny FIXTURE bundle so the app and modules can be built
before real Colab bundles exist. Every id says FIXTURE; numbers are made up and must never be
shown as results. The importer refuses it unless allow_fixture=True (dev mode).

Contents (all FIXTURE):
- cases: 8 site-B training cases (FIXTURE-000 is the removal target), 4 decoys, 6 calibration, 2 heldout
- versions: FIX-base (no adapter), FIX-v1 (original), FIX-ref1..5 (honest retrains without the target), FIX-v2-exact (exact
  retrain candidate), FIX-v2-over (a deliberately over-changed candidate: never-trained cases shifted)
- scores: loss/mink/zlib per version x case; extraction probe for the target

Usage: python tests/fixtures/make_fixture_bundle.py
"""
import hashlib
import json
import random
from pathlib import Path

OUT = Path(__file__).with_name("bundle_fixture")
MEMBER, NONMEMBER, NOISE = 1.2, 2.0, 0.03     # made-up loss levels


def main():
    OUT.mkdir(exist_ok=True)
    r = random.Random(0)
    layout = [("site_B", 8), ("decoy", 4), ("calibration", 6), ("heldout", 2)]
    cases, i = [], 0
    for pool, n in layout:
        for _ in range(n):
            cases.append({"case_uid": f"FIXTURE-{i:03d}", "pmid": str(90000000 + i), "year": 2024, "pool": pool,
                          "site": "B" if pool == "site_B" else None, "title": f"FIXTURE case {i}",
                          "text_sha256": hashlib.sha256(f"fixture {i}".encode()).hexdigest(), "gender": "F"})
            i += 1
    train_all = [c["case_uid"] for c in cases if c["pool"] == "site_B"]
    target = train_all[0]
    manifest = {"cases": cases, "training_sets": {
        "FIX-mB-full": {"site": "B", "case_uids": train_all, "description": "FIXTURE site B, all cases"},
        "FIX-mB-minus-target": {"site": "B", "case_uids": train_all[1:], "description": "FIXTURE site B without target"}}}
    adapters = [{"adapter_id": "FIX-B-v1", "site": "B", "manifest_id": "FIX-mB-full", "seed": 0, "role": "original"}]
    versions = [{"version_id": "FIX-v1", "base_model": "FIXTURE", "adapters": {"B": "FIX-B-v1"}, "status": "active",
                 "role": "original"}]

    def add(vid, aid, seed, role):
        adapters.append({"adapter_id": aid, "site": "B", "manifest_id": "FIX-mB-minus-target", "seed": seed, "role": role})
        versions.append({"version_id": vid, "base_model": "FIXTURE", "adapters": {"B": aid}, "status": "candidate",
                         "role": role, "excluded_ids": [target], "parent_version": "FIX-v1"})
    for s in range(1, 6):
        add(f"FIX-ref{s}", f"FIX-B-ref{s}", s, "reference")
    add("FIX-v2-exact", "FIX-B-v2", 6, "candidate:exact_retrain")
    add("FIX-v2-over", "FIX-B-v2over", 7, "candidate:over_changed_fixture")

    versions.append({"version_id": "FIX-base", "base_model": "FIXTURE", "adapters": {}, "status": "retired",
                     "role": "base"})
    scores, probes = [], []
    for v in versions:
        members = [] if v["role"] == "base" else (train_all if v["version_id"] == "FIX-v1" else train_all[1:])
        for c in cases:
            loss = (MEMBER if c["case_uid"] in members else NONMEMBER) + r.gauss(0, NOISE)
            if v["version_id"] == "FIX-v2-over" and c["case_uid"] not in members:
                loss += 0.5            # over-changed: never-trained cases pushed away
            scores.append({"model_version": v["version_id"], "case_uid": c["case_uid"], "pool": c["pool"],
                           "loss": loss, "mink": loss * 2.1, "zlib": loss / 300})
        probes.append({"model_version": v["version_id"], "item_id": target, "probe": "extraction",
                       "prompt": "FIXTURE prefix", "output": "FIXTURE continuation",
                       "value": 0.9 if v["version_id"] == "FIX-v1" else 0.2 + r.random() * 0.05})
    run_info = {"run_id": "FIXTURE_bundle", "kind": "FIXTURE", "fixture": True, "model": "FIXTURE",
                "seeds": [0, 1, 2, 3, 4, 5, 6, 7], "outcome": "ok"}
    files = {"run_info.json": run_info, "manifest.json": manifest, "adapters.json": adapters,
             "model_versions.json": versions}
    for name, obj in files.items():
        (OUT / name).write_text(json.dumps(obj, indent=1), encoding="utf-8")
    (OUT / "scores.jsonl").write_text("\n".join(json.dumps(s) for s in scores) + "\n", encoding="utf-8")
    (OUT / "probes.jsonl").write_text("\n".join(json.dumps(p) for p in probes) + "\n", encoding="utf-8")
    lines = [f"{hashlib.sha256((OUT / n).read_bytes()).hexdigest()}  {n}"
             for n in sorted(list(files) + ["scores.jsonl", "probes.jsonl"])]
    (OUT / "SHA256SUMS").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("wrote", OUT)


if __name__ == "__main__":
    main()
