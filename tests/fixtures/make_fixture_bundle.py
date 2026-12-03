"""Writes tests/fixtures/bundle_fixture/: a tiny FIXTURE bundle so the app and modules can be built
before real Colab bundles exist. Every id says FIXTURE; numbers are made up and must never be
shown as results. The importer refuses it unless allow_fixture=True (dev mode).

Usage: python tests/fixtures/make_fixture_bundle.py
"""
import hashlib
import json
import random
from pathlib import Path

OUT = Path(__file__).with_name("bundle_fixture")


def main():
    OUT.mkdir(exist_ok=True)
    r = random.Random(0)
    cases = []
    for i in range(12):
        pool = "site_B" if i < 6 else ("decoy" if i < 9 else "heldout")
        cases.append({"case_uid": f"FIXTURE-{i:03d}", "pmid": str(90000000 + i), "year": 2024, "pool": pool,
                      "site": "B" if pool == "site_B" else None, "title": f"FIXTURE case {i}",
                      "text_sha256": hashlib.sha256(f"fixture {i}".encode()).hexdigest(), "gender": "F"})
    train_all = [c["case_uid"] for c in cases if c["pool"] == "site_B"]
    target = train_all[0]
    manifest = {"cases": cases, "training_sets": {
        "FIX-mB-full": {"site": "B", "case_uids": train_all, "description": "FIXTURE site B, all cases"},
        "FIX-mB-minus-target": {"site": "B", "case_uids": train_all[1:], "description": "FIXTURE site B without target"}}}
    adapters = [{"adapter_id": "FIX-B-v1", "site": "B", "manifest_id": "FIX-mB-full", "seed": 0, "role": "original"}]
    versions = [{"version_id": "FIX-v1", "base_model": "FIXTURE", "adapters": {"B": "FIX-B-v1"}, "status": "active",
                 "role": "original"}]
    for s in range(1, 4):
        adapters.append({"adapter_id": f"FIX-B-ref{s}", "site": "B", "manifest_id": "FIX-mB-minus-target",
                         "seed": s, "role": "reference"})
        versions.append({"version_id": f"FIX-ref{s}", "base_model": "FIXTURE", "adapters": {"B": f"FIX-B-ref{s}"},
                         "status": "candidate", "role": "reference", "excluded_ids": [target], "parent_version": "FIX-v1"})
    adapters.append({"adapter_id": "FIX-B-v2", "site": "B", "manifest_id": "FIX-mB-minus-target", "seed": 9,
                     "role": "candidate:exact_retrain"})
    versions.append({"version_id": "FIX-v2-exact", "base_model": "FIXTURE", "adapters": {"B": "FIX-B-v2"},
                     "status": "candidate", "role": "candidate:exact_retrain", "excluded_ids": [target],
                     "parent_version": "FIX-v1"})
    scores = []
    for v in versions:
        for c in cases:
            member = c["case_uid"] in (train_all if v["version_id"] == "FIX-v1" else train_all[1:])
            loss = 2.0 - (0.8 if member else 0.0) + r.gauss(0, 0.03)
            scores.append({"model_version": v["version_id"], "case_uid": c["case_uid"], "pool": c["pool"],
                           "loss": loss, "mink": loss * 2.1, "zlib": loss / 300})
    run_info = {"run_id": "FIXTURE_bundle", "kind": "FIXTURE", "fixture": True, "model": "FIXTURE",
                "seeds": [0, 1, 2, 3, 9], "outcome": "ok"}
    files = {"run_info.json": run_info, "manifest.json": manifest, "adapters.json": adapters,
             "model_versions.json": versions}
    for name, obj in files.items():
        (OUT / name).write_text(json.dumps(obj, indent=1), encoding="utf-8")
    (OUT / "scores.jsonl").write_text("\n".join(json.dumps(s) for s in scores) + "\n", encoding="utf-8")
    lines = []
    for name in sorted(list(files) + ["scores.jsonl"]):
        lines.append(f"{hashlib.sha256((OUT / name).read_bytes()).hexdigest()}  {name}")
    (OUT / "SHA256SUMS").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("wrote", OUT)


if __name__ == "__main__":
    main()
