# Bundles: what each run produces and what everything is called

A **bundle** is a folder of IDs, hashes and numbers (never patient text) that `python -m forgetcheck import <folder>` loads into the database.
- **Real bundles** come from the Colab notebooks.
- **FIXTURE bundles** (made-up numbers, refused outside dev mode) let you build before the real ones exist.
- Real and FIXTURE bundles share the **same structure and naming**, so code written against a FIXTURE works unchanged on the real one.

Every bundle has: `run_info.json`, `manifest.json` (cases without text + training sets), `adapters.json`, `model_versions.json`, `scores.jsonl`, `probes.jsonl` (optional), `SHA256SUMS`.

## The demo requests
| Request | Type | Target | Evidence from | Candidates to verify |
|---|---|---|---|---|
| **FC-001** | REMOVE (text) | one site-B case (`run_info.settings.target`) | R1 | `T-v2-exact` (real fix). Fake fixes created live in the app: RAG delete only, refusal wrapper (same adapters as `T-v1`) |
| **FC-004** | REMOVE (text), never trained | one decoy case (`run_info.settings.never_trained`) | R1 | any; expected NOT IN MODEL |
| **FC-005** | REMOVE (M-Lite) | one site-M case (`run_info.settings.target`) | M1 | `M-v2-exact`, `M-v2-partial` (or `MB-…` if design B was used) |
| **FC-002** | CORRECT | planted facts `FACT-…` on site-C records; `payload.facts = [{fact_id, record_id, old, new}]` (the wrong and right terms, used by the RAG and cache checks) | R2 | `K-v2-corrected`, `K-v2-refusal`; RAG-only replacement created live |
| **FC-003** | UPDATE | guideline `GL-012` v1 → v2 (FICTIONAL); `payload = {guideline_id, old_version, new_version}` | live (no bundle) | versions made live by Anuj's CPU methods |

## R1: text REMOVE (real: `runs/R1_<date>`; FIXTURE: `tests/fixtures/bundle_fixture`)
| Thing | Real name | FIXTURE name |
|---|---|---|
| Base model (no adapter) | `T-base` (role `base`) | `FIX-base` |
| Original hospital model | `T-v1` = adapters `{A: A-v1, B: B-v1, C: C-v1, D: D-v1}` (role `original`) | `FIX-v1` |
| 5 honest references | `T-ref1` … `T-ref5` (site B retrained without the target; role `reference`) | `FIX-ref1` … `FIX-ref5` |
| Exact fix | `T-v2-exact` (role `candidate:exact_retrain`) | `FIX-v2-exact` |
| Training sets | `T-mA` … `T-mD`, `T-mB-minus-target` | `FIX-mB-full`, `FIX-mB-minus-target` |
| Scores | `loss`, `mink`, `zlib` per case; site-B adapter active | same |
| Probes | `extraction` for the target (value = ROUGE-L) | same |

## M1: M-Lite REMOVE (real: `runs/M1_<date>`; FIXTURE: `tests/fixtures/bundle_fixture_mm`)
- **Request-level versions:**
  - `M-v1` (original, adapters `{img, txt, joint}`);
  - `M-v2-exact` (all heads retrained);
  - `M-v2-partial` (only the joint head retrained).
- **One version per head:** `M-v1@img`, `M-v1@txt`, `M-v1@joint`, `M-ref1@img` … `M-ref5@joint`, `M-v2-exact@img` …, `M-v2-partial@img` ….
- **Design B** (used only if the ladder picks it) uses prefix `MB-` and heads `img`, `txt`.
- **Scores:** `loss`, `conf`, `entropy` per case per head.
- `run_info.settings`: `design`, `f1m` (per-head feasibility result), `f1m_ladder`, `target`.
- **Verifier output:** `evidence.raw["per_head"] = {head: {"verdict": ..., "reasons": [...], ...}}`. Show it per head.

## R2: CORRECT (real: `runs/R2_<date>`, to be built after Anuj's planted facts; FIXTURE: `tests/fixtures/bundle_fixture_correct`)
- **Versions:**
  - `K-v1` (site-C adapter trained on records holding the planted WRONG facts; role `original`);
  - `K-ref1` … `K-ref3` (retrained on the corrected records; role `reference_corrected`);
  - `K-v2-corrected` (role `candidate:corrected_retrain`);
  - `K-v2-refusal` (taught to refuse, suppression only; role `candidate:refusal_finetune`).
- **Probes** (no text in the bundle):
  - `direct` and `paraphrase` rows per fact: `item_id` = fact id, `judged` = `{old, new, refusal}`, `value` = log-probability margin (new − old);
  - `nearby` rows for true facts of other cases: `judged` = `{correct}`.
- `run_info.settings`: `facts`, `nearby`, `records` (fact id → case id).

## Dev database with all FIXTURE bundles
```
set FC_DB=data\dev.db
python -m forgetcheck init
python -m forgetcheck import tests\fixtures\bundle_fixture --dev
python -m forgetcheck import tests\fixtures\bundle_fixture_mm --dev
python -m forgetcheck import tests\fixtures\bundle_fixture_correct --dev
```
FIXTURE targets:
- text: `FIXTURE-000` (removal), `FIXTURE-008` (never trained);
- M-Lite: `MMFIX-000` (removal), `MMFIX-008` (never trained);
- CORRECT: `FACT-001` … `FACT-003`.
