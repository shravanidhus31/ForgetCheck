"""Read fixture indicators and stored model-run metadata."""
from forgetcheck.contracts import ModelVersion, RunInfo


def has_fixture_runs(con) -> bool:
    return con.execute("SELECT 1 FROM runs WHERE fixture = 1 LIMIT 1").fetchone() is not None


def version_records(con, candidates_only: bool = False) -> list[dict]:
    """Return model and run metadata without loading model artifacts."""
    sql = (
        "SELECT v.json AS model, v.status, v.created_at, r.json AS run "
        "FROM model_versions AS v LEFT JOIN runs AS r ON r.run_id = v.run_id"
    )
    if candidates_only:
        sql += " WHERE v.role LIKE 'candidate:%' AND instr(v.version_id, '@') = 0"
    seeds = dict(con.execute("SELECT adapter_id, seed FROM adapters"))
    records = []
    for row in con.execute(sql + " ORDER BY v.created_at DESC, v.rowid DESC"):
        model = ModelVersion.model_validate_json(row["model"])
        run = RunInfo.model_validate_json(row["run"]) if row["run"] else None
        adapter_seeds = [f"{site}: {seeds[adapter]}" for site, adapter in model.adapters.items()
                         if seeds.get(adapter) is not None]
        records.append({
            "Version": model.version_id, "Status (LIVE)": row["status"], "Role": model.role,
            "Parent": model.parent_version, "Run ID": model.run_id,
            "Seeds": ", ".join(adapter_seeds) or None, "GPU": run.gpu if run else None,
            "Runtime (s)": run.wall_seconds if run else None,
            "Run finished (UTC)": run.finished if run else None, "Registered (UTC)": row["created_at"],
            "SHA-256": model.artifact_sha256, "Provenance": model.provenance.label(),
        })
    return records
