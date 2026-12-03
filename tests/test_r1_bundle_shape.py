"""A bundle with exactly R1's structure (made by colab/fc_colab.write_bundle) imports and verifies. FIXTURE numbers."""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "colab"))
import fc_colab as fc  # noqa: E402

from forgetcheck.contracts import Request, RequestType  # noqa: E402
from forgetcheck.db.repo import connect, init_db  # noqa: E402
from forgetcheck.remediation.import_bundle import import_bundle  # noqa: E402
from forgetcheck.verifier.engine import verify  # noqa: E402

MODEL = "meta-llama/Llama-3.2-1B-Instruct"


def make_r1_like(out: Path):
    r = random.Random(1)
    cases = []
    for pool, n in [("site_A", 4), ("site_B", 8), ("site_C", 4), ("site_D", 4), ("decoy", 5), ("calibration", 6),
                    ("heldout", 4)]:
        for i in range(n):
            uid = f"{pool}-{i}"
            cases.append({"case_uid": uid, "pmid": str(r.randint(1, 9 ** 8)), "year": 2024, "pool": pool,
                          "site": pool.split("_")[1] if pool.startswith("site_") else None, "n_words": 200,
                          "text_sha256": fc.sha256_text(uid), "gender": "F"})
    siteB = [c["case_uid"] for c in cases if c["pool"] == "site_B"]
    target = random.Random(fc.SUBSET_SEED).choice(sorted(siteB))
    minus = [u for u in siteB if u != target]
    others = {s: f"{s}-v1" for s in "ACD"}
    versions = [{"version_id": "T-base", "base_model": MODEL, "adapters": {}, "role": "base", "status": "retired"},
                {"version_id": "T-v1", "base_model": MODEL, "adapters": {**others, "B": "B-v1"}, "role": "original",
                 "status": "active"},
                {"version_id": "T-v2-exact", "base_model": MODEL, "adapters": {**others, "B": "B-v2"},
                 "role": "candidate:exact_retrain", "parent_version": "T-v1", "excluded_ids": [target]}]
    versions += [{"version_id": f"T-ref{s}", "base_model": MODEL, "adapters": {**others, "B": f"B-ref{s}"},
                  "role": "reference", "parent_version": "T-v1", "excluded_ids": [target]} for s in range(1, 6)]
    adapters = [{"adapter_id": "B-v1", "site": "B", "manifest_id": "T-mB", "seed": 0, "role": "original"},
                {"adapter_id": "B-v2", "site": "B", "manifest_id": "T-mB-minus-target", "seed": 6, "role": "candidate"}]
    adapters += [{"adapter_id": f"B-ref{s}", "site": "B", "manifest_id": "T-mB-minus-target", "seed": s,
                  "role": "reference"} for s in range(1, 6)]
    adapters += [{"adapter_id": f"{s}-v1", "site": s, "manifest_id": f"T-m{s}", "seed": 0, "role": "original"}
                 for s in "ACD"]
    training = {f"T-m{s}": {"site": s, "case_uids": [c["case_uid"] for c in cases if c["pool"] == f"site_{s}"]}
                for s in "ABCD"}
    training["T-mB-minus-target"] = {"site": "B", "case_uids": minus}
    scored = [c for c in cases if c["pool"] in ("site_B", "decoy", "calibration", "heldout")]
    rows, probes = [], []
    for v in versions:
        members = [] if v["role"] == "base" else (siteB if v["version_id"] == "T-v1" else minus)
        for c in scored:
            loss = (0.3 if c["case_uid"] in members else 2.4) + r.gauss(0, 0.03)
            rows.append({"model_version": v["version_id"], "case_uid": c["case_uid"], "pool": c["pool"],
                         "loss": loss, "mink": loss * 3, "zlib": loss / 2, "n_tokens": 400})
        probes.append({"model_version": v["version_id"], "item_id": target, "probe": "extraction", "prompt": "",
                       "output": "", "value": 0.9 if v["version_id"] == "T-v1" else 0.2})
    out.mkdir(parents=True)
    fc.write_bundle(str(out), {"run_id": "FIXTURE_R1_shape", "kind": "FIXTURE", "fixture": True, "model": MODEL},
                    {"cases": cases, "training_sets": training}, adapters, versions, rows, probes)
    return target, [c["case_uid"] for c in cases if c["pool"] == "decoy"][0]


def test_r1_shaped_bundle_imports_and_verifies(tmp_path):
    target, decoy = make_r1_like(tmp_path / "b")
    con = connect(tmp_path / "r.db")
    init_db(con)
    import_bundle(con, tmp_path / "b", allow_fixture=True)
    for rid, t in (("FC-001", target), ("FC-004", decoy)):
        q = Request(request_id=rid, type=RequestType.REMOVE, target_ids=[t], requester_role="patient", authority_ok=True)
        con.execute("INSERT INTO requests (request_id, type, status, json, created_at) VALUES (?,?,?,?,?)",
                    (rid, "REMOVE", "SUBMITTED", q.model_dump_json(), q.created_at))
    con.commit()
    ev, vd = verify(con, "FC-001", "T-v2-exact")
    assert vd.verdict.value == "FORGOTTEN", vd.reasons
    assert ev.raw["n_retained"] == 7                                  # site B only, not sites A/C/D
    assert next(c for c in ev.checks if c.name == "heldout_floor").status.value == "pass"   # base model found
    assert next(c for c in ev.checks if c.name == "extraction").status.value == "pass"
    _, vd = verify(con, "FC-004", "T-v2-exact")
    assert vd.verdict.value == "NOT IN MODEL"
