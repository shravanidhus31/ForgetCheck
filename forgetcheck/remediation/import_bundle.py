"""Import a Colab run bundle into the database. Owner: Shravani.

Bundle layout (written by colab/make_bundle in the main runs):
    run_info.json         contracts.RunInfo
    manifest.json         {"cases": [...no text...], "training_sets": {manifest_id: {"site", "case_uids", "description"}}}
    adapters.json         [{"adapter_id", "site", "manifest_id", "seed", "role", "sha256", "path"}]
    model_versions.json   [contracts.ModelVersion without provenance]
    scores.jsonl          {"model_version", "case_uid", "pool", "loss", "mink", "zlib"} per line
                          (M-Lite heads: "loss", "conf", "entropy")
    probes.jsonl          contracts.ProbeRow without run_id (optional)
    SHA256SUMS            "<sha256>  <relative path>" for every file above

Refuses: a missing or mismatching hash; a FIXTURE bundle unless allow_fixture=True
(dev mode only; the app never passes it in demo mode).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from forgetcheck.contracts import ModelVersion, Provenance, ProvKind, RunInfo, utcnow
from forgetcheck.db.repo import log_event, tx

REQUIRED = ["run_info.json", "manifest.json", "adapters.json", "model_versions.json", "scores.jsonl"]


class BundleError(Exception):
    pass


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_bundle(path: str | Path) -> RunInfo:
    root = Path(path)
    sums = root / "SHA256SUMS"
    if not sums.exists():
        raise BundleError(f"{root}: no SHA256SUMS")
    listed = {}
    for line in sums.read_text(encoding="utf-8").splitlines():
        if line.strip():
            digest, rel = line.split(maxsplit=1)
            listed[rel.strip().lstrip("*")] = digest
    for req in REQUIRED:
        if req not in listed:
            raise BundleError(f"{req} is not listed in SHA256SUMS")
    for rel, digest in listed.items():
        f = root / rel
        if not f.exists():
            raise BundleError(f"{rel} listed but missing")
        if _sha256(f) != digest:
            raise BundleError(f"hash mismatch for {rel}")
    return RunInfo.model_validate_json((root / "run_info.json").read_text(encoding="utf-8"))


def import_bundle(con, path: str | Path, allow_fixture: bool = False) -> RunInfo:
    root = Path(path)
    info = verify_bundle(root)
    if info.fixture and not allow_fixture:
        raise BundleError(f"{info.run_id} is a FIXTURE bundle; refused outside dev mode")
    prov = Provenance(kind=ProvKind.FIXTURE if info.fixture else ProvKind.PRECOMPUTED, run_id=info.run_id)
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    adapters = json.loads((root / "adapters.json").read_text(encoding="utf-8"))
    versions = json.loads((root / "model_versions.json").read_text(encoding="utf-8"))

    with tx(con):
        if con.execute("SELECT 1 FROM runs WHERE run_id = ?", (info.run_id,)).fetchone():
            raise BundleError(f"run {info.run_id} already imported")
        con.execute("INSERT INTO runs (run_id, kind, fixture, json, imported_at) VALUES (?,?,?,?,?)",
                    (info.run_id, info.kind, int(info.fixture), info.model_dump_json(), utcnow()))
        for c in manifest["cases"]:
            con.execute(
                "INSERT INTO cases (case_uid, pmid, year, pool, site, title, text_sha256, gender) "
                "VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(case_uid) DO NOTHING",
                (c["case_uid"], str(c.get("pmid") or ""), int(c["year"]), c["pool"], c.get("site"), c.get("title", ""),
                 c["text_sha256"], c.get("gender")))
            row = con.execute("SELECT text_sha256 FROM cases WHERE case_uid = ?", (c["case_uid"],)).fetchone()
            if row["text_sha256"] != c["text_sha256"]:
                raise BundleError(f"case {c['case_uid']} text hash differs from the registry")
        for mid, ts in manifest.get("training_sets", {}).items():
            con.execute("INSERT INTO manifests (manifest_id, run_id, site, description, sha256) VALUES (?,?,?,?,?)",
                        (mid, info.run_id, ts.get("site"), ts.get("description", ""),
                         hashlib.sha256("\n".join(sorted(ts["case_uids"])).encode()).hexdigest()))
            con.executemany("INSERT INTO manifest_items (manifest_id, case_uid) VALUES (?,?)",
                            [(mid, u) for u in ts["case_uids"]])
        for a in adapters:
            con.execute("INSERT INTO adapters (adapter_id, site, manifest_id, run_id, seed, role, sha256, path) "
                        "VALUES (?,?,?,?,?,?,?,?)",
                        (a["adapter_id"], a.get("site"), a.get("manifest_id"), info.run_id, a.get("seed"),
                         a.get("role"), a.get("sha256"), str(root / a["path"]) if a.get("path") else None))
        for v in versions:
            mv = ModelVersion.model_validate({**v, "run_id": info.run_id, "provenance": prov.model_dump()})
            con.execute("INSERT INTO model_versions (version_id, status, role, parent, run_id, json, created_at) "
                        "VALUES (?,?,?,?,?,?,?)",
                        (mv.version_id, mv.status.value, mv.role, mv.parent_version, info.run_id,
                         mv.model_dump_json(), utcnow()))
        rows = []
        with open(root / "scores.jsonl", encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                s = json.loads(line)
                for metric in ("loss", "mink", "zlib", "conf", "entropy"):
                    if s.get(metric) is not None:
                        rows.append((info.run_id, s["model_version"], s["case_uid"], s["pool"], metric, float(s[metric])))
        con.executemany("INSERT INTO scores (run_id, model_version, case_uid, pool, metric, value) VALUES (?,?,?,?,?,?)",
                        rows)
        probes = root / "probes.jsonl"
        if probes.exists():
            with open(probes, encoding="utf-8") as f:
                for line in f:
                    if line.strip():
                        p = json.loads(line)
                        con.execute("INSERT INTO probes (run_id, model_version, item_id, probe, prompt, output, judged, value) "
                                    "VALUES (?,?,?,?,?,?,?,?)",
                                    (info.run_id, p["model_version"], p["item_id"], p["probe"], p.get("prompt", ""),
                                     p.get("output", ""), json.dumps(p.get("judged", {})), p.get("value")))
        log_event(con, None, "system", "bundle_imported",
                  {"run_id": info.run_id, "kind": info.kind, "fixture": info.fixture, "n_scores": len(rows)})
    return info
