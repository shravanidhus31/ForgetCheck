# Exactly what to do: 3 Dec (tonight) and 4 Dec

Team: **Shravani (S)**, **Anuj (A)**, **Niyati (N)**. There is no fourth member. Their work is split as follows:
- Challenge Lab case list → Anuj. He writes the expected verdicts before the verifier runs, so the verifier's author does not set its own exam.
- Lab runner and baselines → Shravani.
- Page 6 → Niyati.
- Slides → all three.

Presentation: **5 Dec, 10:00**, on Shravani's laptop. **Feature freeze: 4 Dec, 22:00.**

## What we are building first (the "vertical slice")
Before anything fancy, **one request must travel the whole pipeline on real data**: FC-001, "remove one site-B patient":

> request form → database row → lineage (what this patient touched) → fixes (a fake RAG-only fix and a real retrain) → ForgetCheck verdicts → release gate → evidence report.

Each of us builds one part of that path tonight against the **same contracts** (`forgetcheck/contracts.py`) and the **FIXTURE bundle** (made-up numbers that only exist to test code). Tomorrow at 13:00 we swap the fixture for the real Colab results. If the contracts are respected, nothing else changes.

## Everyone, once (15 min)
```
git clone https://github.com/shravanidhus31/ForgetCheck.git C:\Users\<you>\dev\forgetcheck   # NOT inside OneDrive
cd C:\Users\<you>\dev\forgetcheck
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements-app.txt
set FC_DB=data\dev.db
python -m forgetcheck init
python -m forgetcheck import tests\fixtures\bundle_fixture --dev
python -m pytest -q                       # must say all passed
git checkout -b <yourname>/<feature>      # e.g. anuj/rag-cache, niyati/app-skeleton
```
**Workflow:**
- Work only in your own folders (README table).
- Commit often. Push your branch.
- Open a pull request into `main` when your tests pass. Shravani merges at 13:00 and 18:00 on 4 Dec.
- Append to `docs/PROGRESS_LOG.md` after each step, failures included.

---

## Shravani: tonight
1. **Run F1 on Colab**, the feasibility test: [F1_feasibility.ipynb](https://colab.research.google.com/drive/145cOCe_epSnSpYR4xCBE3XVRS3mDv969).
   - Runtime A100/L4 with High-RAM.
   - Secret `HF_TOKEN`.
   - Run all.
   - Paste the numbers from cells 2 and 5 into the chat.
2. **Share `MyDrive/forgetcheck/data` with Anuj (Viewer)** once F1 has written `subset_v1.jsonl`. He needs the site-C cases for the planted facts. It contains published case-report text (CC BY-NC-SA). Share it with him only, never by public link.
3. **Verifier core** (with Claude): rules loader, the REMOVE checks (two gates, band, decoys, utility, extraction probe, RAG and cache layers), the verdict logic and `verify()`. Tests on the FIXTURE bundle.
4. **Main Colab run R1 notebook** (with Claude), ready to start at 09:00 on 4 Dec.

## Shravani: 4 Dec
| Time | Task | Done when |
|---|---|---|
| 09:00 | Start R1 on Colab: 4 site adapters, 5 references without the target, 1 exact-retrain candidate, scores on all pools, extraction probes | Bundle on Drive with SHA256SUMS |
| 10:00 | Receive Anuj's planted facts and start R2 (CORRECT) | R2 running |
| 13:00 | **Merge pull requests; import R1 into the real database** | Lineage page shows the real manifests |
| 14-18 | `verify()` on the real FC-001 and FC-004; page 4 tabs (reference band, decoys, leakage, utility); lab runner and baselines | Verdicts computed from R1 |
| **18:00** | **★ FC-001 end to end in the app** | Request → report works |
| 19-22 | Import R2; NPO run only if 18:00 was met; slides: problem, literature (Porter, AFS, Gulati & Wunder, our paper), method, results | |

---

## Anuj: tonight (no GPU needed)
1. **`seed/guidelines.json`**: 8 **FICTIONAL** guidelines. This file goes in git (no patient data).
   - Format: a list of objects
     `{doc_id, version, title, text, status, effective_date, source: "FICTIONAL", protocol_name}`.
   - `GL-012` and one other guideline each have **v1 (superseded)** and **v2 (active)**, with different, **unique** protocol names, e.g. "Protocol KESTREL" → "Protocol ORIOLE". Unique names make answers easy to judge by string match.
   - Each text is 80-150 words, says clearly that it is fictional, and gives a condition, the recommended protocol and a date.
   - Also write `seed/guideline_questions.json`. For each versioned guideline: 1 current question, 2 paraphrases and 1 history question ("what did the previous guideline recommend?"). For two unrelated guidelines: 1 question each.
2. **CPU speed test (FT-10):** `python scripts/ft10_cpu_generation.py`.
   - It times Llama-3.2-1B-Instruct and Qwen2.5-0.5B-Instruct on your laptop.
   - Llama needs Hugging Face access to the gated model plus `huggingface-cli login`. If you lack access, the script skips Llama.
   - Paste the printed table into `docs/PROGRESS_LOG.md`.
   - **Shravani: run it on your laptop too.** That is the presenting machine, so its timing decides which model we use.
3. **Start `forgetcheck/serving/rag.py` and `cache.py`.** Keep the signatures exactly as they are.
   - `rag.py`: TF-IDF retrieval with scikit-learn over the `docs` table. `retrieve(active_only=True)` returns only active docs. With `active_only=False` it also returns superseded docs, labelled as superseded.
   - `cache.py`: key = normalised question only (lower case, collapsed spaces). This is deliberate: it is what makes the stale-cache failure real. `invalidate_by_doc(doc_id)` deletes every entry citing any version of that doc.
   - **Test first:** `tests/test_serving.py` must show:
     1. answers come from the active version;
     2. after `set_active(v2)` *without* invalidation, the cache still returns the v1 answer;
     3. after `invalidate_by_doc`, the next answer comes from v2;
     4. a deleted doc is never retrieved.
4. **Challenge Lab case list, `forgetcheck/lab/cases.yaml`.** Commit it **before 13:00 on 4 Dec**, before any verdict exists. For each case write: `case_id`, `scenario`, `candidate_method`, `expected_verdict`, `why`. Cases:
   - FC-001 RAG-delete-only;
   - FC-001 refusal wrapper;
   - FC-001 exact retrain;
   - FC-004 never-trained;
   - FC-002 refusal fine-tune;
   - FC-002 corrected retrain;
   - FC-003 update without cache invalidation;
   - FC-003 update with invalidation.

## Anuj: 4 Dec
| Time | Task | Done when |
|---|---|---|
| 08:00-10:00 | **Planted facts.** From `subset_v1.jsonl` on Drive, pick 10 `site_C` cases. In each, choose one diagnosis or drug sentence and write a wrong version. Save `planted_facts.jsonl` **to Drive only** (`MyDrive/forgetcheck/data/`), never to git. Fields per line: `fact_id`, `case_uid`, `original_span`, `planted_span`, `question`, `paraphrases` (2), `answer_old` (the planted wrong term), `answer_new` (the correct term). First line: the SYNTHETIC header | File on Drive at 10:00; tell Shravani |
| 10-13 | `serving/generator.py` (model chosen by FT-10; greedy decoding) and `serving/assistant.py` (`answer()`: cache → RAG → generator → cache) | `answer()` works on the guidelines |
| 14-18 | `remediation/cpu_methods.py` (rag_delete, guideline_version_update, cache_invalidate, refusal_wrapper) and `verifier/checks_replace.py` (UPDATE rules from `rules/rules_mvp.yaml`) | FC-003 caught before invalidation, passes after, from real answers |
| 19-22 | CORRECT checks on R2; page 4 "Knowledge Inspector" tab; the live UPDATE widget; slides: architecture, CORRECT, UPDATE | |

---

## Niyati: tonight (no GPU needed)
1. **App skeleton.** `app/Home.py` plus these pages:
   - `app/pages/1_Command_Centre_and_Requests.py`
   - `app/pages/2_Lineage.py`
   - `app/pages/3_Remediation_Studio.py`
   - `app/pages/4_Verification_Centre.py`
   - `app/pages/5_Release_and_Evidence.py`
   - `app/pages/6_Audit_Challenge_Lab.py`

   Also write `app/components.py` with:
   - `provenance_badge(prov)`: a coloured label showing LIVE / PRECOMPUTED (run id) / SIMULATED / FICTIONAL / SYNTHETIC;
   - a top banner that says when FIXTURE data is loaded.

   Run with `streamlit run app/Home.py`. **No SQL and no verdict logic inside `app/`.** Pages call the service functions only.
2. **`forgetcheck/registry/lineage.py`**:
   - `was_trained(con, case_uid, version_id)`;
   - `lineage(con, target_id)`.

   Read from the `model_versions`, `adapters`, `manifest_items`, `docs` and `cache` tables. Test them in `tests/test_registry.py` on the FIXTURE bundle: `FIXTURE-000` is in `FIX-v1` but not in `FIX-v2-exact`; `FIXTURE-006` (decoy) is in no version.
3. **`forgetcheck/governance/requests.py`**:
   - `create_request(...)` checks the role table: a `patient` may request REMOVE only, a `guideline_committee` may request UPDATE only. It writes the row and an audit-log event.
   - `set_status(...)`.

   Test in `tests/test_requests.py`.

## Niyati: 4 Dec
| Time | Task | Done when |
|---|---|---|
| 09-13 | Page 1: KPI counts from SQL; a request form whose fields change with the request type (REMOVE: case, reason; CORRECT: record, wrong fact, corrected fact, source; UPDATE: guideline, old and new version, effective date, authority). Page 2: lineage for a chosen request | A new request changes the KPI counts; lineage shows FIXTURE (later real) manifests |
| 14-18 | `governance/gate.py` (`decide()` maps the verdict through `rules_mvp.yaml` "release"); `rollback.py` (newest version whose manifests hold no excluded id); `certificate.py` (built from stored rows, sha256-chained, with a "not covered" list); page 3 (method choice; CPU methods run live; Colab candidates show run id, seed, GPU, time and hash); page 5 (gate decision + report download) | Report downloads; there is no override control |
| 19-22 | `regression.py`; quarantine; page 6 (lab table from `lab/runner.py`); README fresh-install check; slides: demo flow, roadmap | |

---

## Acceptance checklist for 5 Dec 07:30 (S and N check together)
The 14 items in `docs/MVP_PLAN.md` section 14.
