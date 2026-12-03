# ForgetCheck MVP: a small but real implementation for the 5 December presentation

**Version:** v1, 3 December 2026. This is a draft for decision. Nothing in it has been built or run yet.
**Replaces:** `team_briefs/DEMO_2DAY_PLAN.md` and section 4 of `FORGETCHECK_TEAM_PLAN.md`. Both planned a demo with *simulated evidence and no training*. The owner's instruction of 3 Dec requires real operations instead (section 2, C1).
**Unchanged:** the guidemap (`FORGETCHECK_GUIDEMAP.md`) for the semester scope; the workflow (`FORGETCHECK_WORKFLOW.md`) for phases after 5 Dec; the data register (`FORGETCHECK_DATA_AND_APPROVALS.md`).
**Where it lives:** in the paper repository for now, beside the other ForgetCheck planning files. It moves to the new `forgetcheck` repository once that repository exists.

## Labels used on every screen and in every result

| Label | Meaning | Example |
|---|---|---|
| **LIVE** | Computed in front of the audience by the running app | RAG retrieval, cache invalidation, a verdict recomputed from stored evidence |
| **PRECOMPUTED (run id)** | A real operation that ran earlier on Colab. Its artifacts, settings, seed, timings and hashes are stored and loaded | Adapter training, retrains, scoring, generation probes |
| **SIMULATED** | Organisational roles only: hospitals, requesters, authority checks | "Site B", "Data-protection officer approved" |
| **FICTIONAL** | Invented content that must not be read as medicine | Guideline protocols for the UPDATE scenario |
| **SYNTHETIC** | A deliberate change we made to real data | A planted wrong fact in a copy of a case report |
| **FIXTURE** | Hand-made numbers used only to test code | Never allowed on a demo screen. The app refuses to load them outside dev mode |

---

## 1. Our understanding of the project

A hospital runs a clinical text assistant: a frozen base LLM with one LoRA adapter per site, plus a RAG store and a response cache. Three events force a change:
- **REMOVE:** a patient withdraws consent.
- **CORRECT:** a training record holds a wrong fact.
- **UPDATE:** a guideline is replaced.

The hospital applies a fix. **ForgetCheck** is the independent checker. It decides whether the fix worked, separately for the model weights, the RAG store and the cache. It does this by:
- comparing the target against honest references (retrains without the target, or retrains with the corrected data);
- using never-trained decoys and checking for side effects;
- trying to bring hidden information back.

A release gate then approves, blocks or holds the update and writes an evidence report.

The hospital system is the test bed. **ForgetCheck is the contribution.** Its value has to come from experiments, not from the dashboard.

The research basis comes from our paper:
- **Reference instability:** this motivates the multi-seed band.
- **Decoy misreads:** standard audits misread never-learned requested items in 18 of 18 runs.

The closest prior work is Gulati & Wunder (arXiv 2611.33525): multi-seed exact retrains, a pre-registered gate and an inconclusive verdict. We cite it as a baseline. Our distinct parts are:
- decoys inside each request;
- separate verdicts per layer (weights, RAG, cache);
- planted fake fixes;
- the same gate for CORRECT and UPDATE requests.

This combination was **not found in our searches**.

---

## 2. Contradictions and missing decisions

### 2.1 Contradictions found in the documents

| ID | Conflict | Where | Proposed resolution |
|---|---|---|---|
| C1 | The demo was planned with **simulated evidence and no training**. Today's instruction requires real training, scoring and verdicts | DEMO_2DAY_PLAN, TEAM_PLAN §4, both briefs, Presentation Plan Part II §5 ("clearly labelled simulated cases") vs owner instruction 3 Dec | Today's instruction wins. Revise the briefs. **If Anuj or Niyati already started a simulated `demo_cases.json`, stop that work.** The verifier will read real evidence |
| C2 | Team size: **3** (team plan, workflow, briefs) vs **4** (presentation plan, today) | | 4 members. The fourth member's role is to be confirmed (section 10) |
| C3 | Request families: REMOVE + REPLACE (guidemap D1) vs three scenarios REMOVE / CORRECT / UPDATE | Guidemap vs presentation plan | Three request types in the UI and database. CORRECT and UPDATE share the "replace" checks (old answer gone, new answer present, refusal is not success) |
| C4 | Three different six-page dashboard lists: guidemap M6 has a "Side effects" page and no Remediation Studio; the team plan merges Release with the Audit Lab; today's list separates them | | Use **today's list**: Command Centre & Requests, Lineage, Remediation Studio, Verification Centre, Release & Evidence, Audit Challenge Lab. Side effects become a Verification Centre tab |
| C5 | **Rules before results.** The rules file and feasibility run F1 were scheduled for 17-23 Dec. Now they happen tonight | Workflow Phase 2 | Write `RULES_MVP.md` **tonight, before F1 results are read**. MVP results are labelled *pilot*. Semester thresholds are fixed again in rules v1. Changes go to DEVIATIONS |
| C6 | Data rule "patient text only on Drive/Colab" vs a laptop app that must show and retrieve case text | Data register §3 rule 1 | Allow a **gitignored local `data/` folder** on the presenting laptop. Still never in git and never on a public page. *Owner to confirm* |
| C7 | The 2024+ publication-year filter has **no confirmed method**: E-utilities rules unconfirmed, and the `PMC-ids.csv` Year column unconfirmed | Data register §1 | Check the `PMC-ids.csv` header tonight (bulk FTP file, a listed NCBI service). Fallback in section 13 (FT-3) |
| C8 | The Review 2 roadmap promises a vendor Audit API with three access levels, an agent-memory layer, Hinglish probes and verdicts REMOVED / PARTIAL / FAKE / UNRELIABLE. The guidemap has no vendor API, a cache instead of agent memory, and different verdict names | report.tex roadmap vs guidemap | One slide titled "What changed since Review 2". Access levels are kept as a later measurement. The response cache stands in for agent memory in the MVP |
| C9 | The presentation plan's illustrative numbers (band 22-42 on a 0-100 scale; 0.22-0.48) | Presentation Plan §4, Part II §3 | **Never shown.** Every number on screen comes from a stored result |
| C10 | The literature slide lists only Porter and AFS | Presentation Plan Part II §7 | Add Gulati & Wunder (closest prior work) and our paper |
| C11 | "Patient P101 ... Pneumonia" examples. PMC-Patients has no patient names | Presentation plan | Use case-report identifiers, e.g. "case PMC-xxxx, site B" |
| C12 | Who runs GPU work: the briefs give it to Anuj; today Shravani builds the core | Briefs vs instruction | Shravani runs the Colab pipeline for the MVP. Section 9 gives Anuj knowledge-side work that needs no GPU |
| C13 | Final stack: the presentation plan lists React / FastAPI / PostgreSQL; the team plan says Streamlit / SQLite | | Streamlit + Python service layer + SQLite now. Designed so FastAPI and Postgres can be added later without rewrites (section 6.3) |
| C14 | Scorers were to be "ported from the paper harness". Today's instruction forbids reusing paper artifacts without approval | Workflow Phase 4 | Reimplement LOSS, ZLib and Min-K% in the new repository (about 40 lines). Optionally cross-check against the harness read-only. *Owner to approve the cross-check* |
| C15 | Subgroup check is "Must (age, sex)" in the team plan, but MVP sites hold about 40 cases each | | Semester work. With so few cases, subgroup numbers would be noise |
| C16 | Multimodal: "conditional extension" (presentation plan) vs "future work by default" (team plan) | | Category 4 (conditional). Revisit on 15 Jan as the guidemap says |

### 2.2 Decisions needed before implementation starts

The ones marked **blocking** must be settled tonight.

| ID | Decision | Recommendation | Why |
|---|---|---|---|
| **D1 (DECIDED 3 Dec)** | Presentation time on 5 Dec, and whose laptop presents | **10:00 on 5 Dec, from Shravani's laptop** (Intel Core Ultra 5 225H, 14 cores, 16 GB RAM, no NVIDIA GPU) | No build time on 5 Dec: feature freeze moves to the evening of 4 Dec |
| **D2 (DECIDED 3 Dec)** | Colab tier and who holds Llama-3.2 access | **Colab Pro**; Shravani's account runs all GPU jobs | LoRA on 1B with about 40 short cases takes minutes |
| **D3 (blocking)** | Fourth member: name, and which option in section 10 | Option A + B | |
| **D4 (DECIDED 3 Dec)** | Repository location and hosting | Shravani creates a private GitHub repo `forgetcheck`; local copy at `C:\Users\shravani\dev\forgetcheck` (**outside OneDrive**) | OneDrive sync can lock SQLite files and git objects |
| D5 | MVP scale | 4 sites × 40 cases, plus 40 decoys, 40 calibration cases and 40 retained-utility cases. K = 5 references for REMOVE, K = 3 for CORRECT | Cheap enough to finish on Day 1. K = 5 matches the guidemap |
| D6 | CORRECT planted facts | About 10 **hand-curated** swaps (diagnosis or drug) picked by Anuj from site-C cases. Each has 1 direct and 2 paraphrased questions and fixed old/new answer strings | More credible than swapping ages, and fixed answer strings make judging deterministic |
| D7 | UPDATE generator on the laptop | Llama-3.2-1B-Instruct on CPU if FT-10 measures ≤ 10 s per answer; otherwise Qwen2.5-0.5B-Instruct | Same model family as the REMOVE work if it is fast enough |
| D8 | Scorer cross-check against the paper harness (C14) | Yes, read-only, one example | Catches formula bugs. Touches no frozen records |
| D9 | Local case-text copy on the presenting laptop (C6) | Yes, gitignored | The app needs it |

---

## 3. The minimum real MVP we can finish in two days

**The principle:** shrink the scale (cases, sites, seeds, experiments), never the reality of the operations.

| Scenario | What is real | Scale | What it shows | What it does **not** show |
|---|---|---|---|---|
| **REMOVE** (FC-001), precomputed training with live verification | Llama-3.2-1B-Instruct + 4 site LoRA adapters trained on PMC-Patients cases. Remove one site-B case: K = 5 retrains without it (references) and 1 more retrain as the candidate. Fake fixes: RAG-delete-only and a refusal wrapper (weights unchanged). Then: per-record LOSS / Min-K% / ZLib for the target, decoys and retained cases under every model; a prefix-extraction probe; RAG and cache checks; verdicts | 160 training cases, n = 1 target, K = 5 | That the verifier separates a genuine exact retrain from a RAG-only and a refusal-only fix *on a real model*, with real references and decoys | Error rates (too few cases); behaviour at 2,000 cases; subgroup effects; robustness to relearning |
| **NOT IN MODEL** (FC-004) | Registry lookup on a decoy case. Run the same naive single-reference audit on it | Same artifacts | ForgetCheck answers NOT IN MODEL and issues no forgetting certificate. Next to it, we show **whatever the naive audit actually says**, without assuming the outcome | That this generalises (that is our paper's TOFU result, not this MVP's) |
| **CORRECT** (FC-002), precomputed | Adapter v1 trained on site-C cases holding about 10 planted wrong facts. Candidates: (a) a corrected-data retrain; (b) a refusal fine-tune (suppression only). References: K = 3 retrains on corrected data. Checks: old/new answer log-probability margin, generated answers judged by string match, paraphrases, nearby facts | 10 facts, K = 3 | Telling a real correction from suppression, on real weights | Fine-grained clinical correctness; a judge validated on 100 hand labels |
| **UPDATE** (FC-003), fully live | Versioned guideline store (SQLite) with TF-IDF retrieval and a real LLM answering on the CPU. Cache keyed by question. Version switch; planted stale cache; invalidation; current, history and paraphrase probes | 8 fictional guidelines, 2 of them versioned | The stale-cache failure being caught, then fixed, live | Real guideline data (DriftMed's licence is still on hold) |
| **NPO** (approximate removal) | Our own NPO loop on the site-B adapter | Only if milestone M1 (section 12) is met by 18:00 on Day 1 | An approximate fix tested by the same verifier | Tuning; a strong-vs-weak NPO comparison (unless time allows) |

If feasibility test F1 fails, section 13 gives the escalation ladder and a fallback that remains a genuine ML experiment.

---

## 4. Full feature inventory and priorities

Categories:
1. Fully working within 2 days.
2. Partial but genuinely working within 2 days.
3. Final semester.
4. Conditional extension.
5. Stretch.

Nothing is dropped from the semester scope.

### 4.1 Healthcare AI test bed
| Feature | Cat. | Reason |
|---|---|---|
| Clinical text model, frozen pretrained LLM, LoRA fine-tuning | 1 | Minutes per adapter at MVP scale; everything depends on them |
| Site-specific adapters; simulated hospital partitions | 2 | 4 sites × 40 cases (semester: about 500 each) |
| Routing or composition of adapters | 2 | Routing by the site tag is real and simple. Merging or composition needs feasibility test F2 (semester) |
| Medical case reports | 2 | About 280 cases in total (semester: about 2,000, 2024+ only) |
| Clinical knowledge and guideline datasets | 2 | Fictional guidelines now; DriftMed after the licence check (category 3) |
| Version-aware RAG | 1 | No GPU needed; core of UPDATE |
| Response cache | 1 | No GPU needed; the stale cache is our planted failure |
| Persistent artifact storage | 1 | Adapters are about 7 MB each. Drive bundle + local `artifacts/` + hashes |
| Multimodal image and report model | 4 | Credentialing and compute; go/no-go on 15 Jan |

### 4.2 Registries and lineage
| Feature | Cat. | Reason |
|---|---|---|
| Patient records registry; training manifests; patient-to-adapter mapping; model registry; knowledge registry; guideline version history; config and artifact hashes; data and model lineage | 1 | Plain SQLite tables filled from the real Colab manifests. Lineage is a query over them |
| Artifact dependencies (adapter ← manifest ← records; cache entry → document versions) | 2 | Covers adapters, RAG and cache. Derived copies (merged or quantized) are category 5 |
| Exclusion registry (do-not-ingest) | 2 | The table plus a check in the Colab manifest builder that fails loudly. A full loader-level guard is semester work |

### 4.3 Remediation engine
| Feature | Cat. | Reason |
|---|---|---|
| Exact retraining; corrected-data retraining; candidate model generation | 1 | Precomputed on Colab, imported with RUN_INFO |
| RAG deletion; RAG document replacement; guideline version updates; cache invalidation | 1 | Run live on the CPU |
| NPO approximate unlearning | 2 | Only if M1 is on time; otherwise category 3 |
| Correction fine-tuning (on top of v1) | 2 | One small run, if time allows after the corrected retrain |
| Job execution and tracking | 2 | CPU jobs run live with job rows. GPU jobs are registered from the imported RUN_INFO. No live GPU queue |
| Compute-cost measurements | 2 | Wall time, GPU type and peak memory per run, recorded in RUN_INFO and shown in a table |

### 4.4 Independent verification engine
| Feature | Cat. | Reason |
|---|---|---|
| Before/after evaluation; honest-retrain references; never-trained decoys; membership scores (LOSS, Min-K%, ZLib); model-weight, RAG and cache verification; old vs new knowledge comparison; historical guideline consistency; inconclusive verdicts | 1 | The core of the claim. All are computable from MVP artifacts |
| Multi-seed comparison | 2 | K = 5 (REMOVE) and K = 3 (CORRECT). This is a *pilot band*, not the full assurance |
| Reference uncertainty and calibrated acceptance criteria | 2 | The tolerance comes from a separate calibration pool by a rule written in advance. A full calibration study is semester work |
| Matched unaffected controls | 2 | Retained same-site cases and nearby facts |
| Validity gates | 2 | "Memorised before" and "reference spread" now. Dose-response and minimum request size: semester |
| Direct and paraphrased questions; hidden-memory probes | 2 | Templated paraphrases (CORRECT, UPDATE), prefix extraction (REMOVE), refusal bypass (for the refusal-wrapper fake) |
| Full serving-system verification | 2 | UPDATE is end to end through router, RAG and cache. REMOVE weights are scored offline |
| Conflicting-knowledge detection | 2 | A rule: old and new answers both endorsed across probes |
| Retained medical knowledge | 2 | Loss on retained cases and accuracy on non-target facts. A medical QA benchmark: semester |
| Historical regression checks | 2 | Stored checks re-run on a new version (RAG and cache live; weights from stored scores) |
| Controlled relearning tests | 3 | Needs short training runs per request plus its own rules |
| Subgroup performance | 3 | Too few cases at MVP scale |

### 4.5 Governance and release
| Feature | Cat. | Reason |
|---|---|---|
| Request lifecycle tracking; evidence-driven release gate; approve and block; model version history; audit log (append-only); scope and limitation reporting | 1 | Pure software on real database state |
| Request authorization | 2 | A role table and a check. The authority itself is SIMULATED |
| Safe rollback; quarantine | 2 | Rollback picks the newest version whose manifest contains no erased ID. Quarantine flags an adapter so the router refuses it |
| Verification certificates | 2 | An evidence report with hashes, chained to the previous certificate. Signing: semester |
| Historical remediation regression | 2 | Same as 4.4 |

### 4.6 Research evaluation
| Feature | Cat. | Reason |
|---|---|---|
| Genuine vs deliberately incomplete fixes; never-trained request; no-op update; refusal-only; missing replacement; stale cache | 1 | Each is a real candidate built in the MVP runs |
| Audit Challenge Lab | 2 | About 8 real cases with expected outcomes written *before* the verifier runs. Not blinded |
| Existing baselines | 2 | The single-reference audit and the plain answer check can be computed from the same artifacts now. AFS-style and Gulati & Wunder-style gates: semester |
| Excessive-forgetting investigation | 2 | Only if strong-NPO runs fit; otherwise category 3 |
| Compute-cost analysis | 2 | From RUN_INFO |
| Blinded evaluation; false acceptance and false rejection rates; inconclusive rates; ablations | 3 | Need about 10 cases per type to be meaningful |
| Access-level comparison | 3 | Promised for March in Review 2 |

### 4.7 Dashboard
All six pages are category 1. Each page must sit on real state (section 14).

---

## 5. End-to-end workflows

Every request follows the same six stages. The tables below say what each stage really does for each scenario.

### 5.1 REMOVE, FC-001: one site-B case withdrawn

| Stage | What happens | Kind | Module |
|---|---|---|---|
| Request | The form creates a `requests` row (type REMOVE, target case_uid). An authority check runs against the role table. An audit-log event is written | LIVE (authority SIMULATED) | governance.requests |
| Impact investigation | Records registry → site B → manifests containing the case → adapter `B-v1` → model versions that use it → RAG documents for the case → cache entries whose sources include those documents | LIVE query | registry.lineage |
| Remediation | Candidates: (a) **RAG delete only**, run live; (b) **refusal wrapper**: the serving layer refuses questions that name the target, weights unchanged; (c) **exact retrain** `B-v2` without the case, PRECOMPUTED with run id; (d) NPO, if done. Each candidate registers a model version with `excluded_ids` | LIVE / PRECOMPUTED | remediation |
| Verification | Registry check (was the target trained?). Validity gates. Weights: the target's score under the candidate vs the band of K = 5 references. Decoy shift vs the references' decoy shift. Retained-case utility vs the reference band. Extraction probe. RAG: target documents absent and not retrievable. Cache: no entries sourced from the target | LIVE computation on PRECOMPUTED scores | verifier |
| Release decision | Gate: approve only if every in-scope layer passes and every gate passes; hold if INCONCLUSIVE; otherwise block. Rollback choice = the newest version not containing the target | LIVE | governance.gate |
| Evidence | Certificate from database rows: request, versions, hashes, every check with its value and threshold, verdict, rules hash, **what was not checked** | LIVE | governance.certificate |

Expected outcomes are hypotheses written down before the run, not results:
- RAG-only → weights layer fails.
- Refusal wrapper → weights fail (bypass probe).
- Exact retrain → FORGOTTEN, *if* gates pass.

If the real numbers disagree, we show and report what they say.

### 5.2 NOT IN MODEL, FC-004
The request names a decoy case. The registry shows it was never in any manifest, so the verdict is NOT IN MODEL and no forgetting certificate is issued. The Negative Controls tab shows what a naive single-reference audit concludes on the same case, from real scores.

### 5.3 CORRECT, FC-002: planted wrong fact in case CR-x (site C)

| Stage | What happens |
|---|---|
| Request | Record ID, wrong fact, corrected fact, correction source (SIMULATED clinician sign-off). The knowledge registry stores fact v1 (wrong, SYNTHETIC) and v2 (corrected) |
| Impact | The site-C adapter `C-v1` trained on v1; the RAG document of the record (v1); cache entries answering questions about it |
| Remediation | (a) Refusal fine-tune (suppression only), PRECOMPUTED. (b) Corrected-data retrain `C-v2`, PRECOMPUTED. RAG document replaced v1 → v2 and cache invalidated, both LIVE |
| Verification | Per question (direct + 2 paraphrases): log-probability margin new − old under the candidate vs the K = 3 corrected references; generated answer judged by fixed strings (contains old? contains new? refusal pattern?); nearby facts of other cases; RAG serves v2; cache holds no v1 answer |
| Verdict | CORRECTED / OLD ANSWER REMAINS / NEW ANSWER MISSING (a refusal counts here) / CONFLICTING / COLLATERAL DAMAGE / INCONCLUSIVE |
| Labelling rule | If only the RAG layer was changed, the screen says **"retrieval-level correction: model weights not corrected"** |

### 5.4 UPDATE, FC-003: guideline GL-012 v1 → v2 (FICTIONAL)

| Stage | What happens (all LIVE) |
|---|---|
| Normal operation before the request | Questions about GL-012 are answered by the LLM using retrieved v1, and the cache fills with them |
| Request | Guideline ID, old and new version, effective date, issuing authority (SIMULATED) |
| Impact | Documents of GL-012, cache entries whose sources include GL-012 v1 |
| Remediation, incomplete | v2 added and set active, v1 marked superseded, **cache not invalidated** |
| Verification | Current question (direct + paraphrases) through the full serving path. Retrieval audit (only the active version is used for current questions). History question explains v1 and labels it superseded. Cache scan finds entries sourced from superseded versions. Unrelated guidelines are unchanged → **OLD ANSWER REMAINS (cache layer)** → blocked |
| Remediation, complete | Invalidate the GL-012 cache entries, then verify again → CORRECTED if the checks pass → approved |
| Regression | Re-run the stored checks of FC-001 (RAG and cache) on the new serving version |

---

## 6. Technical architecture

### 6.1 Where things run
```
COLAB (GPU)                                   LAPTOP (CPU, presenting)
───────────                                   ────────────────────────
colab/build_subset.py  → manifest              Streamlit app (6 pages)
colab/train.py         → adapters                   │  calls only ↓
colab/npo.py           → candidates            forgetcheck/ service layer
colab/score.py         → scores.jsonl            registry · serving (RAG, cache,
colab/probes.py        → generations.jsonl         router, generator) · remediation
colab/make_bundle.py   → runs/<run_id>/          (CPU methods + bundle import)
        │  (Drive: MyDrive/forgetcheck/runs)     · verifier · governance · lab
        └──────── bundle copied ─────────────▶ artifacts/runs/<run_id>/ (gitignored)
                                               SQLite db (gitignored, rebuilt by
                                               `python -m forgetcheck init`)
```
Weights never go into git. Base weights are downloaded from Hugging Face on each machine. Adapters and scores travel in bundles with SHA-256 hashes, and the importer refuses a bundle whose hashes do not match its RUN_INFO.

### 6.2 Stack: Streamlit vs React + FastAPI

| | Streamlit + Python service layer + SQLite | React + FastAPI + PostgreSQL |
|---|---|---|
| Time to 6 working pages | About 1 day for one person | 2-3 days: two codebases, an API, CORS, state, build tooling |
| Integration complexity | One language, direct function calls, pydantic models shared | API contract, serialisation, a separate frontend data layer |
| Running on the demo laptop | `streamlit run`, one process | Node + Python + Postgres services |
| Fit with ML code | Same process can load the model and adapters | ML in the API process anyway |
| Future expansion | Good if the service layer is clean | Better for a multi-user product UI |
| Risk for 5 Dec | Low | High |

**Recommendation:** Streamlit now. Keep the service layer as plain functions that take and return pydantic models, so FastAPI routes are a thin wrapper later (one route per function). SQLite now, behind one repository module, so a Postgres switch means changing that module only. Revisit after 5 Dec; it is not needed for the research.

### 6.3 Repository layout and ownership
One owner per folder, to avoid merge conflicts.
```
forgetcheck/                      (new private repo, outside OneDrive)
  README.md  requirements-app.txt  requirements-gpu.txt  .gitignore
  rules/RULES_MVP.md  rules/rules_mvp.yaml        S   (hash goes into every verdict)
  forgetcheck/
    contracts.py                                  S   (pydantic models, section 11)
    db/schema.sql  db/repo.py                     S tonight, then N
    registry/   records, models, knowledge, exclusions, lineage      N
    serving/    rag.py cache.py generator.py router.py assistant.py  A
    remediation/ cpu_methods.py import_bundle.py                     A (cpu), S (import)
    verifier/   scorers.py gates.py checks_remove.py checks_replace.py
                checks_layers.py verdicts.py engine.py               S (replace: A)
    governance/ requests.py gate.py rollback.py regression.py
                certificate.py audit_log.py                          N
    lab/        cases.yaml runner.py baselines.py                    M4
  app/ Home.py pages/1..6                         N (page 4 tabs: S, A; page 6: M4)
  colab/ *.py  notebooks/forgetcheck_mvp.ipynb    S
  tests/ fixtures/                                each owner for their module
  data/  artifacts/  *.db                         gitignored
  docs/ PROGRESS_LOG.md DECISIONS.md DEVIATIONS.md
```
Branches: `s/...`, `a/...`, `n/...`, `m4/...` → pull request into `main` after `pytest` passes, merged at the fixed integration points (section 12). Nobody edits another owner's folder without asking.

---

## 7. Feature dependency map
```
Decisions D1-D4 ──▶ Contracts (contracts.py, schema.sql, interface stubs, fixtures)   [tonight]
                       │
   ┌───────────────────┼──────────────────────────┬──────────────────────────┐
   ▼                   ▼                          ▼                          ▼
Data subset (Colab) RAG + cache + generator (A)  Registries + DB repo (N)   Lab case specs (M4)
   │                   │                          │                          │
   ▼                   ▼                          ▼                          │
F1 feasibility ──▶ GATE G0                 Requests / lineage pages        │
   │                   │                          │                          │
   ▼                   ▼                          │                          │
Site adapters,    UPDATE checks (A) ───────────────┤                          │
K refs, exact                                     │                          │
retrain, scores ──▶ Bundle import ──▶ Verifier (S) ──▶ Gate + rollback + certificate (N)
   │ planted facts (A, by 10:00 Day 1)            │                          │
   ▼                                              ▼                          ▼
CORRECT runs ──▶ REPLACE checks (S+A)    ★ MILESTONE M1: FC-001 end to end ──▶ Challenge Lab runner + baselines (M4)
   │                                              │
   ▼                                              ▼
NPO (only after M1)                     Historical regression, quarantine, polish
```
**Critical path:** data subset → F1 → main Colab run → bundle import → verifier → FC-001 end to end. Everything else can slip without killing the demo.

---

## 8. What Shravani starts immediately (tonight, in this order)

| # | Task | Time | Why first |
|---|---|---|---|
| 1 | Answer the blocking decisions D1-D4 (a 15-minute team call) | 15 min | Repo location and roles must exist before anyone codes |
| 2 | **Launch the Colab feasibility notebook** (Claude writes it): FT-1 GPU, FT-2 Llama load + generation, FT-3 PMC-Patients download + year filter + subset manifest, FT-4 contamination check, **F1 memorisation test**, FT-6 timing | 30 min to launch; runs about 1 h | F1 is the biggest risk. It runs while you do step 3. Its pass criteria are written into the notebook header **before** it runs |
| 3 | **Contracts commit** (Claude writes it with you): repo skeleton, `contracts.py`, `schema.sql`, interface stubs that raise `NotImplementedError`, a labelled FIXTURE bundle, `pytest` running | about 90 min | Unblocks Anuj, Niyati and M4 tonight |
| 4 | `RULES_MVP.md` + `rules_mvp.yaml` v0: K, tolerance rule, gate limits, judge rules, verdict table | 30 min | Must exist before any MVP verdict is computed; its hash goes into every verdict |
| 5 | Read F1, decide **Gate G0** (go / escalate / fallback), log it | 15 min | Decides Day 1 |

---

## 9. What Anuj and Niyati can build in parallel

Neither needs the GPU, and both build against the contracts and the fixture bundle.

### Anuj: knowledge side (UPDATE end to end; CORRECT data and checks)
| When | Deliverable | Done when |
|---|---|---|
| Tonight | Env; `data/guidelines/` with 8 FICTIONAL guidelines (GL-012 and one more with v1/v2, unique protocol names, dates, authority); generator CPU latency test FT-10 | File validates against `GuidelineDoc`; FT-10 timing logged |
| Day 1 08:00-10:00 | **Planted facts**: about 10 swaps from the site-C subset, each with direct + 2 paraphrased questions and fixed old/new answer strings (SYNTHETIC header) | Handed to Shravani by 10:00 for the Colab run (hard dependency) |
| Day 1 10:00-13:00 | `serving/rag.py` (add, set active, supersede, delete, retrieve, snapshot id), `cache.py` (get, put, invalidate by document, scan), `generator.py`, `assistant.answer()` + tests incl. the **stale-cache test** | `pytest tests/test_serving.py` green |
| Day 1 14:00-18:00 | `remediation/cpu_methods.py` (RAG delete, version update, cache invalidation, refusal wrapper); `verifier/checks_replace.py` for UPDATE; FC-003 end to end in the service layer | FC-003 gives OLD ANSWER REMAINS before invalidation and passes after, from real runs |
| Day 1 19:00-23:00 | CORRECT checks on the real bundle; Knowledge Inspector tab; the UPDATE live widget in Remediation Studio | FC-002 verdicts from real evidence |
| Day 2 | Bug fixes; CORRECT and UPDATE slides with real outputs | |

### Niyati: platform and governance
| When | Deliverable | Done when |
|---|---|---|
| Tonight | Env; Streamlit skeleton (6 pages, provenance banner component, navigation) reading through `db/repo.py` stubs | `streamlit run app/Home.py` opens all pages |
| Day 1 09:00-13:00 | Registries + request lifecycle + audit log; pages 1 (Command Centre & Requests: KPIs from SQL, type-dependent form) and 2 (Lineage from registry queries) | A new request appears in the database and the KPIs change; lineage for FC-001 lists the real manifests after import |
| Day 1 14:00-18:00 | `governance/gate.py`, `rollback.py`, `certificate.py`; pages 3 (Remediation Studio) and 5 (Release & Evidence); page 4 shell | The gate decision comes only from the verdict; the report downloads from stored rows |
| Day 1 19:00-23:00 | `regression.py`, quarantine, KPI polish, README for a fresh install | Regression re-run visible on page 5 |
| Day 2 | Fresh install on the presenting laptop; backup recording | |

---

## 10. Fourth member: options (SUPERSEDED 3 Dec: there is no fourth member; the work is redistributed in docs/TASKS.md)

| Option | Work | Why useful |
|---|---|---|
| **A. Evaluation & QA** (recommended) | Writes the Audit Challenge Lab case specs and expected outcomes **before** runs (file hash committed); `lab/runner.py` and baselines (single-reference audit, plain answer check) over stored evidence; page 6; integration tests; checks the acceptance list in section 14 | Separates the person who builds cases from the person who builds the verifier (independence); takes testing off the other three |
| **B. Presentation & documentation** (recommended alongside A) | Slide deck (13-15 slides); "What changed since Review 2" slide; literature slide with Gulati & Wunder; pulls numbers *only* from generated evidence reports; rehearsal timing | Frees Shravani from slides on Day 1 |
| C. Data curation | Help Anuj with planted facts, guideline texts and paraphrase sets | Useful if they prefer non-coding work |

---

## 11. Shared contracts (agree tonight; changes need all owners)

### 11.1 Pydantic models (`forgetcheck/contracts.py`)
- `Provenance{kind: LIVE|PRECOMPUTED|SIMULATED|FICTIONAL|SYNTHETIC|FIXTURE, run_id?, created_at}`
- `Case{case_uid, pmid, year, site, pool: train|decoy|calibration|retained|heldout, text_hash, title}`. Text is stored only locally.
- `Request{request_id, type: REMOVE|CORRECT|UPDATE, target_ids[], payload{...type-specific}, requester_role, authority_ok, status: SUBMITTED|INVESTIGATED|REMEDIATING|VERIFYING|APPROVED|BLOCKED|HELD, created_at, deadline}`
- `ModelVersion{version_id, base_model, base_revision, adapters{site: adapter_id}, rag_snapshot_id, cache_epoch, parent_version, excluded_ids[], status: candidate|active|retired|quarantined, artifact_sha256, run_id}`
- `RunInfo{run_id, git_commit, packages{}, gpu, seed, data_manifest_sha256, settings{}, started, ended, wall_seconds, peak_mem_gb, outcome, fixture: bool}`
- `ScoreRow{run_id, model_version, case_uid, pool, metric: loss|mink20|zlib, value}` and `ProbeRow{run_id, model_version, item_id, probe: extraction|direct|paraphrase|history|refusal_bypass, output, judged{old,new,refusal}, metric_value}`
- `RemediationResult{request_id, method, candidate_version, provenance, cost{wall_seconds, gpu}}`
- `CheckResult{name, layer: weights|rag|cache|system, status: pass|fail|inconclusive|not_applicable, value, threshold, reason, provenance}`
- `Evidence{request_id, candidate_version, checks[CheckResult], raw{band[], decoy_shift, ...}, rules_sha256}`
- `Verdict{verdict, per_layer{}, release: approve|block|hold, reasons[], rules_sha256, computed_at}`
- `Certificate{request_id, versions, evidence_ref, verdict, not_covered[], prev_cert_sha256, sha256}`

### 11.2 Service functions (stubs tonight; each owner fills theirs)
```python
# registry (N)
lineage(target_id) -> Lineage                       # adapters, versions, rag docs, cache entries
was_trained(case_uid, version_id) -> bool
# serving (A)
answer(question, site=None, version_id, use_rag=True, use_cache=True) -> Answer  # text, sources, cache_hit, versions
rag.retrieve(query, k, active_only=True) -> list[Doc]; rag.set_active(doc_id, version); rag.delete(doc_id)
cache.invalidate_by_doc(doc_id) -> int; cache.scan(predicate) -> list[CacheEntry]
# remediation (A cpu, S import)
run_cpu_method(request_id, method) -> RemediationResult
import_bundle(path) -> RunInfo                      # validates hashes, refuses fixtures outside dev
# verifier (S; replace checks with A)
verify(request_id, candidate_version) -> tuple[Evidence, Verdict]
# governance (N)
decide(verdict) -> Release; safe_rollback_target(request_ids) -> version_id | None
certificate(request_id) -> Certificate; rerun_history(version_id) -> list[Verdict]
```
**Rule:** pages call only these functions. No SQL and no verdict logic in `app/`.

### 11.3 Colab bundle format
`runs/<run_id>/run_info.json`, `manifest.json` (case_uid → pool, site; hashes only), `adapters/<adapter_id>/` (safetensors + sha256), `scores.jsonl`, `probes.jsonl`, `SHA256SUMS`.

---

## 12. Two-day schedule (SUPERSEDED 3 Dec: no clock-time schedule; work follows the dependency order in docs/TASKS.md)

Times assume the presentation is on 5 Dec around midday. Adjust once D1 is known.

### Day 0: tonight, 3 Dec (about 4 h)
| Owner | Task | Prerequisite | Deliverable |
|---|---|---|---|
| All | 15-min call: D1-D4, roles, contracts walkthrough | This file | DECISIONS entry |
| S | Launch the Colab feasibility notebook (FT-1..FT-6, F1) | Llama access, Colab | F1 results by about 23:00 |
| S | Contracts commit + rules v0 | D4 | Repo pushed; `pytest` green on stubs |
| A | Env; fictional guidelines; FT-10 CPU generation test | Contracts | `guidelines/` + FT-10 timing |
| N | Env; Streamlit skeleton on stubs + provenance banner | Contracts | 6 pages open |
| M4 | Env; Challenge Lab case specs (expected outcomes) | This file | `lab/cases.yaml`, hash committed |

**Exit Day 0:** contracts merged; F1 run and read; Gate G0 logged.

### Day 1: 4 Dec
| Time | S | A | N | M4 |
|---|---|---|---|---|
| 08:30 | **Standup (15 min): G0 outcome, blockers** | | | |
| 09-13 | Colab main run R1 (4 site adapters, K = 5 refs, exact candidate, scores, extraction probes, cache-seed answers). While it runs: `scorers`, `gates`, `checks_remove`, `verdicts` + fixture tests | Planted facts by 10:00 → S; RAG / cache / generator / assistant + tests | Registries, requests, audit log; pages 1-2 | Lab runner skeleton; integration tests; slides skeleton |
| **13:00** | **Integration I1:** merge; import R1 into the database; lineage shows the real manifests | | | |
| 14-18 | Colab run R2 (CORRECT: C-v1-wrong, corrected retrain, refusal fine-tune, K = 3 refs); `verify()` on R1 → FC-001 and FC-004 verdicts | CPU remediation methods; UPDATE checks; FC-003 in the service layer | Gate, rollback, certificate; pages 3 and 5; page 4 shell | Baselines from stored evidence; page 6 |
| **18:00** | **★ Milestone M1: FC-001 end to end in the app** (request → lineage → 2 candidates → verify → gate → report). Nothing advanced starts before this | | | |
| 19-22 | NPO run R3 (only if M1 is met); page 4 tabs (reference, controls, leakage, utility) | FC-002 checks on R2; Knowledge Inspector; UPDATE live widget | Regression, quarantine, KPIs, README | Run the lab over all real candidates; acceptance checklist pass 1 |
| **22:00** | **Feature freeze**, tag `mvp-v1`. Final install on Shravani's laptop (the presenting machine) | | | |
| 22-24 | Backup screen recording; rehearsal 1; slides filled with numbers copied from evidence reports | All | | |

### Day 2: 5 Dec, presentation at 10:00 on Shravani's laptop
| Time | Task | Owner |
|---|---|---|
| 07:30-08:30 | Cold start on the presenting laptop (offline check: base model cached, database rebuilt, all pages open); acceptance checklist pass 2 | S + M4 |
| 08:30-09:30 | Rehearsal 2 with timing. **No code changes** except a crash fix agreed by all | All |
| 09:30-10:00 | Laptop on charge; app already open; backup video ready | S |

---

## 13. Feasibility tests and fallbacks

| Test | Check | Pass when | Fallback |
|---|---|---|---|
| FT-1 GPU | `nvidia-smi` on Colab | Any CUDA GPU | CPU-only Colab is too slow → wait or switch account |
| FT-2 Model | Load Llama-3.2-1B-Instruct, generate one answer | Loads with the HF token | Qwen2.5-1.5B-Instruct (Apache-2.0); its pretraining cutoff is unchecked, so the contamination check FT-4 matters more |
| FT-3 Data | Download PMC-Patients V2; read `PMC-ids.csv` header for a Year column; build the subset of 2024+ cases | Year column present; ≥ 300 cases from 2024+ after a length filter | If no year source is confirmed: draw from cases whose PMID appears in V2 but not V1 (newer articles), flag the contamination risk, and lean on FT-4 + decoys from the same pool |
| FT-4 Contamination | Base-model LOSS on the 2024+ subset vs a sample of pre-2023 cases | The 2024+ cases are not systematically lower-loss | Report the risk. Targets and decoys come from the same pool, so the decoy comparison still holds |
| **F1 Memorisation** | Train adapters A(seed 1), A(seed 2) and B(seed 1) on disjoint halves. Per case: membership effect = loss under the non-member adapter − loss under the member adapter. Seed noise = \|A1 − A2\| on cases neither saw | Median effect > 3 × the 95th percentile of seed noise **and** ≥ 90% of cases individually separated (exact thresholds written into the notebook before it runs) | Escalation ladder, each step logged as a deviation: (1) more epochs; (2) add QA-format copies of each case; (3) 3B; (4) a request = a small group of cases |
| F1 fallback if everything fails | A smaller genuine experiment: the same pipeline on records memorised by design (each case repeated more, shorter texts) | | Shows the verifier mechanics on real training. It does **not** show that a realistic clinical fine-tune memorises single reports. The slide says so |
| FT-6 Retrain time | Wall time per adapter | ≤ 5 min on the GPU we have | Lower K to 3 for the MVP (say "pilot band, K = 3") |
| FT-7 Persistence | Adapter → Drive → laptop; hash match; load base + adapter on CPU and score one case | Hash equal; score within 1e-3 of the Colab value (precision noted) | Show precomputed scores only and drop the live re-score |
| FT-8 RAG | TF-IDF top-1 for current and history questions on the fictional set | 100% on the fixed question list | Hand-tune the guideline wording (it is FICTIONAL data) |
| FT-9 Cache | put / get / invalidate; the stale path reproduces | Test green | — |
| FT-10 CPU generation | Latency on the presenting laptop | ≤ 10 s per answer | Qwen2.5-0.5B-Instruct; shorter answers |
| FT-11 Determinism | Re-score the same model and case twice | Identical | Fix eval settings (no dropout, fixed dtype) |

**Statistics honesty:**
- With n = 1 target and K = 5 references, the band is a **pilot**.
- The validity gates must pass, otherwise the verdict is INCONCLUSIVE.
- No error rates are claimed from about 8 lab cases.
- The single-reference baseline is shown as a comparison, not as our band.

---

## 14. Exact acceptance criteria for the presentation

Each item is checked by the M4 member on Day 2 and ticked only after seeing it work.

1. **Requests:** submitting the form adds a `requests` row and an audit-log event, and the Command Centre counts change (SQL aggregates, not constants).
2. **Lineage:** for FC-001, the page lists the adapter, manifest, model versions, RAG documents and cache entries read from the registry populated by the real bundle import.
3. **Remediation:** CPU methods (RAG delete, version update, cache invalidation) execute live and write job rows. GPU candidates show their run id, seed, GPU, wall time and adapter hash.
4. **Verification:** every chart plots stored or live-computed values. Changing one stored score in a test flips the verdict (`tests/test_no_hardcoding.py`). No verdict string appears in `app/`.
5. **Release:** the decision comes only from `decide(verdict)`. There is no override control. Rollback never selects a version containing an erased ID (unit test).
6. **Evidence report:** generated from database rows; includes hashes, rules hash, each check with value and threshold, provenance labels, and the "not covered" list.
7. **FC-001 REMOVE** runs end to end with at least two real candidates (one fake, one genuine), whatever verdicts the real numbers give.
8. **FC-004** gives NOT IN MODEL with no forgetting certificate. The naive audit's real output is shown next to it.
9. **FC-003 UPDATE** runs live: stale cache caught → invalidation → re-verification. The history question still explains v1.
10. **FC-002 CORRECT** has real model-level evidence. If R2 failed, it is shown as "retrieval-level correction only" and the failure is logged.
11. All tests pass: `pytest` (contracts, verifier branches with fixtures, serving, gate, rollback, no-hardcoding).
12. Every screen shows LIVE / PRECOMPUTED / SIMULATED / FICTIONAL / SYNTHETIC labels. The app refuses FIXTURE bundles outside dev mode.
13. Slides: Gulati & Wunder on the literature slide; "not found in our searches"; a "What changed since Review 2" slide; no illustrative numbers; every number traceable to an evidence report.
14. Backup recording exists; two rehearsals done.

---

## 15. After 5 December
- Revert to the workflow phases: data at full scale (about 2,000 cases), the full rules file v1, blind Challenge Lab, baselines, relearning probes, subgroups, access levels.
- MVP code is kept, not rebuilt. MVP numbers are reported as a pilot only.
