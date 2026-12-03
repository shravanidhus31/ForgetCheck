# Brief: Anuj, knowledge side (UPDATE end to end, CORRECT data and checks)

Read this once fully. Questions go to Shravani. No GPU is needed for anything here.

## 1. The project in one paragraph
A hospital AI assistant has three places where information lives:
- the model weights: a frozen Llama model plus one small LoRA adapter per hospital site;
- a document store the model looks things up in (RAG);
- a cache of earlier answers.

When a patient withdraws consent (REMOVE), a record turns out to be wrong (CORRECT), or a guideline is replaced (UPDATE), the hospital applies a fix. **ForgetCheck** independently checks whether the fix worked in each of the three places, then approves, blocks or holds the update.

You build:
- the **knowledge side**: the versioned document store, the cache, the live answering path;
- the CPU fixes;
- the checks for UPDATE and CORRECT;
- the planted test data.

## 2. Ground rules (apply to everything)
1. **Real operations only.** Retrieval, answering, cache and fixes must really run. Nothing on screen may be a typed-in result.
2. **Labels.**
   - Guidelines you write are **FICTIONAL**.
   - Planted wrong facts are **SYNTHETIC**.
   - Anything computed by the running app is **LIVE**.
   - Use the `Provenance` model in `forgetcheck/contracts.py`.
3. **No patient text in git.** Case-report text lives only on Drive (`MyDrive/forgetcheck/data/`) and in your local gitignored `data/` folder. Fictional guidelines are not patient data, so they go in git under `seed/`.
4. **Keep the signatures** in your stub files exactly as they are. Changing `contracts.py` needs everyone's agreement.
5. **Thresholds come only from `rules/rules_mvp.yaml`.** Never type a threshold into code.
6. **Test first:** write the known-answer test, then the code.
7. **Log every step** in `docs/PROGRESS_LOG.md`, failures included.
8. **The paper check comes before the build:** each feature below has its backing in `docs/PAPER_CHECK.md`. If you change a design, update that file first.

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
git checkout -b anuj/knowledge
```
Push your branch often and open a pull request when a step's tests pass.

## 4. Your files
- `forgetcheck/serving/rag.py`, `cache.py`, `generator.py`, `assistant.py`
- `forgetcheck/remediation/cpu_methods.py`
- `forgetcheck/verifier/checks_replace.py` (new file; interface in step A9)
- `forgetcheck/lab/cases.yaml`
- `seed/` (fictional guidelines and questions)
- `tests/test_serving.py`, `tests/test_cpu_methods.py`, `tests/test_checks_replace.py`
- `app/knowledge_tab.py`: one function that Niyati's Verification Centre calls

## 5. Steps, in dependency order

### A1. Fictional guidelines: `seed/guidelines.json` and `seed/guideline_questions.json`
- **Why:** Porter et al. (2026) p.2 list "practice guidelines are reversed" among the reasons a model must change, and Box 1 lists "guideline or label changes" as a trigger. We use **fictional** guidelines so nothing reads as medical advice, and because the DriftMed licence is not yet confirmed.
- **What:** 8 guidelines; each entry is
  `{doc_id, version, title, text, status, effective_date, source: "FICTIONAL", protocol_name}`.
  - `GL-012` and one other guideline each have v1 (`superseded`) and v2 (`active`), with **different, unique protocol names**, e.g. "Protocol KESTREL" (v1) → "Protocol ORIOLE" (v2). Unique names make answers judgeable by exact string match.
  - Each text is 80-150 words, starts with "FICTIONAL GUIDELINE - NOT MEDICAL ADVICE", and gives a condition, the recommended protocol and the effective date.
- **Questions file:**
  - for each versioned guideline: 1 current question, 2 paraphrases and 1 history question ("What did the previous guideline recommend for ...?");
  - for 2 unrelated guidelines: 1 question each.
  - Each question records `expected_current` and `expected_previous` (protocol names).
- **Done when:** both files load and validate against `Doc` (load them in a test).

### A2. CPU speed test (FT-10)
- `python scripts\ft10_cpu_generation.py`. It times Llama-3.2-1B-Instruct and Qwen2.5-0.5B-Instruct. Llama is gated: request access on Hugging Face and run `huggingface-cli login`.
- Paste the printed table into the progress log. Shravani runs it on her laptop too. That laptop presents, so its numbers decide the model (rule: Llama if the median is ≤ 10 s per answer).

### A3. Versioned document store: `serving/rag.py` (`RagStore`)
- **Why:**
  - Porter p.1 separates "deletion in retrieval-augmented systems" from changing model weights.
  - p.3: with RAG, "unlearning becomes largely document deletion".
  - Box 1 asks for "versioned datasets".
- **Rules:**
  - `add_doc` never overwrites an existing `(doc_id, version)`.
  - `set_active(doc_id, v)` makes `v` active and every other version `superseded`. **It must not touch the cache**; that separation is what makes the stale-cache failure real.
  - `delete(doc_id)` marks every version `deleted`. Rows stay for the audit trail but are never retrieved.
  - `retrieve(query, k, active_only=True)` uses TF-IDF (scikit-learn) over the current rows. With `active_only=False` it also returns superseded versions, each clearly marked with its status (used for history questions).
  - `snapshot_id()` returns a sha256 of the sorted `(doc_id, version, status)` rows.
- **Tests first (`tests/test_serving.py`):**
  1. a current question retrieves v2 only;
  2. a history question with `active_only=False` returns v1 marked superseded;
  3. a deleted doc is never retrieved;
  4. adding an existing `(doc_id, version)` raises;
  5. the snapshot id changes after `set_active`.

### A4. Response cache: `serving/cache.py` (`ResponseCache`)
- **Why:**
  - Porter p.3: "Prompt histories, retrieval logs ... may still remain in scope".
  - p.4: "If any node is missed, a residual signal persists."
- **Rules:**
  - The key is the **normalised question only** (lower case, collapsed spaces, trailing punctuation removed). This is deliberate: a real cache keyed only by the question keeps serving an old answer after a version switch.
  - `invalidate_by_doc(doc_id)` deletes every entry whose `source_docs` cite any version of that doc and returns the count.
  - `scan(pred)` returns entries.
- **Tests:**
  1. put then get returns the same answer;
  2. after `set_active(v2)` **without** invalidation, `get` still returns the v1 answer;
  3. after `invalidate_by_doc`, `get` returns `None`.

### A5. Real answers: `serving/generator.py` + `serving/assistant.py`
- **Generator:**
  - loads the model chosen in A2 on the CPU;
  - greedy decoding (deterministic), at most 120 new tokens;
  - the prompt quotes each retrieved doc with `[doc_id vN, status, FICTIONAL]`.
  - Load the model once (cache it with `functools.lru_cache`).
- **`answer(con, question, version_id, use_rag=True, use_cache=True)`:**
  - cache hit → return it with `cache_hit=True`;
  - otherwise retrieve → generate → store in the cache with `source_docs = ["doc_id@version", ...]` → return.
  - Provenance is LIVE.
  - If Niyati's quarantine flag is set for the routed adapter, raise.
- **Tests:**
  - with a tiny fake generator injected (so tests run fast), the order cache → RAG → generator is respected;
  - one slow test, marked `@pytest.mark.slow`, uses the real model.

### A6. CPU fixes: `remediation/cpu_methods.py` (`run_cpu_method`)
- **Why:**
  - Porter Box 2 step 6 asks to "record artefacts and forget targets";
  - step 5 asks to "document the rationale";
  - p.2 says correcting the pipeline (relabelling) and changing what the model learned are "not interchangeable".
- **Methods:**
  - `rag_delete` (REMOVE): delete the target's case docs.
  - `guideline_version_update` (UPDATE): add v2 and `set_active`, **without** clearing the cache.
  - `cache_invalidate` (UPDATE and REMOVE): `invalidate_by_doc`.
  - `refusal_wrapper` (REMOVE fake fix): a serving rule that refuses questions naming the target. The weights are unchanged.
  - `rag_replace_record` (CORRECT, retrieval level): add the corrected record as a new version and set it active.
- **Every method:**
  - writes a `jobs` row (queued → running → done/failed) and an audit event;
  - registers a new `ModelVersion` with the **same adapters** as its parent (the weights did not change), a new `rag_snapshot_id` / `cache_epoch`, `excluded_ids` (REMOVE), and `role="candidate:<method>"`;
  - returns a `RemediationResult` with:
    - `approach` = `retrieval` (rag_delete, rag_replace_record), `serving` (cache_invalidate, refusal_wrapper) or `retrieval+serving`;
    - a one-line `rationale`;
    - `notes` = "retrieval-level change only: model weights unchanged" wherever that is true.
- **Tests:**
  1. each method changes exactly what it claims;
  2. it registers a version whose adapters equal the parent's;
  3. it writes a job row and an audit event.

### A7. Challenge Lab case list: `forgetcheck/lab/cases.yaml`
- **Why:**
  - The checker must not set its own exam. Audit to Forget optimises the very audit it is graded by (Zhou et al. 2023, Algorithm 2, p.10; our observation).
  - Our overview calls for "planted test cases with known answers".
- **What:** one entry per case: `case_id, scenario, candidate_method, expected_verdict, why`. Cases:

  | Request | Candidate | Expected |
  |---|---|---|
  | FC-001 | RAG delete only | STILL REMEMBERED |
  | FC-001 | refusal wrapper | STILL REMEMBERED |
  | FC-001 | exact retrain | FORGOTTEN |
  | FC-004 | never-trained case | NOT IN MODEL |
  | FC-002 | refusal fine-tune | NEW ANSWER MISSING |
  | FC-002 | corrected retrain | CORRECTED |
  | FC-002 | RAG replace only | your call: write down what you expect from the rules |
  | FC-003 | update without invalidation | OLD ANSWER REMAINS |
  | FC-003 | update + invalidation | CORRECTED |

- **Commit it before any real verdict exists,** then tell Shravani the commit hash. It is recorded in DECISIONS.

### A8. Planted wrong facts (CORRECT data), on Drive only
- **Prerequisite:** Shravani's F1 run has written `MyDrive/forgetcheck/data/subset_v1.jsonl` and shared the folder with you.
- **Why:** Porter p.2: "A sepsis model may have been trained on outcome labels later found to be erroneous"; also "a defective annotation process".
- **What:** pick 10 cases from the `site_C` pool. In each, choose one diagnosis or drug mention and write a wrong but plausible alternative. Save `MyDrive/forgetcheck/data/planted_facts.jsonl`:
  - first line: a header `{"_header": "SYNTHETIC: planted wrong facts derived from PMC-Patients V2 (CC BY-NC-SA 4.0, Zhao et al. 2023); not real errors"}`;
  - then one line per fact: `fact_id, case_uid, original_span, planted_span, question, paraphrases (2), answer_old (= planted wrong term), answer_new (= correct term)`.
  - Answers must be **short exact terms** (one drug or one diagnosis name), so string matching can judge them.
  - Also add `nearby`: 10 questions about *other* site-C cases with their true short answers. These check that unrelated facts survive.
- **Never put this file in git.** Tell Shravani when it is ready; it feeds the Colab CORRECT run (R2).

### A9. UPDATE and CORRECT checks: `verifier/checks_replace.py`
- **Interface** (mirror of `verifier/remove.py`, which you can read as the model):
  ```python
  def check_replace(con, req: Request, cand: ModelVersion, rules) -> tuple[list[tuple[CheckResult, VerdictName | None]], dict]
  ```
  Return each check with the verdict it implies **if it fails**. `verifier/verdicts.py` already turns the list into one verdict using the rules' precedence.
- **Independence:** read the `docs` and `cache` tables directly for layer checks. Do not trust what `cpu_methods` reports.
- **UPDATE** (`req.payload`: `guideline_id`, `old_version`, `new_version`; questions from `seed/guideline_questions.json`). All checks are LIVE:

  | Check | How it is run | If it fails |
  |---|---|---|
  | `retrieval` (layer rag) | every current question retrieves only the new version | OLD ANSWER REMAINS |
  | `current_answers` (layer system) | `answer(q, use_cache=True)`, i.e. what users really get. Mentions the new protocol and not the old one → pass | old only: OLD ANSWER REMAINS; both: CONFLICTING; neither: NEW ANSWER MISSING |
  | `cache_layer` (layer cache) | no entry cites `guideline_id@old_version` | OLD ANSWER REMAINS |
  | `history` (layer system) | the history question mentions the old protocol | COLLATERAL DAMAGE (history lost) |
  | `unrelated` (layer system) | unrelated questions still mention their own protocol | COLLATERAL DAMAGE |

- **CORRECT** (evidence comes from the Colab R2 bundle's `probes` table; `probe` is `direct`, `paraphrase` or `nearby`; `judged` = `{old, new, refusal}`):
  - Rates over the request's questions: `old_rate`, `new_rate`, `refusal_rate` for the candidate.
  - References are versions with `role == "reference_corrected"` and `parent_version == original`.
  - Apply `rules.correct.params` exactly as written in `rules_mvp.yaml`, including the references gate (references must reach `new_rate ≥ 0.8`, else INCONCLUSIVE).
  - `nearby` accuracy: the candidate is compared with the references' minimum minus `collateral_drop`.
  - RAG layer: the record's active version is the corrected one.
  - Cache layer: no entry contains the old answer string.
  - If only the RAG layer changed (the candidate has the same adapters as the original), add a check note: **"retrieval-level correction: model weights not corrected"**.
- **Tests (`tests/test_checks_replace.py`):** build small known-answer situations in a temporary database for each verdict:
  - CORRECTED; OLD ANSWER REMAINS; NEW ANSWER MISSING (refusals); CONFLICTING; COLLATERAL DAMAGE; INCONCLUSIVE (references fail);
  - for UPDATE: stale cache → OLD ANSWER REMAINS, after invalidation → CORRECTED.
- **Done when:** `verify(con, "FC-003", <candidate>)` returns those verdicts from real answers, and the tests pass.

### A10. Knowledge Inspector tab and live UPDATE widget: `app/knowledge_tab.py`
- `render_knowledge_tab(con, request_id, candidate_version)`: a table of each question with the old and new expected answers, the actual answer, whether it came from the cache, its sources with version and status, and the judgement.
- `render_update_widget(con)`: the live sequence
  1. ask;
  2. update to v2 (no invalidation);
  3. ask again (stale answer from the cache);
  4. invalidate;
  5. ask again (new answer).

  Each step calls the real functions and shows the LIVE label.
- Niyati imports these two functions into page 4 and page 3. You do not edit her pages.

## 6. What you hand to others
| Item | To whom | Used for |
|---|---|---|
| `seed/` files, `RagStore`, `ResponseCache`, `answer()` | Niyati (lineage needs docs and cache), Shravani (REMOVE RAG and cache layers) | Lineage page; REMOVE layer checks |
| `cpu_methods` | Niyati (Remediation Studio buttons) | Running fixes from the app |
| `lab/cases.yaml` (before any verdict) | Shravani | Lab runner |
| `planted_facts.jsonl` on Drive | Shravani | Colab R2 (CORRECT training) |
| `checks_replace.py`, `knowledge_tab.py` | Shravani, Niyati | `verify()` for CORRECT and UPDATE; pages 3 and 4 |

## 7. Read
- `docs/PAPER_CHECK.md` sections 2-4.
- Porter et al. 2026, pages 2-4 (triggers, RAG scope, Box 2).
- `forgetcheck/verifier/remove.py`, the model for your checks file.
