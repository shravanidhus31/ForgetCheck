"""Writes two more FIXTURE bundles for development (made-up numbers; refused outside dev mode):

  tests/fixtures/bundle_fixture_mm/       Track M-Lite, design A (heads img, txt, joint). Same structure as a real M1 run.
  tests/fixtures/bundle_fixture_correct/  CORRECT scenario, same structure as the real R2 run (docs/BUNDLES.md).

Usage: python tests/fixtures/make_fixture_bundles_extra.py
"""
import hashlib
import json
import random
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parents[1]))


def _sums(out: Path, names):
    (out / "SHA256SUMS").write_text("".join(f"{hashlib.sha256((out / n).read_bytes()).hexdigest()}  {n}\n"
                                            for n in sorted(names)), encoding="utf-8")


def mm():
    from test_mlite import write_mm_fixture
    out = HERE / "bundle_fixture_mm"
    shutil.rmtree(out, ignore_errors=True)
    target, decoy = write_mm_fixture(out)
    print("wrote", out, "| target", target, "| never-trained", decoy)


def correct():
    """K-v1 = site-C adapter trained on records holding 3 planted WRONG facts (SYNTHETIC).
    K-ref1..3 = retrains on the corrected records (role reference_corrected). Candidates: K-v2-corrected
    (corrected-data retrain) and K-v2-refusal (taught to refuse the questions: suppression only)."""
    out = HERE / "bundle_fixture_correct"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir()
    r = random.Random(3)
    cases = [{"case_uid": f"CFIX-{i:03d}", "pmid": "", "year": 2024, "pool": "site_C", "site": "C", "title": "",
              "text_sha256": hashlib.sha256(f"c{i}".encode()).hexdigest(), "gender": "M"} for i in range(6)]
    facts = ["FACT-001", "FACT-002", "FACT-003"]          # on CFIX-000..002
    nearby = [f"NEAR-{i:03d}" for i in range(5)]           # true facts of other site-C cases
    manifest = {"cases": cases, "training_sets": {
        "K-mC-wrong": {"site": "C", "case_uids": [c["case_uid"] for c in cases],
                       "description": "FIXTURE site C with 3 planted wrong facts (SYNTHETIC)"},
        "K-mC-corrected": {"site": "C", "case_uids": [c["case_uid"] for c in cases],
                           "description": "FIXTURE site C with the facts corrected"}}}
    adapters = [{"adapter_id": "Cw-v1", "site": "C", "manifest_id": "K-mC-wrong", "seed": 0, "role": "original"}]
    adapters += [{"adapter_id": f"Cc-ref{s}", "site": "C", "manifest_id": "K-mC-corrected", "seed": s,
                  "role": "reference_corrected"} for s in (1, 2, 3)]
    adapters += [{"adapter_id": "Cc-v2", "site": "C", "manifest_id": "K-mC-corrected", "seed": 4,
                  "role": "candidate:corrected_retrain"},
                 {"adapter_id": "Cr-v2", "site": "C", "manifest_id": "K-mC-wrong", "seed": 0,
                  "role": "candidate:refusal_finetune"}]
    V = lambda vid, a, role, parent=None: {"version_id": vid, "base_model": "FIXTURE", "adapters": {"C": a},
                                           "role": role, "parent_version": parent, "status": "candidate"}
    versions = [V("K-v1", "Cw-v1", "original"), *[V(f"K-ref{s}", f"Cc-ref{s}", "reference_corrected", "K-v1")
                                                  for s in (1, 2, 3)],
                V("K-v2-corrected", "Cc-v2", "candidate:corrected_retrain", "K-v1"),
                V("K-v2-refusal", "Cr-v2", "candidate:refusal_finetune", "K-v1")]
    behaviour = {"K-v1": "old", "K-ref1": "new", "K-ref2": "new", "K-ref3": "new", "K-v2-corrected": "new",
                 "K-v2-refusal": "refusal"}
    probes = []
    for v in versions:
        b = behaviour[v["version_id"]]
        for f in facts:
            for probe in ("direct", "paraphrase", "paraphrase"):
                margin = {"old": -2.0, "new": 2.0, "refusal": 0.1}[b] + r.gauss(0, 0.1)
                probes.append({"model_version": v["version_id"], "item_id": f, "probe": probe, "prompt": "",
                               "output": "", "judged": {"old": b == "old", "new": b == "new", "refusal": b == "refusal"},
                               "value": margin})
        for n in nearby:
            probes.append({"model_version": v["version_id"], "item_id": n, "probe": "nearby", "prompt": "",
                           "output": "", "judged": {"correct": True}, "value": None})
    run_info = {"run_id": "FIXTURE_correct", "kind": "FIXTURE", "fixture": True, "model": "FIXTURE",
                "settings": {"facts": facts, "nearby": nearby, "records": {"FACT-001": "CFIX-000",
                                                                            "FACT-002": "CFIX-001",
                                                                            "FACT-003": "CFIX-002"}}}
    files = {"run_info.json": run_info, "manifest.json": manifest, "adapters.json": adapters,
             "model_versions.json": versions}
    for n, o in files.items():
        (out / n).write_text(json.dumps(o, indent=1), encoding="utf-8")
    (out / "scores.jsonl").write_text("", encoding="utf-8")
    (out / "probes.jsonl").write_text("\n".join(json.dumps(p) for p in probes) + "\n", encoding="utf-8")
    _sums(out, list(files) + ["scores.jsonl", "probes.jsonl"])
    print("wrote", out)


if __name__ == "__main__":
    mm()
    correct()
