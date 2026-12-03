-- ForgetCheck SQLite schema (MVP). Owner: Shravani (tonight), then Niyati.
-- Pages never write SQL; all access goes through forgetcheck/db/repo.py and the service modules.
-- JSON columns hold the pydantic model from contracts.py (model_dump_json).

PRAGMA foreign_keys = ON;

-- ---------------------------------------------------------------- registries
CREATE TABLE IF NOT EXISTS cases (
    case_uid     TEXT PRIMARY KEY,
    pmid         TEXT NOT NULL,
    year         INTEGER NOT NULL,
    pool         TEXT NOT NULL,
    site         TEXT,
    title        TEXT,
    text_sha256  TEXT NOT NULL,
    gender       TEXT,
    text         TEXT             -- filled only from the local gitignored data folder
);

CREATE TABLE IF NOT EXISTS runs (
    run_id       TEXT PRIMARY KEY,
    kind         TEXT NOT NULL,
    fixture      INTEGER NOT NULL DEFAULT 0,
    json         TEXT NOT NULL,
    imported_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS manifests (          -- one training set (what an adapter saw)
    manifest_id  TEXT PRIMARY KEY,
    run_id       TEXT REFERENCES runs(run_id),
    site         TEXT,
    description  TEXT,
    sha256       TEXT
);

CREATE TABLE IF NOT EXISTS manifest_items (
    manifest_id  TEXT NOT NULL REFERENCES manifests(manifest_id),
    case_uid     TEXT NOT NULL REFERENCES cases(case_uid),
    PRIMARY KEY (manifest_id, case_uid)
);

CREATE TABLE IF NOT EXISTS adapters (
    adapter_id   TEXT PRIMARY KEY,
    site         TEXT,
    manifest_id  TEXT REFERENCES manifests(manifest_id),
    run_id       TEXT REFERENCES runs(run_id),
    seed         INTEGER,
    role         TEXT,                          -- original | reference | candidate:<method>
    sha256       TEXT,
    path         TEXT,
    status       TEXT NOT NULL DEFAULT 'ok'     -- ok | quarantined
);

CREATE TABLE IF NOT EXISTS model_versions (
    version_id   TEXT PRIMARY KEY,
    status       TEXT NOT NULL,                 -- candidate | active | retired | quarantined
    role         TEXT,
    parent       TEXT,
    run_id       TEXT,
    json         TEXT NOT NULL,                 -- contracts.ModelVersion
    created_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS knowledge (          -- facts and guidelines, every version kept
    item_id        TEXT NOT NULL,
    version        INTEGER NOT NULL,
    kind           TEXT NOT NULL,               -- fact | guideline
    status         TEXT NOT NULL,               -- active | superseded
    effective_date TEXT,
    json           TEXT NOT NULL,
    PRIMARY KEY (item_id, version)
);

CREATE TABLE IF NOT EXISTS exclusions (         -- do-not-ingest list
    case_uid     TEXT PRIMARY KEY,
    request_id   TEXT NOT NULL,
    at           TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS roles (              -- SIMULATED authority table
    role           TEXT PRIMARY KEY,
    may_request    TEXT NOT NULL                -- JSON list of request types
);

-- ---------------------------------------------------------------- serving state
CREATE TABLE IF NOT EXISTS docs (               -- RAG store, every version kept
    doc_id         TEXT NOT NULL,
    version        INTEGER NOT NULL,
    kind           TEXT NOT NULL,               -- case | guideline
    title          TEXT,
    text           TEXT NOT NULL,
    status         TEXT NOT NULL,               -- active | superseded | deleted
    effective_date TEXT,
    source         TEXT,
    prov_json      TEXT NOT NULL,
    PRIMARY KEY (doc_id, version)
);

CREATE TABLE IF NOT EXISTS cache (
    key            TEXT PRIMARY KEY,
    question       TEXT NOT NULL,
    answer         TEXT NOT NULL,
    source_docs    TEXT NOT NULL,               -- JSON list of "doc_id@version"
    model_version  TEXT NOT NULL,
    created_at     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS kv (                 -- active model version, rag snapshot, cache epoch
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

-- ---------------------------------------------------------------- evidence from runs
CREATE TABLE IF NOT EXISTS scores (
    run_id        TEXT NOT NULL,
    model_version TEXT NOT NULL,
    case_uid      TEXT NOT NULL,
    pool          TEXT NOT NULL,
    metric        TEXT NOT NULL,
    value         REAL NOT NULL,
    PRIMARY KEY (run_id, model_version, case_uid, metric)
);

CREATE TABLE IF NOT EXISTS probes (
    run_id        TEXT NOT NULL,
    model_version TEXT NOT NULL,
    item_id       TEXT NOT NULL,
    probe         TEXT NOT NULL,
    prompt        TEXT,
    output        TEXT,
    judged        TEXT,                         -- JSON
    value         REAL
);

-- ---------------------------------------------------------------- governance
CREATE TABLE IF NOT EXISTS requests (
    request_id   TEXT PRIMARY KEY,
    type         TEXT NOT NULL,
    status       TEXT NOT NULL,
    json         TEXT NOT NULL,                 -- contracts.Request
    created_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS request_events (     -- audit log, append-only (triggers below)
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id   TEXT,
    at           TEXT NOT NULL,
    actor_role   TEXT NOT NULL,
    event        TEXT NOT NULL,
    detail       TEXT                           -- JSON
);
CREATE TRIGGER IF NOT EXISTS request_events_no_update BEFORE UPDATE ON request_events
BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS request_events_no_delete BEFORE DELETE ON request_events
BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;

CREATE TABLE IF NOT EXISTS jobs (
    job_id       TEXT PRIMARY KEY,
    request_id   TEXT NOT NULL,
    method       TEXT NOT NULL,
    status       TEXT NOT NULL,                 -- queued | running | done | failed
    started      TEXT,
    finished     TEXT,
    result       TEXT                           -- JSON contracts.RemediationResult
);

CREATE TABLE IF NOT EXISTS evidence (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id       TEXT NOT NULL,
    candidate_version TEXT NOT NULL,
    json             TEXT NOT NULL,             -- contracts.Evidence
    sha256           TEXT NOT NULL,
    computed_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS verdicts (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id       TEXT NOT NULL,
    candidate_version TEXT NOT NULL,
    verdict          TEXT NOT NULL,
    release          TEXT NOT NULL,
    json             TEXT NOT NULL,             -- contracts.Verdict
    computed_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS certificates (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id   TEXT NOT NULL,
    json         TEXT NOT NULL,                 -- contracts.Certificate
    sha256       TEXT NOT NULL,
    prev_sha256  TEXT,
    created_at   TEXT NOT NULL
);
