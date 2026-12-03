# Brief: Niyati, platform and governance (registries, requests, release gate, evidence, app)

Read this once fully. Questions go to Shravani. No GPU is needed for anything here.

## 1. The project in one paragraph
A hospital AI assistant keeps information in three places:
- the model weights: a frozen Llama model plus one small LoRA adapter per hospital site;
- a document store (RAG);
- a cache of earlier answers.

When a patient withdraws consent (REMOVE), a record turns out to be wrong (CORRECT), or a guideline is replaced (UPDATE), the hospital applies a fix. **ForgetCheck** independently checks whether the fix worked in each place. A **release gate** then approves, blocks or holds the update, and an **evidence report** records what was checked and what was not.

You build the **governance pipeline and the app**, following Porter et al. (2026) Box 2 step by step:
intake → impact mapping → containment → approval → method choice → execution → validation → deployment.

## 2. Ground rules (apply to everything)
1. **Every page shows real application state.**
   - Counts come from SQL.
   - Lineage comes from the registry.
   - Verdicts come only from `verifier.engine.verify()`.
   - Nothing on screen is typed in.
2. **No SQL and no verdict logic inside `app/`.** Pages call service functions only (`forgetcheck/registry`, `forgetcheck/governance`, Anuj's `serving` and `cpu_methods`, Shravani's `verifier`).
3. **The release decision comes only from the verdict.** There is no override button.
4. **Rollback never brings back data a request removed.**
5. **Labels:** every value carries its `Provenance`:
   - LIVE;
   - PRECOMPUTED (run id);
   - SIMULATED (hospitals, roles, authority checks);
   - FICTIONAL (guidelines);
   - SYNTHETIC (planted facts).

   FIXTURE data shows a red banner and never appears in the demo.
6. **No patient text in git** or on any public page.
7. **Keep the signatures** in your stub files. Changing `contracts.py` needs everyone's agreement.
8. **Tests first. Log every step** in `docs/PROGRESS_LOG.md`, failures included.
9. **The paper check comes before the build:** each feature below has its backing in `docs/PAPER_CHECK.md`. If you change a design, update that file first.

## 3. Setup
```
git clone https://github.com/shravanidhus31/ForgetCheck.git C:\Users\<you>\dev\forgetcheck   (NOT inside OneDrive)
cd C:\Users\<you>\dev\forgetcheck
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements-app.txt
set FC_DB=data\dev.db
python -m forgetcheck init
python -m forgetcheck import tests\fixtures\bundle_fixture --dev
python -m pytest -q
git checkout -b niyati/platform
```
The FIXTURE bundle gives you a small registry to build against: 20 cases, a site-B training set, 9 model versions, scores and a probe. It holds made-up numbers, for development only.

## 4. Your files
- `forgetcheck/registry/lineage.py` (+ any `registry/*.py` you add)
- `forgetcheck/governance/requests.py`, `gate.py`, `rollback.py`, `certificate.py`, `regression.py`
- `app/Home.py`, `app/components.py`
- `app/pages/1_Command_Centre_and_Requests.py`, `2_Lineage.py`, `3_Remediation_Studio.py`, `4_Verification_Centre.py`, `5_Release_and_Evidence.py`, `6_Audit_Challenge_Lab.py`

  Page 4's tabs call functions supplied by Shravani (reference band, decoys, leakage, utility) and by Anuj (`app/knowledge_tab.py`). Page 6 calls Shravani's `lab/runner.py`.
- `tests/test_registry.py`, `tests/test_requests.py`, `tests/test_gate_rollback.py`, `tests/test_certificate.py`

## 5. Steps, in dependency order

### N1. App skeleton and labels: `app/Home.py`, `app/components.py`, six empty pages
- **Why:** Porter Box 1 asks for "Audit and communication". Our labels rule says what is live, precomputed, simulated or fictional.
- **What:**
  - `provenance_badge(prov)`: a coloured chip showing `prov.label()`;
  - `fixture_banner(con)`: a red banner if any imported run has `fixture = 1`;
  - a sidebar showing the active model version and the database path.
- **Run:** `streamlit run app/Home.py`.
- **Done when:** all six pages open and the banner appears with the FIXTURE bundle loaded.

### N2. Registry and lineage: `registry/lineage.py`
- **Why:**
  - Porter Box 2 step 2: "use the model registry and data-lineage records to identify affected models, versions, and services".
  - Box 1: "dataset manifest, consent and licence status, and lineage to model versions".
- **`was_trained(con, case_uid, version_id)`:** version → its adapters → `adapters.manifest_id` → `manifest_items`.
- **`lineage(con, target_id)` → `Lineage`:**
  - `in_training`;
  - sites;
  - manifests that contain the target;
  - adapters trained on those manifests;
  - model versions using those adapters;
  - RAG docs (`docs` rows with `doc_id = target_id`, every version and status);
  - cache keys whose `source_docs` cite the target.

  Read-only.
- **Consent and licence status (from the paper check):** a function `record_status(con, case_uid)`:
  - licence = "CC BY-NC-SA 4.0 (PMC-Patients V2)";
  - consent = `withdrawn` if the case is in `exclusions`, else `active (SIMULATED)`.
- **Tests (FIXTURE):**
  - `FIXTURE-000` is trained in `FIX-v1` and not in `FIX-v2-exact`;
  - `FIXTURE-008` (a decoy) is in no version, so `in_training = False`;
  - lineage of `FIXTURE-000` lists `FIX-B-v1` and `FIX-v1`.

### N3. Intake: `governance/requests.py`
- **Why:** Porter Box 2 step 1: "log the request, verify authority, and define scope and trigger".
- **`create_request(con, type, target_ids, payload, requester_role)`:**
  - authority check against the `roles` table (SIMULATED: `patient` → REMOVE only; `clinician` → CORRECT; `guideline_committee` → UPDATE; `data_protection_officer` → REMOVE, CORRECT);
  - set `trigger`: withdrawal for REMOVE, erroneous_record for CORRECT, guideline_change for UPDATE, unless the payload gives one;
  - deadline = created + 30 days (overview: "GDPR one month");
  - request ID `FC-###`;
  - insert the row and write an audit event `request_created`;
  - an unauthorised role → the request is stored with `authority_ok=False` and status `BLOCKED`, and the event says why.
- **`set_status(...)`** writes the status and an audit event for every change.
- **Tests:**
  - a patient cannot file UPDATE;
  - every status change adds exactly one audit event;
  - the audit log refuses UPDATE and DELETE (already enforced by database triggers; test it through your functions).

### N4. Containment: `governance/rollback.py::contain`
- **Why:** Porter Box 2 step 3: "decide whether to continue, restrict, roll back, or suspend deployment pending remediation". This was missing from our plan and was added after the paper check.
- **`contain(con, request_id, action, reason)`**, with `action ∈ {continue, restrict, suspend, rollback}`:
  - restrict or suspend → quarantine the affected adapters from `lineage()`;
  - rollback → `safe_rollback_target()`;
  - always write an audit event.
- **`quarantine_adapter`** sets `adapters.status = 'quarantined'`; Anuj's `answer()` refuses quarantined adapters.
- **Test:** after `contain(..., "restrict")` the adapter shows as quarantined.

### N5. Release gate: `governance/gate.py::decide`
- **Why:**
  - Porter p.3: "pre-register a validation plan ... Failed validation should trigger rollback and escalation";
  - Box 2 step 7: "if thresholds fail, roll back or escalate".
- **`decide(verdict)`** maps `verdict.verdict` through `rules_mvp.yaml` → `release` (approve / hold / block). Read the rules with `verifier.rules.load_rules()`; do not copy the lists.
- **A function `apply_decision(con, request_id, verdict)` acts on the decision:**
  - approve → the candidate becomes the active version; the old one is retired; the request becomes APPROVED; for REMOVE, add the targets to `exclusions` (N8);
  - block → the request becomes BLOCKED, with an audit event `escalated_to_safety_committee (SIMULATED)`;
  - hold → the request becomes HELD.
- **Tests:**
  - every verdict maps to the right release;
  - a block writes the escalation event;
  - there is no code path that sets APPROVED without a stored verdict.

### N6. Safe rollback: `governance/rollback.py::safe_rollback_target`
- **Why:**
  - Porter Box 1: "rollback capability"; p.5: "model disgorgement may be the only defensible remedy".
  - **We deliberately differ from our own architecture page**, which says "roll back to the previous version": that would bring an erased patient back.
- **Rule:** return the newest version whose training manifests contain **no** ID in `exclusions`. If there is none, return `None`, and the caller quarantines the affected adapter instead.
- **Test (FIXTURE):** after `FIXTURE-000` is excluded, `FIX-v1` is never returned; `FIX-v2-exact` can be.

### N7. Evidence report, certificate and release note: `governance/certificate.py`
- **Why:**
  - Porter Box 1: "append-only logs and clinician-facing release notes";
  - p.3: notes "should explain what changed, why, and with what effect on performance";
  - Box 2 step 8: "publish release notes ... and close the case";
  - overview: "a hash-chained record of what was checked, with what settings, and what it does not cover".
- **`certificate(con, request_id)`** is built only from stored rows: request, versions (before / candidate / released), the latest `verdicts` and `evidence` rows, the `rules_sha256`, every check with its value, threshold, status and provenance label, and the run ids.
  - `sha256` covers the certificate JSON without its own `sha256` field.
  - `prev_cert_sha256` is the previous certificate's sha256 (the hash chain).
  - Store it in `certificates`.
- **Fixed "not covered" list, from the paper check.** Always include:
  - "what the base model learned in pretraining" (Porter p.3);
  - "retrieval logs" (Porter p.3; the MVP keeps none);
  - "calibration and subgroup checks (not in the MVP)" (Porter p.5, Box 1);
  - "pilot band: K references for one target".

  Add when applicable:
  - every check with status `not_applicable`;
  - for approximate methods (NPO): "approximate methods are risk-reduction tools and may be inadequate for consent-driven erasure" (Porter p.3).
- **Certificate types:**
  - NOT IN MODEL requests get a **"not in model" certificate**, never a forgetting certificate.
  - Retrieval-only corrections say "retrieval-level correction: model weights not corrected".
- **Deadline:** state whether the certificate time is before `request.deadline`.
- **`render_markdown(cert)`:** the report people download, with a short **release note** at the top. In plain words it says what changed, why, the verdict, and the effect on the utility checks.
- **Tests:**
  - the hash verifies;
  - a second certificate chains to the first;
  - a NOT IN MODEL request produces the "not in model" type;
  - the "not covered" list always has the fixed items.

### N8. Do-not-ingest list
- On an approved REMOVE, insert each target into `exclusions` (request id, time) and add an audit event.
- **Test:** approval fills `exclusions`, and `record_status()` then reports `withdrawn`.

### N9. Historical regression: `governance/regression.py::rerun_history`
- **Why:**
  - Audit to Forget p.7: retrain when degradation exceeds "the institution's predefined budget" or new data arrive;
  - overview: "full retrain, then all past requests checked again".
- **`rerun_history(con, version_id)`:** for every past APPROVED request, call `verify(con, request_id, version_id)` and return the verdicts. Any non-success verdict → the new version is blocked, with an audit event `regression_failed`.
- **Test (FIXTURE):** after an approved FC-001, re-verifying against `FIX-v1` (which still contains the patient) fails.

### N10. Pages
1. **Command Centre & Requests:**
   - KPI counts by type and status from SQL;
   - a recent-requests table with deadline and verdict chips;
   - a form whose fields change with the type:
     - REMOVE: case, reason;
     - CORRECT: record, wrong fact, corrected fact, source;
     - UPDATE: guideline, old and new version, effective date, issuing authority;
   - submitting calls `create_request`, and the KPIs change.
2. **Lineage:** pick a request and show `lineage()` for its targets as a table and a simple graph (target → adapters → versions; RAG docs; cache keys), plus `record_status()`.
3. **Remediation Studio:**
   - containment choice (N4);
   - method choice per type, with the declared `approach` and `rationale` field (Porter Box 2 step 5);
   - CPU methods run live via Anuj's `run_cpu_method`;
   - Colab candidates are listed from the registry with run id, seed, GPU, wall time and adapter hash (PRECOMPUTED);
   - a "Send to ForgetCheck" button calls `verify()`;
   - embed Anuj's `render_update_widget`.
4. **Verification Centre:** the shell, a verdict box with reasons and per-layer chips, and 5 tabs filled by Shravani's and Anuj's render functions.
5. **Release & Evidence:**
   - the gate decision from `decide()`;
   - `apply_decision`;
   - the safe-rollback target;
   - the regression panel;
   - version history;
   - certificate download (Markdown + JSON) with the hash shown.
6. **Audit Challenge Lab:** a table from Shravani's `lab.runner.run_lab(con)` showing expected vs ForgetCheck verdict and match.

### N11. Fresh-install check
On a clean folder, follow the README from the top. Fix the README wherever it is wrong. The presenting machine is Shravani's laptop.

## 6. What you hand to others
| Item | To whom |
|---|---|
| `lineage()`, `was_trained()`, `record_status()` | Shravani (verifier, page 4), Anuj (impact of fixes) |
| `create_request`, `set_status`, `contain`, `decide`, `apply_decision` | Everyone, through the pages |
| `certificate`, `render_markdown` | Demo and report |
| Pages 1-6 | Demo |

## 7. Read
- `docs/PAPER_CHECK.md` section 2 (Box 2 mapped to your functions).
- Porter et al. 2026, pages 3-4: Box 1 and Box 2 are your pipeline.
- `forgetcheck/contracts.py` and `forgetcheck/db/schema.sql`.
