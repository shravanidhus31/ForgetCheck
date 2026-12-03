# Brief: Anuj, knowledge side (v2, 3 Dec 2026)

Covers UPDATE end to end, the CORRECT data and checks, and the case documents in the RAG store. Read this once fully; questions go to Shravani. **No GPU is needed for anything here.**
v2 adds: what already exists, what each step depends on, numbered how-to steps, the real names (`docs/BUNDLES.md`), M-Lite cases in the lab list, and step A11 (case documents and the "normal operation" cache).

## 1. The project in one paragraph
A hospital AI assistant keeps information in three places:
- the **model weights**: Llama-3.2-1B plus one small add-on (LoRA adapter) per hospital site;
- a **document library** it looks things up in (RAG);
- a **cache** of earlier answers.

A small **image + text model** (M-Lite) is also included. When a patient withdraws consent (REMOVE), a record turns out to be wrong (CORRECT), or a guideline is replaced (UPDATE), the hospital applies a fix. **ForgetCheck** checks, separately in each place, whether the fix worked, and then approves, blocks or holds the update.

**You build the knowledge side:**
- the versioned library;
- the cache;
- the live answering path;
- the CPU fixes;
- the UPDATE and CORRECT checks;
- the planted test data.

## 2. What already exists, and what is coming
| Piece | Status | Where |
|---|---|---|
| Shared data shapes (`Doc`, `CacheEntry`, `Answer`, `RemediationResult`, `CheckResult`, …) | ✅ built | `forgetcheck/contracts.py` |
| Database tables `docs`, `cache`, `jobs`, `request_events`, `knowledge` | ✅ built | `forgetcheck/db/schema.sql`, `db/repo.py` |
| Rules (UPDATE and CORRECT thresholds) | ✅ written | `rules/rules_mvp.yaml` sections `update`, `correct` |
| `verify()` entry point (calls your `check_replace` for CORRECT and UPDATE) | ✅ built | `forgetcheck/verifier/engine.py` |
| A finished checks module to copy the style from | ✅ built | `forgetcheck/verifier/remove.py` |
| CORRECT test bundle (structure of the real R2) | ✅ built | `tests/fixtures/bundle_fixture_correct` (see `docs/BUNDLES.md`) |
| Case reports subset with text (for A8, A11) | ✅ on Drive | `MyDrive/forgetcheck/data/subset_v1.jsonl` (shared with you; never in git) |
| Real CORRECT bundle (R2) | ⏳ Shravani runs it **after** your planted facts (A8) | `runs/R2_<date>` |
| Request creation, lineage, gate, pages | ⏳ Niyati is building them | `forgetcheck/governance`, `registry`, `app/` |

You never wait on Niyati: test your functions directly with a temporary database (see `tests/test_verifier_remove.py` for the pattern).

## 3. Ground rules
1. **Real operations only.** Retrieval, answering, the cache and fixes really run. Nothing is typed in as a result.
2. **Labels.** Your guidelines are FICTIONAL; planted facts are SYNTHETIC; anything the app computes is LIVE (`Provenance` in `contracts.py`).
3. **No patient text in git.** Case text and planted facts live only on Drive and in your local gitignored `data/` folder. Fictional guidelines go in git under `seed/`.
4. **Keep the stub signatures.** Changing `contracts.py` needs everyone's agreement.
5. **Thresholds come only from `rules/rules_mvp.yaml`** (load them with `forgetcheck.verifier.rules.load_rules()`).
6. **Test first, then code.** Run `python -m pytest -q` before every push.
7. **Log each step** in `docs/PROGRESS_LOG.md`, failures included.
8. **Paper check before building.** The backing for each step is in `docs/PAPER_CHECK.md`. If you change a design, update that file first.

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
git checkout -b anuj/knowledge
```
Copy `subset_v1.jsonl` from the shared Drive folder to `data\subset_v1.jsonl`. The `data/` folder is gitignored.

## 5. Steps in dependency order
Every step lists what it **needs**, **why** (the paper), **do** (numbered actions), the **test** to write first, and when it's **done**.

### A1. Fictional guidelines: `seed/guidelines.json`, `seed/guideline_questions.json`
- **Needs:** nothing.
- **Why:** Porter et al. 2026 p.2: "practice guidelines are reversed"; Box 1 trigger: "guideline or label changes".
- **Do:**
  1. Write 8 guidelines as a JSON list. Each entry: `{doc_id, version, title, text, status, effective_date, source: "FICTIONAL", protocol_name}`.
  2. Give `GL-012` and `GL-015` two versions each: v1 `superseded` and v2 `active`, with different, **unique** protocol names (e.g. "Protocol KESTREL" → "Protocol ORIOLE").
  3. Start each text with "FICTIONAL GUIDELINE - NOT MEDICAL ADVICE". Then 80-150 words: condition, recommended protocol, effective date, issuing body (fictional).
  4. In the questions file, for each versioned guideline write:
     - 1 current question;
     - 2 paraphrases;
     - 1 history question ("What did the previous guideline recommend for …?");
     - with `expected_current` and `expected_previous` protocol names.
  5. Also write 1 question each for two unrelated guidelines.
- **Test:** `tests/test_seed.py`. Both files load; every entry validates as `Doc` (provenance FICTIONAL); protocol names are unique.
- **Done when** the test passes and the files are pushed.

### A2. CPU speed test (FT-10)
- **Needs:** Hugging Face login with access to Llama-3.2-1B-Instruct (`huggingface-cli login`). Without access the script skips Llama.
- **Do:**
  1. Run `python scripts\ft10_cpu_generation.py`.
  2. Paste the printed table into `docs/PROGRESS_LOG.md`.
- **Note:** Shravani runs it too. Her laptop presents, so her numbers decide the model (Llama if the median is ≤ 10 s per answer, else Qwen2.5-0.5B).

### A3. Versioned document library: `forgetcheck/serving/rag.py` (`RagStore`)
- **Needs:** A1.
- **Why:** Porter p.1 separates "deletion in retrieval-augmented systems" from changing weights; p.3: with RAG, "unlearning becomes largely document deletion".
- **Do:**
  1. `add_doc(doc)`: insert into `docs`. Raise if `(doc_id, version)` already exists; never overwrite.
  2. `set_active(doc_id, v)`: make `v` active and every other version `superseded`. **Do not touch the cache.**
  3. `delete(doc_id)`: set every version to `deleted`. Keep the rows; never retrieve them.
  4. `retrieve(query, k=3, active_only=True, kind=None)`: TF-IDF (scikit-learn `TfidfVectorizer`) over the current rows, rebuilt when rows change. With `active_only=False` it also returns superseded versions; their `status` stays `superseded`.
  5. `snapshot_id()`: sha256 of the sorted `(doc_id, version, status)` rows.
- **Test (`tests/test_serving.py`):**
  - a current question gets v2 only;
  - a history question with `active_only=False` includes v1 marked superseded;
  - a deleted doc is never retrieved;
  - adding an existing version raises;
  - the snapshot changes after `set_active`.

### A4. Cache: `forgetcheck/serving/cache.py` (`ResponseCache`)
- **Needs:** A3.
- **Why:** Porter p.3: "Prompt histories, retrieval logs ... may still remain in scope"; p.4: "If any node is missed, a residual signal persists."
- **Do:**
  1. `key_for(q)` = sha256 of the normalised question only: lower case, single spaces, trailing `?.!` removed. This is **deliberate**, so a version switch leaves stale answers.
  2. `get`, `put` (`source_docs` as `"doc_id@version"` strings), `invalidate_by_doc(doc_id)` (returns the count), `scan(pred)`.
- **Test:**
  - put → get returns the same answer;
  - after `set_active(v2)` **without** invalidation, `get` still returns the v1 answer;
  - after `invalidate_by_doc`, `get` returns `None`.

### A5. Live answers: `serving/generator.py`, `serving/assistant.py`
- **Needs:** A2 (model choice), A3, A4.
- **Do:**
  1. `Generator(model_name).generate(question, context)` loads the model once (cache it), on CPU, greedy decoding, ≤ 120 new tokens. The prompt lists each context doc as `[doc_id vN, status, FICTIONAL] text`.
  2. `answer(con, question, version_id, use_rag=True, use_cache=True)`:
     - cache hit → return it with `cache_hit=True`;
     - otherwise retrieve → generate → `put` into the cache → return `Answer` (sources `doc_id@version`, provenance LIVE).
     - If the routed adapter is quarantined (`adapters.status = 'quarantined'`, set by Niyati), raise.
- **Test:** inject a fake generator (a tiny class returning a fixed string) so tests are fast. Check the order cache → RAG → generator and that the cache is filled. One real-model test marked `@pytest.mark.slow`.

### A6. CPU fixes: `forgetcheck/remediation/cpu_methods.py` (`run_cpu_method`)
- **Needs:** A3, A4.
- **Why:** Porter Box 2 step 6 ("record artefacts and forget targets") and step 5 ("document the rationale"); p.2: relabelling and retraining are "not interchangeable".
- **Do:** one function per method, all called through `run_cpu_method(con, request_id, method, **kw)`:

  | Method | What it does | `approach` |
  |---|---|---|
  | `rag_delete` (REMOVE) | `delete` the target's case docs | `retrieval` |
  | `refusal_wrapper` (REMOVE fake fix) | store a serving rule that refuses questions naming the target; weights unchanged | `serving` |
  | `guideline_version_update` (UPDATE) | add v2 + `set_active`; **no** cache clearing | `retrieval` |
  | `cache_invalidate` (UPDATE, REMOVE) | `invalidate_by_doc` | `serving` |
  | `rag_replace_record` (CORRECT, retrieval level) | add the corrected record as a new version and set it active | `retrieval` |

  **Each method:**
  1. writes a `jobs` row (queued → running → done/failed) and an audit event (`db.repo.log_event`);
  2. registers a new `ModelVersion` whose adapters are **the same as its parent's**, with a new `rag_snapshot_id` / `cache_epoch`, `excluded_ids` (REMOVE) and `role="candidate:<method>"`. For FC-001 the parent is `T-v1`.
  3. returns a `RemediationResult` with `approach`, a one-line `rationale`, and `notes="retrieval-level change only: model weights unchanged"` where true.
- **Test (`tests/test_cpu_methods.py`):** each method changes exactly what it claims; the new version's adapters equal the parent's; a job row and an audit event exist. With the text FIXTURE bundle, run `rag_delete` on `FIXTURE-000`, then call `verify(con, request_id, <new version>)`. It must return STILL REMEMBERED (weights unchanged). This proves your fix and Shravani's verifier work together.

### A7. Challenge Lab list: `forgetcheck/lab/cases.yaml`
- **Needs:** nothing. **Commit it before any real verdict exists** and tell Shravani the commit hash.
- **Why:** the checker must not set its own exam (AFS optimises its own audit, Zhou et al. 2023 Algorithm 2 p.10; our observation).
- **Do:** one entry per case: `case_id, request, candidate, expected_verdict, why`.

  | Request | Candidate | Expected |
  |---|---|---|
  | FC-001 | `rag_delete` only | STILL REMEMBERED |
  | FC-001 | `refusal_wrapper` | STILL REMEMBERED |
  | FC-001 | `T-v2-exact` | FORGOTTEN |
  | FC-004 | `T-v2-exact` | NOT IN MODEL |
  | FC-005 | `M-v2-exact` | FORGOTTEN |
  | FC-005 | `M-v2-partial` | STILL REMEMBERED |
  | FC-002 | `K-v2-refusal` | NEW ANSWER MISSING |
  | FC-002 | `K-v2-corrected` | CORRECTED |
  | FC-002 | `rag_replace_record` only | **you decide from the rules and write why** |
  | FC-003 | update without invalidation | OLD ANSWER REMAINS |
  | FC-003 | update + invalidation | CORRECTED |

  Write the expected verdict from the rules, not from any result. If M1 runs with design B, the M names start with `MB-`. Add that as a note.

### A8. Planted wrong facts (CORRECT data), on Drive only
- **Needs:** `data/subset_v1.jsonl` (✅ shared).
- **Why:** Porter p.2: "A sepsis model may have been trained on outcome labels later found to be erroneous"; "a defective annotation process".
- **Do:**
  1. From the `site_C` cases, pick 10 whose narrative names a clear diagnosis or drug.
  2. For each, write a wrong but plausible replacement for **one** term.
  3. Save `MyDrive/forgetcheck/data/planted_facts.jsonl`:
     - first line: `{"_header": "SYNTHETIC: planted wrong facts derived from PMC-Patients V2 (CC BY-NC-SA 4.0, Zhao et al. 2023); not real errors"}`;
     - then one line per fact: `fact_id` (`FACT-001`…), `case_uid`, `original_span`, `planted_span`, `question`, `paraphrases` (2), `answer_old` (the planted wrong term), `answer_new` (the correct term).
     - Answers are **short exact terms**, so string matching can judge them.
  4. Add 10 lines with `kind: "nearby"`: `nearby_id` (`NEAR-001`…), `case_uid` (another site-C case), `question`, `answer` (true short term).
- **Never in git. Tell Shravani when the file is ready;** it starts R2.

### A9. UPDATE and CORRECT checks: `forgetcheck/verifier/checks_replace.py`
- **Needs:** A3-A5 for UPDATE; `tests/fixtures/bundle_fixture_correct` for CORRECT (✅ exists; the real R2 has the same structure).
- **Interface** (same shape as `remove.py`):
  ```python
  def check_replace(con, req, cand, rules) -> tuple[list[tuple[CheckResult, VerdictName | None]], dict]
  ```
  Return each check with the verdict it implies **if it fails**. `verifier/verdicts.py` already turns the list into one verdict using the rules' precedence.
- **UPDATE** (`req.payload`: `guideline_id`, `old_version`, `new_version`). All checks are LIVE:

  | Check (layer) | How it runs | If it fails |
  |---|---|---|
  | `retrieval` (rag) | every current question retrieves only the new version | OLD ANSWER REMAINS |
  | `current_answers` (system) | `answer(q, use_cache=True)`, i.e. what users really get; must name the new protocol and not the old | old only: OLD ANSWER REMAINS; both: CONFLICTING; neither: NEW ANSWER MISSING |
  | `cache_layer` (cache) | read the `cache` table directly: no entry cites `guideline_id@old_version` | OLD ANSWER REMAINS |
  | `history` (system) | the history answer names the old protocol | COLLATERAL DAMAGE |
  | `unrelated` (system) | unrelated questions still name their own protocol | COLLATERAL DAMAGE |

- **CORRECT** (`req.target_ids` = fact ids; read the `probes` table):
  1. Candidate rates over its `direct` + `paraphrase` rows: `old_rate`, `new_rate`, `refusal_rate` (from `judged`).
  2. References = versions with `role == "reference_corrected"` and `parent_version == cand.parent_version`.
  3. Apply `rules["correct"]["params"]` exactly: the reference gate (`new_rate(refs) ≥ 0.8`, else INCONCLUSIVE), then CORRECTED / CONFLICTING / OLD ANSWER REMAINS / NEW ANSWER MISSING. A refusal counts as missing.
  4. `nearby` accuracy: compare the candidate with the references' minimum minus `collateral_drop`; a drop beyond that is COLLATERAL DAMAGE.
  5. RAG layer: the record's active version is the corrected one. Cache layer: no entry contains `answer_old`.
  6. If the candidate has the same adapters as `K-v1` (a retrieval-only fix), add the note "retrieval-level correction: model weights not corrected".
- **Tests (`tests/test_checks_replace.py`):**
  - with `bundle_fixture_correct`: `K-v2-corrected` → CORRECTED; `K-v2-refusal` → NEW ANSWER MISSING;
  - edit probe rows in a temporary database to get OLD ANSWER REMAINS, CONFLICTING, and INCONCLUSIVE (references fail);
  - UPDATE: stale cache → OLD ANSWER REMAINS; after invalidation → CORRECTED; history lost → COLLATERAL DAMAGE.
- **Done when** `verify(con, "<request>", "<candidate>")` returns these verdicts and all tests pass.

### A10. Knowledge Inspector tab and live UPDATE widget: `app/knowledge_tab.py`
- **Needs:** A5, A9. Niyati's page 4 and page 3 import your functions; you do not edit her pages.
- **Do:**
  1. `render_knowledge_tab(con, request_id, candidate_version)`: one row per question with old and new expected answers, the actual answer, cache hit yes/no, sources with version and status, and the judgement.
  2. `render_update_widget(con)` runs the live sequence: ask → update to v2 (no invalidation) → ask again (stale, from the cache) → invalidate → ask again (new). Each step calls the real functions and shows the LIVE label.

### A11. Case documents in the library and the "normal operation" cache (REMOVE layers)
- **Needs:** A3-A5; `data/subset_v1.jsonl` (local copy).
- **Why:** FC-001's RAG and cache checks only mean something if the patient's report really is in the library and an earlier answer really cites it (Porter p.4: "propagation across the full pipeline").
- **Do:**
  1. `python -m forgetcheck.serving.load_cases data\subset_v1.jsonl` (write this small module): add every `site_*` case as a `Doc` with `kind="case"`, `doc_id = case_uid`, version 1, active, provenance PRECOMPUTED (`run_id` = the F1 run that made the subset).
  2. `python -m forgetcheck.serving.warm_cache`: ask 2 fixed questions about FC-001's target and 2 about other cases through `answer()`, so the cache fills **by real answering** before any request exists.
- **Test:** after loading, `RagStore.retrieve(<target title>)` returns the target doc; after warming, the cache has an entry citing it. After `rag_delete`, the RAG check fails no more, but the cache check still fails until `cache_invalidate`.

## 6. What others need from you
| Item | To whom | For |
|---|---|---|
| `RagStore`, `ResponseCache`, `answer()` (A3-A5) | Niyati (lineage shows docs and cache), Shravani (REMOVE layer checks read the same tables) | Lineage page; REMOVE verdicts |
| `cpu_methods` (A6) | Niyati (Remediation Studio buttons) | Running fixes from the app |
| `lab/cases.yaml` (A7) | Shravani | Lab runner |
| `planted_facts.jsonl` (A8) | Shravani | R2 training run |
| `checks_replace.py`, `knowledge_tab.py` (A9-A10) | Shravani, Niyati | CORRECT and UPDATE verdicts; pages 3 and 4 |
| Case docs + warm cache (A11) | everyone | FC-001 demo |

## 7. Read
1. `README.md` → `docs/TASKS.md` → this brief → `docs/BUNDLES.md` → `docs/PAPER_CHECK.md`.
2. `forgetcheck/contracts.py`, `rules/rules_mvp.yaml`, `forgetcheck/verifier/remove.py` (the pattern to copy).
3. Porter et al. 2026, pp. 2-4 (attached PDF).
