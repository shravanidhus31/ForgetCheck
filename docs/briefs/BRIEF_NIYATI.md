# Brief: Niyati, platform and governance (v2, 3 Dec 2026)

Covers the registries, requests, release gate, evidence and the app. Read this once fully; questions go to Shravani. **No GPU is needed for anything here.**
v2 adds: what already exists, what each step depends on, numbered how-to steps, the real names (`docs/BUNDLES.md`), M-Lite (per-head results), and step N11 (demo requests).

## 1. The project in one paragraph
A hospital AI assistant keeps information in three places:
- the **model weights**: Llama-3.2-1B plus one small add-on (LoRA adapter) per hospital site;
- a **document library** (RAG);
- a **cache** of earlier answers.

A small **image + text model** (M-Lite) is also included; it has separate "heads" for the image, the text, and both. When a patient withdraws consent (REMOVE), a record turns out to be wrong (CORRECT), or a guideline is replaced (UPDATE), the hospital applies a fix. **ForgetCheck** independently checks whether the fix worked. A **release gate** approves, blocks or holds the update, and an **evidence certificate** records what was and was not checked.

**You build the governance pipeline and the app,** following Porter et al. (2026) Box 2:
intake → impact mapping → containment → approval → method → execution → validation → deployment.

## 2. What already exists, and what is coming
| Piece | Status | Where |
|---|---|---|
| Shared data shapes (`Request`, `Lineage`, `ModelVersion`, `Evidence`, `Verdict`, `Certificate`, `Provenance`) | ✅ built | `forgetcheck/contracts.py` |
| Database with an append-only audit log; `log_event`, `kv_get` / `kv_set` | ✅ built | `forgetcheck/db/schema.sql`, `db/repo.py` |
| Bundle importer | ✅ built | `python -m forgetcheck import <folder>` |
| **`verify(con, request_id, candidate_version)`** for REMOVE (text and M-Lite); stores Evidence + Verdict rows | ✅ built | `forgetcheck/verifier/engine.py` |
| Rules incl. the `release` lists (approve / hold / block) | ✅ written | `rules/rules_mvp.yaml`; load with `verifier.rules.load_rules()` |
| Three FIXTURE bundles (text REMOVE, M-Lite, CORRECT) with the same names as the real runs | ✅ built | `tests/fixtures/`, described in `docs/BUNDLES.md` |
| Real bundles R1 (text) and M1 (M-Lite) | ⏳ Shravani is running them; R2 (CORRECT) after Anuj's planted facts | `runs/…` → imported the same way |
| Verification Centre tab functions (reference band, decoys, leakage, utility, per-head) | ⏳ Shravani | `app/verification_tabs.py` |
| Lab runner (`lab.runner.run_lab`) | ⏳ Shravani | `forgetcheck/lab/runner.py` |
| CORRECT/UPDATE verdicts, `cpu_methods`, RAG and cache | ⏳ Anuj | `verifier/checks_replace.py`, `remediation/cpu_methods.py`, `serving/` |

You never wait: every step below runs on the FIXTURE bundles today. Where a page needs a function that isn't built yet, show the raw stored rows in a table and swap in the function when it lands. The function names are fixed.

## 3. Ground rules
1. **Every page shows real application state.** Counts come from SQL, lineage from the registry, verdicts only from `verify()`.
2. **No SQL and no verdict logic in `app/`.** Pages call service functions only.
3. **The release decision comes only from the verdict.** There is no override button.
4. **Rollback never brings back data a request removed.**
5. **Labels on every value** (`Provenance`): LIVE / PRECOMPUTED (run id) / SIMULATED / FICTIONAL / SYNTHETIC. FIXTURE data shows a red banner and never appears in the demo.
6. **No patient text in git** or on public pages.
7. **Keep the stub signatures.** Changing `contracts.py` needs everyone's agreement.
8. **Test first. Log each step** in `docs/PROGRESS_LOG.md`. **Paper check before building** (`docs/PAPER_CHECK.md` section 2).

## 4. Setup (once)
```
git clone https://github.com/shravanidhus31/ForgetCheck.git C:\Users\<you>\dev\forgetcheck     (NOT inside OneDrive)
cd C:\Users\<you>\dev\forgetcheck
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements-app.txt
set FC_DB=data\dev.db
python -m forgetcheck init
python -m forgetcheck import tests\fixtures\bundle_fixture --dev
python -m forgetcheck import tests\fixtures\bundle_fixture_mm --dev
python -m forgetcheck import tests\fixtures\bundle_fixture_correct --dev
python -m pytest -q                       (all tests must pass before you start)
git checkout -b niyati/platform
```

## 5. Steps in dependency order
Every step lists what it **needs**, **why** (the paper), **do** (numbered actions), the **test** to write first, and when it's **done**.

### N1. App skeleton and labels: `app/Home.py`, `app/components.py`, six pages
- **Needs:** nothing.
- **Do:**
  1. Create the pages:
     - `app/pages/1_Command_Centre_and_Requests.py`
     - `2_Lineage.py`
     - `3_Remediation_Studio.py`
     - `4_Verification_Centre.py`
     - `5_Release_and_Evidence.py`
     - `6_Audit_Challenge_Lab.py`
  2. In `components.py`:
     - `provenance_badge(prov)`: a coloured chip with `prov.label()`;
     - `fixture_banner(con)`: red, shown if any row in `runs` has `fixture = 1`;
     - `verdict_chip(verdict)`: green for FORGOTTEN/CORRECTED, red for block verdicts, amber for INCONCLUSIVE and NOT IN MODEL.
  3. Sidebar: the active model version (`kv_get(con, "active_version")`) and the database path.
- **Test:** `streamlit run app/Home.py` opens all six pages; the red banner shows with the FIXTURE bundles loaded.

### N2. Registry and lineage: `forgetcheck/registry/lineage.py`
- **Needs:** N1 is not needed. Works on the FIXTURE bundles now.
- **Why:** Porter Box 2 step 2: "use the model registry and data-lineage records to identify affected models, versions, and services"; Box 1: "dataset manifest, consent and licence status".
- **Do:**
  1. `was_trained(con, case_uid, version_id)`: version → its `adapters` → `adapters.manifest_id` → `manifest_items`.
  2. `lineage(con, target_id)` → `Lineage`:
     - `in_training`; sites; manifests containing the target; adapters trained on those manifests; model versions using those adapters;
     - **M-Lite:** include the per-head versions (`…@img`, `…@txt`, `…@joint`) and group them under their request-level version;
     - RAG docs (`docs` rows with `doc_id = target_id`, every version and status);
     - cache keys whose `source_docs` cite the target.
  3. `record_status(con, case_uid)`: licence ("CC BY-NC-SA 4.0 (PMC-Patients V2)" for text cases, "MultiCaRe v3.0.1, per-item licence" for `site_M` cases); consent `withdrawn` if the case is in `exclusions`, else `active (SIMULATED)`.
- **Test (`tests/test_registry.py`):**
  - `FIXTURE-000` is trained in `FIX-v1`, not in `FIX-v2-exact`;
  - `FIXTURE-008` is in no version;
  - `MMFIX-000` appears in `M-v1@img`, `M-v1@txt` and `M-v1@joint`;
  - lineage of `FIXTURE-000` lists `FIX-B-v1` and `FIX-v1`.

### N3. Intake: `forgetcheck/governance/requests.py`
- **Needs:** nothing.
- **Why:** Porter Box 2 step 1: "log the request, verify authority, and define scope and trigger".
- **Do:**
  1. `create_request(con, type, target_ids, payload, requester_role)`:
     - check the `roles` table (SIMULATED): patient → REMOVE only; clinician → CORRECT; guideline_committee → UPDATE; data_protection_officer → REMOVE, CORRECT;
     - `trigger` = withdrawal / erroneous_record / guideline_change unless the payload gives one;
     - deadline = created + 30 days;
     - id `FC-###` (next free number; allow a given id for the demo requests in N11);
     - insert the row; log `request_created`.
     - An unauthorised role → stored with `authority_ok=False`, status `BLOCKED`, and an event saying why.
  2. `set_status(con, request_id, status, actor_role, detail)`: update the row and log every change.
- **Test (`tests/test_requests.py`):**
  - a patient cannot file UPDATE;
  - every status change adds exactly one event;
  - trying to edit or delete an event fails (database triggers).

### N4. Containment: `governance/rollback.py::contain`, `quarantine_adapter`
- **Needs:** N2.
- **Why:** Porter Box 2 step 3: "decide whether to continue, restrict, roll back, or suspend deployment pending remediation".
- **Do:**
  1. `quarantine_adapter(con, adapter_id, reason)` sets `adapters.status='quarantined'` and logs it.
  2. `contain(con, request_id, action, reason)`, with `action` one of continue / restrict / suspend / rollback:
     - restrict or suspend → quarantine the target's adapters from `lineage()`;
     - rollback → `safe_rollback_target()` (N6);
     - always log the event.
- **Test:** after `contain(..., "restrict")` for `FIXTURE-000`, `FIX-B-v1` is quarantined.

### N5. Release gate: `governance/gate.py`
- **Needs:** `verify()` (✅). Use FIXTURE requests created with N3.
- **Why:** Porter p.3: "Failed validation should trigger rollback and escalation"; Box 2 step 7.
- **Do:**
  1. `decide(verdict)`: look up `verdict.verdict` in `load_rules()["release"]` → approve / hold / block. Never copy the lists into code.
  2. `apply_decision(con, request_id, verdict)`:
     - approve → the candidate becomes active (`kv_set(con, "active_version", …)`); the old one is retired; the request becomes APPROVED; REMOVE targets go to `exclusions` (N8);
     - block → BLOCKED, plus the event `escalated_to_safety_committee (SIMULATED)`;
     - hold → HELD.
- **Test (`tests/test_gate_rollback.py`):**
  - with the text FIXTURE: create FC-001 for `FIXTURE-000`, `verify(…, "FIX-v2-exact")` → approve; `verify(…, "FIX-v2-over")` → block with the escalation event;
  - with the M-Lite FIXTURE: `M-v2-partial` → block;
  - no code path sets APPROVED without a stored verdict.

### N6. Safe rollback: `governance/rollback.py::safe_rollback_target`
- **Needs:** N2, N8.
- **Why:** Porter Box 1 "rollback capability"; p.5 "disgorgement". **We deliberately differ from our architecture page:** "roll back to the previous version" would bring an erased patient back.
- **Do:** return the newest version whose training manifests contain **no** id in `exclusions`. If there is none, return `None`; the caller quarantines instead.
- **Test:** after `FIXTURE-000` is excluded, `FIX-v1` is never returned.

### N7. Certificate and release note: `governance/certificate.py`
- **Needs:** N5. `verify()` rows exist after N5's tests.
- **Why:** Porter Box 1 ("append-only logs and clinician-facing release notes"); p.3; Box 2 step 8 ("publish release notes ... and close the case").
- **Do:**
  1. `certificate(con, request_id)` is built **only from stored rows**:
     - the request; versions (before / candidate / released);
     - the latest `verdicts` and `evidence`; `rules_sha256`;
     - every check with its value, threshold, status and provenance label; the run ids;
     - **for M-Lite, a per-head table** from `evidence.raw["per_head"]`.
     - `sha256` is computed over the certificate without its own `sha256`. `prev_cert_sha256` chains to the previous certificate. Store it in `certificates`.
  2. **"Not covered" list.** Always include:
     - "what the base model learned in pretraining" (Porter p.3);
     - "retrieval logs" (Porter p.3);
     - "calibration and subgroup checks (not in the MVP)";
     - "pilot band: K references for one target".

     Add when applicable:
     - checks with status `not_applicable`;
     - for M-Lite: "the frozen encoders (ResNet18, MiniLM) and what they learned in pretraining";
     - for approximate methods: Porter p.3's "risk-reduction tools" sentence.
  3. **Certificate types:** NOT IN MODEL → a "not in model" certificate, never a forgetting certificate. Retrieval-only correction → "retrieval-level correction: model weights not corrected".
  4. The deadline: met or not.
  5. `render_markdown(cert)`: a plain-words **release note** at the top (what changed, why, the verdict, the effect on the utility checks), then the details.
- **Test (`tests/test_certificate.py`):**
  - the hash verifies;
  - the second certificate chains to the first;
  - NOT IN MODEL gives the right type;
  - the fixed "not covered" items are always present;
  - an M-Lite certificate has the per-head table.

### N8. Do-not-ingest list
- **Needs:** N5.
- **Do:** on an approved REMOVE, insert each target into `exclusions` with the request id and time, and log it.
- **Test:** after approval, `exclusions` holds the target and `record_status()` says `withdrawn`.

### N9. Historical regression: `governance/regression.py::rerun_history`
- **Needs:** N5.
- **Why:** AFS p.7 (retrain when degradation exceeds "the institution's predefined budget" or new data arrive); our overview ("all past requests checked again").
- **Do:** for every past APPROVED request, `verify(con, request_id, version_id)`. Any non-success verdict → the new version is blocked, with the event `regression_failed`.
- **Test:** after FC-001 is approved on `FIX-v2-exact`, re-checking `FIX-v1` fails.

### N10. Pages
**Needs:** N1-N9. Each page uses only service functions.
1. **Command Centre & Requests:**
   - KPIs by type and status from SQL;
   - recent requests with deadline and verdict chips;
   - a type-dependent form:
     - REMOVE: case id, reason;
     - CORRECT: record, wrong fact, corrected fact, source;
     - UPDATE: guideline, old and new version, effective date, authority;
   - submitting calls `create_request`.
2. **Lineage:** pick a request → `lineage()` as a table plus a simple graph (target → adapters → versions; RAG docs; cache keys), and `record_status()`.
3. **Remediation Studio:**
   - containment (N4);
   - method choice per type with `approach` + `rationale`;
   - CPU methods via Anuj's `run_cpu_method`;
   - Colab candidates listed from `model_versions` with run id, seed, GPU, time and hash (PRECOMPUTED);
   - "Send to ForgetCheck" → `verify()`;
   - Anuj's `render_update_widget`.
4. **Verification Centre:**
   - a verdict box with reasons and per-layer chips;
   - **if `evidence.raw` has `per_head`, a per-head row (img / txt / joint) with each head's verdict**;
   - the five tabs call Shravani's `app/verification_tabs.py` and Anuj's `knowledge_tab.py`; until they land, show the stored `evidence.checks` table.
5. **Release & Evidence:**
   - `decide()` → `apply_decision`;
   - the safe-rollback target;
   - the regression panel;
   - version history;
   - certificate download (Markdown + JSON, hash shown).
6. **Audit Challenge Lab:** a table from `lab.runner.run_lab(con)`: expected vs ForgetCheck verdict, and whether they match.

### N11. Demo requests: `python -m forgetcheck seed-demo`
- **Needs:** N3. The real bundles imported (R1, M1; R2 later).
- **Do:** create FC-001 (REMOVE, target = R1 `run_info.settings.target`), FC-004 (REMOVE, R1 `never_trained`), FC-005 (REMOVE, M1 `settings.target`), and FC-002 / FC-003 once Anuj's data exists. Read the targets from the stored `runs.json`; never type them in.
- **Test:** on the FIXTURE bundles, it creates the requests with the FIXTURE targets.

### N12. Fresh-install check
On a clean folder, follow the README from the top on Shravani's laptop (the presenting machine) and fix the README wherever it is wrong.

## 6. What others need from you
| Item | To whom |
|---|---|
| `lineage()`, `was_trained()`, `record_status()` | Shravani (Verification Centre), Anuj (fix impact) |
| `create_request`, `set_status`, `contain`, `decide`, `apply_decision`, `seed-demo` | Everyone, through the pages |
| `certificate`, `render_markdown` | Demo and report |
| Pages 1-6 | Demo |

## 7. Read
1. `README.md` → `docs/TASKS.md` → this brief → `docs/BUNDLES.md` → `docs/PAPER_CHECK.md` section 2.
2. `forgetcheck/contracts.py`, `forgetcheck/db/schema.sql`, `rules/rules_mvp.yaml` (`release`).
3. Porter et al. 2026, pp. 3-4, Box 1 and Box 2 (attached PDF).
