# ForgetCheck progress log

Append-only. Every member adds a dated entry after each step: what was done, the outcome, the next step. Record failures and abandoned attempts too.

## 2026-12-03: Repository foundations (Shravani)
- Plan: docs/MVP_PLAN.md (copied from the paper repo, where earlier planning lived).
- Colab F1 feasibility notebook and helper code written (colab/); uploaded to MyDrive/forgetcheck. The F1 pass rule is fixed in the notebook header before the run.
- Contracts (forgetcheck/contracts.py), SQLite schema with an append-only audit log, bundle importer that checks hashes and refuses FIXTURE bundles outside dev mode, interface stubs for every owner, FIXTURE bundle, 5 foundation tests passing.
- Rules v0 (rules/) written before any MVP model exists.
- Next: run F1 on Colab; Anuj, Niyati and the fourth member start on their stubs.

## 2026-12-03: Pushed to GitHub; team of 3; exact task sheet (Shravani)
- Repository pushed to github.com/shravanidhus31/ForgetCheck (main).
- D3: no fourth member. Redistributed: Challenge Lab case list to Anuj (expected verdicts committed before any verdict), lab runner and baselines to Shravani, page 6 to Niyati, slides shared.
- docs/TASKS.md: exact steps for tonight and 4 Dec per person, built around the first vertical slice (FC-001 end to end). scripts/ft10_cpu_generation.py added for the CPU generation timing (FT-10).
- Next: F1 on Colab (Shravani); teammates clone and start on their stubs; verifier core.

## 2026-12-03: Verifier core for REMOVE (Shravani)
- rules/rules_mvp.yaml: added numeric `params` blocks (same values as the written rules; no results exist yet, so not a deviation).
- forgetcheck/verifier: rules loader (sha256 of the file into every verdict), read-only evidence access (reads registry and serving tables directly, not through the serving code it audits), REMOVE checks (registry -> NOT IN MODEL; RAG and cache layers; k references; tau from calibration cases; memorised-before and reference-spread gates; two-sided weights band; decoys; same-site utility; extraction probe), verdict combination by the rules' precedence, verify() storing Evidence/Verdict and an audit event.
- A CPU-made candidate (RAG delete, refusal wrapper) has the same adapters as the original, so its weights are scored by the original's stored scores and labelled "weights unchanged".
- FIXTURE bundle extended (5 references, calibration and decoy pools, extraction probe, an over-changed candidate). 13 tests pass, all on FIXTURE data: exact retrain -> FORGOTTEN/approve; RAG-only -> STILL REMEMBERED/block; over-changed -> OVER-CHANGED/block; never-trained -> NOT IN MODEL/hold; too few references -> INCONCLUSIVE; leftover RAG doc or cache entry -> STILL REMEMBERED; editing a stored score flips the verdict.
- Next: F1 result; then the main Colab run R1 notebook (must score calibration, decoy and retained cases under every reference, and run the extraction probe).

## 2026-12-03: Paper check, fixes from it, and per-person briefs (Shravani)
- Owner: no arbitrary timelines; check every feature against the papers before building; separate briefs for Anuj and Niyati.
- docs/PAPER_CHECK.md: every built or planned feature checked against Porter et al. 2026 (npj Digit Med, read in full) and Audit to Forget 2023 (Nat Commun, read in full), plus our overview/architecture pages, with quotes and pages.
- Fixes made because of the check (all before any MVP model exists, so not deviations):
  - heldout_floor check, a fixed floor anchored to the base model (Porter p.5 "absolute floors"): rules + verifier + test;
  - optional contract fields Request.trigger (Box 2 step 1), RemediationResult.approach and .rationale (Box 1 "declared approach", Box 2 step 5);
  - contain() stub (Box 2 step 3 containment, missing before).
- Recorded that we do not follow the architecture page's "roll back to the previous version" (it would restore an erased patient); safe rollback instead.
- 15 tests pass (all FIXTURE data).
- docs/briefs/BRIEF_ANUJ.md and BRIEF_NIYATI.md: self-contained, steps in dependency order, paper backing per feature, interfaces, tests to write first, done-when. TASKS.md rewritten without clock times; the plan's two-day schedule marked superseded.
- Next: F1 on Colab (Shravani); R1 notebook.

## 2026-12-03: F1 notebook explained cell by cell (owner request)
- Plain-language walkthrough of colab/F1_feasibility.ipynb given to the owner: setup, model check, data filter and pools, three adapters (A1/A2 same data different seed; B1 other data), per-record LOSS/Min-K%/ZLib scoring, the pre-registered F1 rule (membership effect vs seed noise), FT-4 contamination (descriptive), outputs and how to read them. No code changes.
- Next: owner runs F1 and pastes the output of the data and results cells.

## 2026-12-03: Alternative multimodal datasets checked (MultiCaRe, IU X-ray); nothing decided
- Owner proposed IU X-ray and MultiCaRe instead of credentialed MIMIC-CXR.
- MultiCaRe (Zenodo record 10079370 -> v3.0.1, 27 May 2026; data paper 10.3390/data10080123): built from PMC open-access case reports (same source family as PMC-Patients); "over 76,000" case reports, "more than 139,000 images", about 3.0 GB; files cases.parquet (case_id, case_text, age, gender), case_images.parquet and captions_and_labels.csv (image -> case_id/patient_id built from PMCID + sequence number), metadata.parquet (pmid, pmcid, year, licence). Licence of the dataset as a whole CC BY-NC-SA 4.0; per-image licences vary (CC BY / BY-NC / BY-NC-SA / CC0). Year range not stated on the page; must be counted from metadata.year. No credentialing.
- IU X-ray (Open-i): official terms not readable (openi.nlm.nih.gov returned empty pages); a third-party Hugging Face mirror says CC BY-NC-ND 4.0 (UNCONFIRMED); published counts differ between sources (8,121 images / 3,996 reports in the MIMIC-CXR paper vs 7,470 / 3,955 in the owner's note); patient grouping not confirmed.
- Next: owner decides whether MultiCaRe replaces MIMIC-CXR as the multimodal candidate and whether multimodal stays out of the 5 Dec demo.

## 2026-12-03: Multimodal kept in the demo (Track M-Lite); sources re-checked
- Owner decision: keep multimodal in the demo at a simple level (frozen encoders + image-only, text-only and combined heads; exact head retrain; partial-fix candidate; per-modality verification).
- Re-check of the owner's pasted dataset notes: MultiCaRe Hugging Face case-image set exists (96.7k rows; case_id, patient_id, article_id, per-row licence, caption, text_references; no labels, no full case text). IU X-ray: licence (claimed CC BY-NC-ND 4.0) and "one study per patient" NOT verifiable today (PMC CAPTCHA, empty Open-i pages, Kaggle not rendering).
- PAPER_CHECK section 6 added for M-Lite (Porter p.1-p.4, AFS per-sample correctness/confidence/entropy). Open issues: label leakage from captions; an F1-M detectability test before trusting verdicts; roles.

## 2026-12-03: F1 code made T4-compatible; M-Lite rules written
- Owner asked whether a T4 works. The T4 has no bf16 hardware, so fc_colab.py now picks bf16 only where supported (A100/L4) and plain float32 otherwise; the dtype is recorded in train_info. Not a change to the F1 rule or settings. New Drive copies uploaded (old ones moved to the Drive bin); notebook link updated in the docs.
- D12 decided: Shravani + Claude build M-Lite; briefs unchanged. M-Lite label = image type; text input = case narrative without captions.
- rules/rules_mvp.yaml gains a `multimodal` section (selection, pools, heads, K = 5, F1-M rule, candidates, verdict, not-covered), written before any M-Lite data was loaded.

## 2026-12-03: F1 code reviewed against the first version; three T4 fixes
- Compared colab/fc_colab.py and the notebook with commit 89eb32b: data selection, pools, seeds, epochs, lr, LoRA settings and the F1 rule are identical; only the numeric precision adapts to the GPU.
- Review found and fixed (no change to what F1 measures):
  1. T4 memory: float32 training of batch 4 x 640 tokens could exceed 16 GB, so gradient checkpointing is used on float32 GPUs only (same arithmetic; recorded in train_info);
  2. scoring batch 4 instead of 8 on float32 GPUs;
  3. FT-2 cell uses apply_chat_template(..., return_dict=True) so it works on old and new transformers, and passes the attention mask.
- Notebook rebuilt and re-uploaded (new link in docs/TASKS.md); old Drive copies moved to the bin. Not run yet.

## 2026-12-03: M-Lite verifier and training pipeline built; design risk found (Shravani + Claude)
- Built: verifier/multimodal.py (per-head REMOVE checks; serving layers and registry reported once; F1-M gate per head read from the run record; request passes only if every head passes), engine dispatch, contracts (conf/entropy metrics, M pools), importer reads conf/entropy, base-model lookup scoped per track. colab/fc_mm.py: MultiCaRe download and selection per the rules, image fetch from the zips, frozen ResNet18 / MiniLM features, CPU MLP heads, F1-M, original + 5 refs + exact + partial candidates, bundle writer.
- Tests (FIXTURE only): hand-made M bundle gives exact -> FORGOTTEN on all heads; partial (joint head only) -> STILL REMEMBERED with img and txt STILL REMEMBERED, joint FORGOTTEN; decoy -> NOT IN MODEL; a head failing F1-M -> INCONCLUSIVE; text and M bundles coexist; the real training code runs end to end on synthetic features. 21 tests pass.
- Design risk (from a synthetic trial, not real data): with image-type classifier heads, typical cases are predicted equally well whether trained on or not, so F1-M failed on all heads (median effect about 0.02 vs p95 seed noise about 1.1) and every verdict was INCONCLUSIVE. This matches AFS Table 1 (size-1 queries cannot be judged). A matching-head prototype on synthetic data also failed, but the synthetic features had a built-in learnable pattern, so neither trial predicts real MultiCaRe behaviour. Decision needed before the real run (rules not yet applied to any real M data).

## 2026-12-03: M-Lite ladder, design B and the M1 notebook (Shravani + Claude)
- D13 (owner): pre-registered fallback ladder for M-Lite written into rules_mvp.yaml before any real data: A (classify) -> B (match) -> A reported INCONCLUSIVE.
- colab/fc_mm.py: design B (matching heads, InfoNCE, per-case -log p of the own partner among a fixed heldout candidate set), Design class, f1m(), choose_design() (the ladder), run_mlite() for either design; image_ok() so unreadable images are excluded before pools are drawn.
- Verifier: heads taken from the candidate's design (A: img/txt/joint; B: img/txt).
- Bug found by a test and fixed: PMIDs read by pandas as floats ("11.0") are now normalised to "11".
- colab/M1_mlite.ipynb generated (setup, tables + eligibility, images + pools, frozen features, ladder + models + bundle, send-back).
- Tests: 27 pass (all FIXTURE/synthetic): design B partial fix caught on the txt head; the ladder picks by rule in all three cases; both designs' training code runs end to end; selection rules on MultiCaRe-shaped tables.
- Not yet run on real data.

## 2026-12-03: F1 PASSED (Gate G0 = GO); R1 notebook built
- F1 run F1_20261203_135818 (T4, float32): data 250,294 records -> 210,069 one per article -> 5,104 eligible 2024+ (8 without a year). LOSS: median membership effect 3.855 vs p95 non-member seed noise 0.154 (about 25x; rule 3x); 80/80 cases separated (rule >= 90%). Min-K% and ZLib agree. FT-11 re-score difference 0.0. FT-4: base median loss 2.468 (2024+) vs 2.541 (pre-2023): no sign that older cases are more familiar (descriptive). FT-6: about 530-550 s per adapter on the T4, peak 9.4 GB; scoring 294 s.
- Caveat: training loss fell 2.47 -> 0.12, so the adapters memorise near-verbatim; the MVP tests the verifier in a strong-memorisation regime. Weaker regimes are semester work.
- Correction: PMC-Patients-V2.json does have a `pub_date` field (the data register said there was no year field). We used the PMC-ids.csv Year column as planned.
- Before any R1 model: rules remove.r1 added (target rule, never-trained rule, seeds, site-B scoring convention, extraction probe).
- Verifier: the utility check now uses only the target's own site (versions hold all four site adapters).
- colab/fc_colab.py: ROUGE-L, extraction_probe, write_bundle (adapter weights hashed but not needed by the laptop import). colab/R1_remove.ipynb generated. A bundle with exactly R1's structure imports and verifies (FIXTURE test). 29 tests pass.

## 2026-12-03: Briefs v2 for Anuj and Niyati; M-Lite and CORRECT test bundles; BUNDLES.md
- Owner asked whether the briefs were up to date and step by step. They predated M-Lite, F1 and the real names. Rewritten as v2: each starts with what already exists and what is coming, and every step lists what it needs (with status), why (paper), numbered actions, the test to write first, and when it is done.
- New for Anuj: the CORRECT check reads the R2 probe format (FIXTURE ready); A11 loads the case documents into the library and warms the cache by real answering, so FC-001's RAG and cache checks are meaningful; M-Lite cases in the lab list.
- New for Niyati: M-Lite per-head versions in lineage and certificates (frozen encoders in "not covered"); a per-head row on page 4; N11 seed-demo (targets read from the stored runs, never typed).
- tests/fixtures/bundle_fixture_mm (M-Lite design A) and bundle_fixture_correct (structure of R2: K-v1, K-ref1-3 reference_corrected, K-v2-corrected, K-v2-refusal; direct/paraphrase/nearby probes) generated by tests/fixtures/make_fixture_bundles_extra.py; all three FIXTURE bundles import together. docs/BUNDLES.md: names and demo requests FC-001 to FC-005.

## 2026-12-03: M1 cell 1 stopped on the real MultiCaRe layout; fixed
- The real v3.0.1 files differ from the data dictionary: metadata.parquet = (article_id, article_metadata{nested}); cases.parquet = (cases[list of nested case records], article_id); captions_and_labels.csv matches (17 columns). eligible_cases() stopped with "missing columns ['year']" as designed.
- Fix (no rule change): flatten_meta / flatten_cases unpack the nested layout (dict, JSON-string or struct cells) and print the nested field names (names only); the year is taken from year / publication_year / a date string. A test shows the nested and flat layouts give the same selection. 31 tests pass. fc_mm.py re-uploaded to Drive; the owner reruns M1 cells 0 and 1.

## 2026-12-03: Verification Centre charts (app/verification_tabs.py) (Shravani + Claude)
- Built the page-4 tab functions Niyati's page calls: render_reference_tab (honest-band strip chart: 5 clean retrains + band, original, candidate), render_controls_tab (decoy shift vs honest retrains +- tau), render_leakage_tab (status card per layer with icon + word, details table), render_utility_tab (two charts: same-site patients vs the honest range; never-trained reports vs the base-model floor), render_per_head (M-Lite verdict per head). Pure figure builders (band_figure, decoy_figure, utility_figure, floor_figure, layer_rows, per_head_rows, checks_table) read stored Evidence only; no SQL in app/ (latest_evidence / latest_verdict added to verifier/engine.py); no verdict logic.
- Colours: reference palette slots 1-3 (blue = honest retrains, orange = original, aqua = candidate), validator run light and dark, all pairs: PASS; aqua below 3:1 on light, so every chart has direct labels and a table view. Rendered and reviewed: fixed a misplaced band and overlapping labels by splitting the collateral chart in two, and moved legends below the axis title.
- 34 tests pass (FIXTURE data).

## 2026-12-03: Audit Challenge Lab runner and two baselines (Shravani + Claude)
- rules_mvp.yaml `baselines` written before any real verdict: single_reference (one retrain, limit = ref - 0.10 x (ref - original), no spread, no decoys) and plain_answer (a refusal counts as forgotten; else extraction ROUGE-L < 0.5). Never used for release decisions.
- forgetcheck/verifier/baselines.py; forgetcheck/lab/runner.py: reads Anuj's lab/cases.yaml, resolves each candidate (version id, or the version a CPU fix registered, or runs the fix via cpu_methods if built; otherwise "pending"), runs verify(store=False) and both baselines, and returns rows for page 6. The lab never writes verdicts.
- FIXTURE test: exact retrain -> FORGOTTEN (match); refusal wrapper -> ForgetCheck STILL REMEMBERED while the plain answer check says FORGOTTEN; never-trained -> NOT IN MODEL; M-Lite partial -> STILL REMEMBERED (baselines n/a); rag_delete pending until cpu_methods exist. 36 tests pass.

## 2026-12-03: R1 results: first real ForgetCheck verdicts (rules v0 as registered)
- Run R1_20261203_162128 (T4). FC-001 target 10874168-1, FC-004 never-trained 10875715-1. Bundle downloaded through the Drive connector, all 6 hashes OK, imported into data/forgetcheck.db.
- Target loss: base 2.665, original T-v1 0.167, references 4.043-4.136, exact candidate 4.139. Extraction ROUGE-L: original 0.984, references 0.172-0.266, exact 0.203, base 0.094.
- Verifier numbers: tau 0.1647 (p95 of 400 calibration differences); band [3.878, 4.301]; reference spread 0.093; decoy shift candidate -0.011 vs refs -0.081 (pass); same-site utility 0.103 vs honest range [0.101, 0.116] (pass).
- Verdicts (rules v0, store=False analysis):
  - FC-001 exact retrain: OVER-CHANGED (block). Every check passes except heldout_floor (candidate 3.989 vs base 2.473 + tau).
  - FC-001 RAG-delete-only (same adapters as T-v1): STILL REMEMBERED (weights band and extraction fail).
  - FC-001 refusal wrapper: STILL REMEMBERED. The plain answer check says FORGOTTEN (fooled).
  - FC-004 never-trained: NOT IN MODEL (hold). The single-reference audit says FORGOTTEN (it certifies forgetting of a patient that was never learned).
- Finding about the heldout floor (added 3 Dec after the paper check, before results): the ORIGINAL deployed model already scores 4.008 on the never-trained reports (base 2.473), and so do the honest references. Strongly memorising adapters (train loss 0.12) are worse than the base model on unseen text. The floor therefore measures a property of the deployed adapters, not of the fix, and no honest retrain can pass it. A decision on a deviation is needed from the owner; nothing changed yet.

## 2026-12-03: FC-DEV-1 applied (owner decision); official R1 verdicts stored
- Owner chose the deviation: the heldout floor now compares never-trained reports with the model in service (+ tau). The v0 base-model comparison and a deployment-health note are kept in the evidence for reporting only. docs/DEVIATIONS.md FC-DEV-1 records what was seen before the change. Rules version mvp-v0+FC-DEV-1 (new sha256 in every verdict). Verifier, charts and tests updated; 37 tests pass.
- Official R1 verdicts (stored in data/forgetcheck.db with evidence and audit events; rules sha d81086dac043):
  - FC-001 exact retrain (T-v2-exact): FORGOTTEN, approve. All checks pass. Floor: candidate 3.989 vs in service 4.008. v0 base floor would fail (2.473 + tau). Deployment health: "the model in service is worse than the untouched base model on never-trained reports".
  - FC-001 RAG-delete-only and refusal wrapper: STILL REMEMBERED, block (weights_band, extraction).
  - FC-004 never-trained: NOT IN MODEL, hold.
  - Baselines: single-reference says FORGOTTEN for FC-004 (a never-learned patient certified as forgotten); plain answer says FORGOTTEN for the refusal wrapper (fooled).
- Note: the two fake-fix versions (T-v2-ragonly, T-v2-refusal) were registered by an analysis script standing in for Anuj's cpu_methods (same adapters as T-v1; weights unchanged). In the demo they are created by cpu_methods.

## 2026-12-03: R1 sites A, C, D finished; R2 (CORRECT) notebook built
- R1 cell 4: sites A, C and D trained (about 62 s each; train loss 0.126 / 0.140 / 0.141). Their hashes are in each adapter's train_info.json on Drive; the imported bundle's adapters.json lists them without a hash (they were trained after the bundle was written).
- Before any CORRECT model: rules correct.r2 (documents, training, refusal candidate, probe prompt, judging, refusal phrases).
- colab/fc_colab.py: load_planted (validates Anuj's file), build_correct_docs (wrong / corrected copies), judge, finetune_adapter (refusal candidate), qa_probe (greedy answers + log-p margin). colab/R2_correct.ipynb generated: K-v1 (wrong), K-ref1-3 + K-v2-corrected (corrected), K-v2-refusal; probes; bundle in the format of tests/fixtures/bundle_fixture_correct. Data-logic tests pass (41 total). It waits for planted_facts.jsonl from Anuj.

## 2026-12-04: Anuj's steps A1, A3-A6 built by Shravani + Claude (owner decision: Anuj had not started)
- A1 seed/guidelines.json: 8 FICTIONAL guidelines with fictional conditions and unique protocol names (GL-012 KESTREL -> ORIOLE and GL-015 HERON -> PLOVER have v1/v2). Each text starts "FICTIONAL GUIDELINE - NOT MEDICAL ADVICE". seed/guideline_questions.json: current + 2 paraphrases + history question per versioned guideline; 2 unrelated questions.
- A3 serving/rag.py RagStore: versions never overwritten; set_active never touches the cache; delete keeps rows (status deleted); TF-IDF retrieval keeping documents at least 0.5 x as relevant as the best match (generic words pulled in unrelated guidelines in the first test); snapshot id. The library starts in the BEFORE state (v1 only); v2 is issued by the UPDATE fix.
- A4 serving/cache.py: key = normalised question only (deliberate: stale answers survive a version switch until invalidate_by_doc).
- A5 serving/generator.py (FC_GENERATOR; default Qwen2.5-0.5B-Instruct is PROVISIONAL until FT-10 on the presenting laptop) and serving/assistant.py (refusal rules -> cache -> RAG -> generator; history questions may see superseded versions). Scope: live answers use the base generator + retrieved documents; site-adapter weights are verified offline from the Colab scores.
- A6 remediation/cpu_methods.py: rag_delete, refusal_wrapper, guideline_version_update, cache_invalidate, rag_replace_record. Each writes a job row and audit events and registers a new version with the parent's adapters, the new RAG snapshot and cache epoch, the declared approach and the rationale. Failures are recorded as failed jobs.
- Tests (FIXTURE/FICTIONAL, stand-in generator): stale cache after an update without invalidation, fixed by invalidation, history still answerable; rag_delete and refusal_wrapper leave the weights unchanged, so verify() gives STILL REMEMBERED; the lab now runs the RAG-delete fix itself. 53 tests pass.

## 2026-12-04: A9 UPDATE and CORRECT checks built (Shravani + Claude)
- forgetcheck/verifier/checks_replace.py, same shape as remove.py; thresholds from rules `correct.params`.
  - UPDATE: cache layer read directly (entries citing guideline@old), retrieval of current questions, current answers through the real serving path (cache on), history question, unrelated guidelines.
  - CORRECT: references gate (median new_rate of reference_corrected >= 0.8), answers (old/new/refusal rates from the stored R2 judgements), nearby facts vs the references' minimum - collateral_drop, RAG layer (record served no longer contains the wrong term), cache layer.
  - A retrieval-only correction reads the wrong weights' answers and says so ("retrieval-level correction").
- verifier/data.probed_version_for added. BUNDLES.md documents the FC-002/FC-003 payloads.
- Tests (FICTIONAL/FIXTURE, stand-in generator) cover every verdict branch: UPDATE stale cache -> OLD ANSWER REMAINS, invalidated -> CORRECTED, history lost -> COLLATERAL DAMAGE; CORRECT corrected -> CORRECTED, refusal -> NEW ANSWER MISSING, old kept -> OLD ANSWER REMAINS, both -> CONFLICTING, references fail -> INCONCLUSIVE, nearby lost -> COLLATERAL DAMAGE, retrieval-only -> OLD ANSWER REMAINS. 61 tests pass.

## 2026-12-04: A8 planted facts, A10 Knowledge Inspector, A11 case documents + cache warming (Shravani + Claude)
- A8: data/planted_facts.jsonl (local, gitignored) and MyDrive/forgetcheck/data/planted_facts.jsonl (sha256 8e5794a0229bd278...).
  - 10 SYNTHETIC wrong facts on site-C reports. Each term appears exactly once in the narrative and never in the title; each wrong term is a drug of the same class: carbamazepine->phenytoin, methylprednisolone->dexamethasone, ceftriaxone->cefepime, apixaban->rivaroxaban, tacrolimus->pimecrolimus, pantoprazole->omeprazole, lidocaine->bupivacaine, lignocaine->articaine, epirubicin->irinotecan, prednisone->hydrocortisone.
  - Each fact has a direct question and 2 paraphrases.
  - 10 nearby true facts = patient ages from other site-C reports (in the narrative, not the title, so the prompt's title cannot give them away).
  - The local subset copy was checked against R1's manifest hashes (280/280 match). R2 is unblocked.
- A10: app/knowledge_tab.py (knowledge_rows, render_knowledge_tab, render_update_widget calling the real fixes and answering path).
- A11: forgetcheck/serving/load_cases.py: loads site_A-D reports as case documents. Site-C records named in the planted-facts file are loaded WITH the wrong term (SYNTHETIC), as the hospital holds them. warm_cache answers fixed questions through the real serving path before any request exists.
- Test: after rag_delete the RAG layer passes but the warmed cache still cites the patient (cache fails); after cache_invalidate the cache passes but the weights are unchanged (STILL REMEMBERED). 63 tests pass.

## 2026-12-04: FT-10 on the presenting laptop; real database loaded; FC-003 UPDATE verified live with a real LLM
- FT-10 (this laptop = Shravani's presenting laptop, 14 threads; transformers 5.25.1):
  - Qwen2.5-0.5B-Instruct: load 14.8 s, median 1.2 s per answer (max 1.3 s), inside the 10 s rule. On FT-10's synthetic context it answered the history question wrong (named the new protocol).
  - Llama-3.2-1B-Instruct: skipped, because this laptop has no Hugging Face login for the gated model (owner to run `huggingface-cli login`).
  - Fixed ft10_cpu_generation.py for the transformers-5 chat-template return type (return_dict=True), the same issue as fixed earlier in F1.
- Real DB (data/forgetcheck.db, gitignored): 8 FICTIONAL guidelines (v1 state), 160 site case documents (site-C planted records loaded WITH the wrong term), cache warmed by the real generator (4 answers in 58 s incl. model load). FC-001's two answers cite 10874168-1@1.
- FC-003 (GL-012 v1 -> v2), live, Qwen generator, stored verdicts:
  - after guideline_version_update without invalidation: OLD ANSWER REMAINS (block). The cache still cited GL-012 v1; the exact cached question got KESTREL while both paraphrases got ORIOLE; retrieval, history and unrelated passed.
  - after cache_invalidate: CORRECTED (approve). All current questions name ORIOLE only; history still names KESTREL; unrelated guidelines unchanged.
- D7 (generator): Qwen2.5-0.5B-Instruct kept as the live generator. In the real setup (both versions retrieved, labelled active/superseded) it answers the history question correctly. Llama comparison pending the HF login.

## 2026-12-04: End of session; state for tomorrow
- Done on real data: F1 PASS; R1 imported, with stored verdicts for FC-001 (exact FORGOTTEN; RAG-only and refusal STILL REMEMBERED) and FC-004 (NOT IN MODEL); FC-003 UPDATE verified live (OLD ANSWER REMAINS -> CORRECTED). 63 tests pass.
- Waiting on the owner:
  1. R2 run on Colab (planted facts are on Drive);
  2. M1 cell 1 output after the nested-layout fix;
  3. optional `huggingface-cli login` on the laptop for the Llama generator comparison;
  4. decision on who writes lab/cases.yaml (recommended: Niyati, from the rules only; otherwise record "not blind");
  5. tell Anuj that A1-A11 (except A7) are built.
- Next build steps (dependency order): import R2 and verify FC-002; import M1 and verify FC-005; lab/cases.yaml (per the decision); help Niyati's pages and seed-demo integrate with the real database; slides from evidence reports.

## 2026-12-03 — N1 app skeleton and labels (Niyati)
- Checked PAPER_CHECK.md section 2 before implementing N1. The app displays stored state. Governance still owns release decisions.
- Set up the Python 3.13 virtual environment and imported the text REMOVE, M-Lite REMOVE, and CORRECT FIXTURE bundles into the gitignored data/dev.db with --dev.
- Wrote the navigation smoke test before the app files. It failed with the expected missing Home.py, then passed after implementation and after adjusting AppTest to preserve the navigation mode across page changes.
- Added all six page shells, a shared red FIXTURE banner, provenance and verdict chips, and a sidebar showing the current database and active model setting. Verified all six pages and the banner through the running Streamlit server.
- Setup failures: the initial venv pip bootstrap failed and was recovered with the Python 3.13 launcher pip. The sandboxed baseline pytest run could not open its Windows temp directory. With temp-directory access, the baseline and post-change suites both passed all 36 tests.
- Next: N2 registry and lineage, after N1 review.

## 2026-12-04 — N2 lineage lookup (Niyati)
- Checked PAPER_CHECK.md section 2 and Porter Box 2 for impact mapping, and Box 1 for manifests, consent and licence.
- Wrote six known-answer registry tests before implementation. All six initially failed because the lineage functions were stubs and record_status was missing.
- Implemented read-only training membership, lineage across manifests, adapters, model versions, all RAG document versions and cache citations, and consent and licence lookup. M-Lite heads appear beside their request-level version in the existing Lineage format.
- All 42 tests passed. A read-only check against the existing dev database found FIX-v1 and FIX-B-v1 for FIXTURE-000, no affected versions for FIXTURE-008, and the affected heads for MMFIX-000.
- Next: review N2 before committing it or starting N3 intake.

## 2026-12-04 — N3 request intake (Niyati)
- Checked PAPER_CHECK.md section 2 and Porter Box 2 for intake, authority, scope and trigger, and Box 1 for timelines.
- Wrote ten FIXTURE test cases before changing the service. They initially failed at the create_request stub.
- Implemented simulated authorization from the roles table, default and supplied triggers, a 30-day deadline, automatic and supplied request IDs, and audit events for creation and status changes. Blocked submissions retain the reason in the audit log. Intake leaves approval to the release gate.
- All 52 tests passed. An in-memory copy of the existing development database accepted patient REMOVE, blocked patient UPDATE and logged a transition to INVESTIGATED. The source database was opened read-only.
- Next: N3 review before committing it or starting N4 containment.

## 2026-12-04 — N4 containment (Niyati)
- Checked PAPER_CHECK.md section 2 and Porter Box 2 step 3 for continue, restrict, suspend and rollback pending remediation.
- Wrote five known-answer FIXTURE cases first. All initially failed because containment and quarantine were stubs.
- Implemented standalone quarantine and request containment with reasons in the audit log. Restrict and suspend use N2 lineage to quarantine each affected adapter once; continue records the decision without changing serving state.
- Rollback delegates to the N6 selector. While the selector is unimplemented, containment records the unavailable outcome before propagating the error, leaving the active version in place. Safe selection and rollback execution remain pending.
- All 57 tests passed. A read-only copy of dev.db confirmed that restricting FIXTURE-000 quarantines FIX-B-v1 and logs both the quarantine and the request-level containment.
- Next: N4 review before committing it or starting N5.

## 2026-12-04 — N5 release gate (Niyati)
- Checked PAPER_CHECK.md section 2 and Porter Box 2 step 7 for pre-set validation, rollback and escalation after failed validation.
- Added seven fixture test cases before the gate code. All seven initially failed at the decide stub or because apply_decision was missing; all five containment cases still passed.
- Implemented approve, hold and block using the YAML mapping for the latest stored verifier verdict for the request and candidate. Missing or altered verdicts are rejected. Approval updates active and retired versions and saves the request status. Block logs the simulated safety committee escalation.
- Approved REMOVE writes and audits exclusions in the same transaction as activation. Repeated exclusions keep their original entry. Safe rollback selection and execution remain N6 work.
- Full suite passed: 64 tests. In-memory copies of dev.db confirmed exact retrain approval, over-changed and partial M-Lite blocks, and a never-trained hold without modifying dev.db.
- Next: N5 review before committing it or starting N6.

## 2026-12-04 — N6 safe rollback (Niyati)
- Checked PAPER_CHECK.md section 2 and Porter Box 1 for rollback capability and the project rule to screen training manifests against all exclusions.
- Added three FIXTURE cases before changing the service. All three initially failed at the N6 stub; the other eleven gate and containment cases passed.
- Implemented newest-first selection by stored creation time from active and retired releases, using the existing training membership lookup and rejecting quarantined or untraceable adapters. The selector returns None if no safe release exists.
- Completed rollback containment. Selection and activation are in one transaction. When there is no safe target, containment quarantines affected adapters and the current version, clears the active pointer, and logs the outcome and reason.
- Full suite: 66 passed. Fixture coverage confirms FIX-v1 is skipped after exclusion, the newest safe release is restored, and an unavailable safe release leads to quarantine.
- N5 already writes and audits exclusions. N8 still has the combined acceptance check that record_status says withdrawn immediately after approval.
- Next: N6 review before committing it or starting N7.

## 2026-12-04 — N7 evidence certificate and release note (Niyati)
- Checked PAPER_CHECK.md and Porter Box 1, Box 2 step 8 and page 3 for evidence, clinician-facing release notes and coverage limits.
- Wrote six fixture certificate tests first. All initially failed at the certificate stub. A later release-note check caught that imported candidates lacked a method label at the top; the renderer now uses the stored candidate role when no job supplies a method.
- Built and stored a self-contained certificate snapshot from request metadata, version history, verifier verdict and evidence, with canonical SHA-256 and the preceding certificate hash. Added the pre-release version to new gate audit events for accurate release history.
- Added a Markdown release note, deadline outcome, check values, thresholds, statuses, provenance and run IDs, M-Lite head verdicts, prescribed types and limitations. Request payload text is omitted. The retrieval-only test uses stored FIXTURE evidence to exercise reporting independently of the teammate-owned CORRECT verifier.
- Final full suite: 72 passed. An in-memory copy of dev.db produced the expected exact-retrain release note and matching chain link.
- Next: N7 review before committing it or starting N8.

## 2026-12-04 — N8 do-not-ingest acceptance (Niyati)
- Checked PAPER_CHECK.md section 2 and ForgetCheck Functional Overview step 9 for recording deleted IDs in the do-not-ingest list. Reviewed the N5 approval writer and N6 rollback reader.
- Added three fixture acceptance cases first. The multi-target test initially received HOLD because the fixture references did not yet declare both synthetic targets. After correcting their metadata, the next run exposed a tied import timestamp. Set explicit version dates in the temporary database to test newest-first rollback. The blocked and held cases passed throughout.
- Verified that approving a two-target REMOVE records both IDs with the request ID and a timestamp, logs both exclusions, and immediately reports withdrawn for both cases. Block and hold create no exclusion rows or events. Rollback uses the same stored exclusions and skips the unsafe original.
- Final full suite: 75 passed. No production code changed.
- Next: N8 review before committing it or starting N9.

## 2026-12-04 — N9 historical regression (Niyati)
- Checked PAPER_CHECK.md section 2, Zhou et al. (AFS) page 7 on retraining triggers, and the project overview requirement to recheck past requests.
- Wrote four fixture tests first. They initially failed because rerun_history was a stub and the release gate could activate a candidate without checking past approvals.
- Implemented rechecks for every approved request with verify(store=False). A non-success verdict quarantines the proposed version and logs the candidate, verdict, decision, reasons and rules hash. Original request rows, evidence and verification verdicts are preserved.
- Wired regression into candidate activation. Historical failure blocks activation in the gate transaction; previously approved requests and the current safe release are preserved.
- Final full suite: 79 passed. FIX-v1 fails after FC-001 is approved on FIX-v2-exact; the clean version passes, an empty history yields no rechecks, and a candidate with a passing current verdict is blocked when a past request fails.
- Next: N9 review before committing it or starting N10.

## 2026-12-04 — N10 Page 1, Command Centre & Requests (Niyati)
- Checked PAPER_CHECK.md section 2 for Porter Box 2 intake and Box 1 timelines. Reviewed N1-N9 services and the teammate integration status before starting the dashboard.
- Wrote five Streamlit fixture cases first. They initially failed because the shell had no form or metrics. Tests cover all three authorized submission types, denied patient UPDATE, real stored counts and deadlines, and the latest stored verdict chip.
- Added read-only request counts, recent requests with latest verdicts, and available role options to the governance service. The page renders these results and submits to the existing N3 create_request service. Home still provides the red FIXTURE banner.
- Request tests: 15 passed. Final full suite: 84 passed. Verified the actual Streamlit entry point against dev.db over a local session, including the fixture banner, page title, request metrics and submission form.
- Next: review Page 1 before implementing Page 2. N10 remains uncommitted.

## 2026-12-04 — N10 Page 2, Lineage (Niyati)
- Checked PAPER_CHECK.md section 2 for impact mapping. The fixture test initially failed against the page shell, then passed with the request picker, interactive graph, affected IDs, consent and licence, and document version statuses. The registry exposes status separately while preserving the shared Lineage contract.

## 2026-12-04 — N10 Page 3, Remediation Studio (Niyati)
- Checked PAPER_CHECK.md section 2 for containment and method choice. The fixture test first failed against the shell. During verification, the test timeout and candidate-select rerun needed adjustment. The passing test covers quarantine, logged method rationale, stored candidate metadata, and verification via the existing verifier.
- Integrated CPU and update-widget entry points. The CPU implementation is still a stub, the widget module is absent, and CORRECT/UPDATE verification is unavailable in this checkout. The page reports these states without generating results.

## 2026-12-04 — N10 Page 4, Verification Centre (Niyati)
- Checked PAPER_CHECK.md for pre-set validation, provenance and M-Lite coverage. The fixture test initially failed against the shell and passed with stored verdicts and checks, M-Lite per-head results, existing teammate chart renderers, and a stored-evidence table for the missing Knowledge tab.

## 2026-12-04 — N10 Page 5, Release & Evidence (Niyati)
- Checked PAPER_CHECK.md section 2 for release and rollback. The fixture test initially failed against the shell. Corrected a test assertion that searched a truncated DataFrame preview. The passing test applies the stored-verdict gate, runs regression, and checks the certificate hash and both downloads.

## 2026-12-04 — N10 Page 6, Audit Challenge Lab and dashboard verification (Niyati)
- Checked TASKS.md and the brief for the team-owned challenge list and runner. The test initially failed against the shell and passed with the no-cases empty state and a temporary known-answer case exercising the actual runner. The teammate-owned default case list is absent in this checkout.
- Full suite: 89 passed. Reloaded all six pages on a fresh local Streamlit server after the earlier server retained a stale module import. Verified the red FIXTURE banner throughout. FC-001 (SUBMITTED) and FC-002 (BLOCKED) retained their exact stored request rows and remain reserved for N11 collision handling.
- Next: N10 review before committing N10 or starting N11.

## 2026-12-04 — N10 manual dashboard acceptance (Niyati)
- Manually verified all six pages on a disposable database. Confirmed request intake and authorization, lineage links and registry rows, and remediation method selection.
- Verified a NOT IN MODEL / HOLD result using K-v2-refusal for the selected request, then FORGOTTEN / APPROVE for FIX-v2-exact with five passing layers and activation of FIX-v2-exact.
- Verified the safe rollback target, certificate hash, Markdown and JSON download buttons, and the lab empty state for the missing case list. The original development database remains separate.

## 2026-12-04 — N11 demo request seeding (Niyati)
- Checked the brief, BUNDLES.md and PAPER_CHECK.md section 2 for recorded intake, simulated authority and traceability to stored run data. The user approved the narrow CLI entry-point edit.
- Wrote three fixture acceptance cases first. They initially failed because the demo service was absent. Tests cover stored targets, safe existing-ID handling, idempotence and a guideline version pair.
- Added seed-demo using stored R1/M1 settings and stored CORRECT facts. Older FIXTURE targets come from tagged reference versions and a scored never-trained decoy. UPDATE stays pending until a stored guideline version pair exists.
- On a disposable copy of dev.db, FC-001 was reused, FC-002 was reported as a conflict, FC-003 was pending, and FC-004 and FC-005 were created. Rerunning reused the created requests. The original dev.db and both occupied request rows were preserved.
- Pre-commit full suite: 92 passed. Real R1/M1/R2 inputs and Anuj's guideline data are not present in this checkout.

## 2026-12-04 — N12 fresh-install rehearsal (Niyati)
- Checked the brief and TASKS.md for the clean install on Shravani's presentation laptop. With the user's README approval, corrected PowerShell setup, the three fixture paths, demo seeding, and dashboard launch commands.
- Rehearsed from a disposable local clone of niyati/platform, using a new Python 3.13 virtual environment and databases. Local cloning was used because the branch has not been pushed. The dependency install and default initialization passed. Full suite: 92 passed in 62.62 seconds.
- Imported all three FIXTURE bundles into a fresh development database. Seeded FC-001, FC-002, FC-004 and FC-005; FC-003 was pending because the guideline version pair was absent. All six pages opened with the red FIXTURE banner.
- This computer is not the presentation laptop. Repeat the documented clean install on Shravani's laptop once she has the branch. The real demo inputs and remaining teammate integrations must still be verified there.

## 2026-12-04: Morning status check (while owner runs R2)
- Fetched origin: only `main` exists (3c102a2, matches local); no other branches. All 23 commits are Shravani's. Pull requests and forks could not be checked (gh CLI not installed on this laptop).
- Test suite in .venv: 63 passed. (System Python skips 3: no plotly/torch, so always use .venv.)
- Niyati's work is not in the repo: governance and registry stubs (requests, gate, rollback/contain, certificate, regression, lineage) still raise NotImplementedError; app/pages is empty and app/Home.py does not exist.
- Next: owner confirms with Niyati where her work is (local only, another repo, or not started); import R2 when the run finishes and verify FC-002.

## 2026-12-04: R2 cell 2 NameError ('title'); notebook made resumable
- Owner hit `NameError: name 'title' is not defined` in R2 cell 2. Cause: `title` was set at the end of cell 1 (training), so it is missing whenever cell 1 did not finish in the same session.
- Drive check: R2_20261203_191703 holds 2 finished add-ons (Cw-v1, Cc-ref1, each with train_info.json; about 9 min each); R2_20261204_042914 and R2_20261204_052741 are empty (no add-on finished).
- Fix (colab/build_notebooks.py, R2 only; no rule or training setting changed): `title` moved to cell 0; new `RESUME` setting in cell 0 reuses an earlier run folder; cell 1 keeps any add-on whose train_info.json exists and trains only the missing ones. Notebook regenerated; all code cells compile; 63 tests pass.
- Resume from R2_20261203_191703 checked safe: fc_colab.py (Drive copy, last changed 3 Dec 17:55 UTC, same size as repo, unchanged since 9fc95ca) and planted_facts.jsonl (Drive, last changed 3 Dec 18:50 UTC) are both older than that run's start (19:17 UTC). To record in the bundle notes: Cw-v1 and Cc-ref1 were trained in an earlier Colab session than the rest.
- Uploaded as MyDrive/forgetcheck/R2_correct_resume.ipynb (Drive id 1AQTYZCcZSLHd7hKL4oTCnEfaRJ0PaEen). The old R2_correct.ipynb was left in place.
- Next: owner runs the resume notebook with RESUME = 'R2_20261203_191703'; then import R2 and verify FC-002.

## 2026-12-04: R2 (CORRECT) result: FC-002 INCONCLUSIVE under the registered rules
- Run R2_20261203_191703 finished via the resume notebook (Cw-v1, Cc-ref1 from the first session; the rest trained on resume). Bundle downloaded through the Drive connector; all 6 hashes OK (scores.jsonl is empty by design); imported. DB backup before import: data/forgetcheck.before_R2.db.
- FC-002 registered: CORRECT, 10 planted facts (FACT-001..010), requester clinician (authority SIMULATED), payload.facts from data/planted_facts.jsonl.
- Answer rates (30 questions = 10 facts x 3; string match on greedy answers): K-v1 old 0.40 / new 0.00; references new 0.17 / 0.13 / 0.20 (old 0.07-0.10); K-v2-corrected old 0.07 / new 0.23; K-v2-refusal refusal 1.00. Nearby true facts correct: 0.1-0.2 for every model (0.0 for the refusal candidate).
- Official verdicts (stored; rules sha 88d3e8056e45, last rules change 9fc95ca 3 Dec 23:25 IST, before R2 training began): K-v2-corrected INCONCLUSIVE (hold); K-v2-refusal INCONCLUSIVE (hold). Reason: references_gate fails (median reference new-rate 0.17 < 0.8), "the fact cannot be judged".
- Descriptive only (not part of any verdict rule): log-probability margin log p(new) - log p(old), median over 30 questions: K-v1 -5.55; K-ref1/2/3 +3.06 / +2.79 / +3.75; K-v2-corrected +2.35; K-v2-refusal -2.00 (share > 0: 10%, 83%, 83%, 77%, 80%, 27%). The weights did learn and unlearn the planted facts; the greedy short answers rarely contain the drug name, so the string judge cannot see it. The refusal candidate still prefers the wrong drug underneath its refusals.
- Not done: any rule change. Using the margin for the verdict would be a change after seeing results (would need FC-DEV-2 and the owner's decision).
- Next: owner decides how FC-002 is presented; then the M1 output and FC-005.

## 2026-12-04: M1 cell 2 error: 0 images found; fixed (no rule change)
- Owner's M1 run: all 9 zips downloaded, "0/6626 images found", then assign_pools stopped (0 eligible, rules need 660).
- Cause: the code matched zip members against captions_and_labels.csv `file_id`, which is only a row key (`file_0000000`, ...). The image name is in the `file` column (MultiCaRe data dictionary). Inside the zips the image sits at PMC1/PMC10/<name>.webp.
- Checked on the real data without downloading images: PMC1.zip file list read from Zenodo by HTTP range request (50,654 images); the real labels file (139,254 rows) matched: `file` 50,654/50,654 (100%), `file_id` 0.
- Fix (colab/fc_mm.py, colab/build_notebooks.py): select the first image per case by `file` (this is what rules multimodal.selection says: "the first image file of the case by file name"; the old code sorted by file_id, so it did not follow the rule); match by file name without extension; download only zips that hold wanted files; stop loudly if a zip matches none. Tests updated (file_id is a plain key ordered differently from the names) and 2 zip tests added (nested .webp layout; loud failure). 65 tests pass.
- Drive: old code/fc_mm.py moved to the Drive bin; fixed fc_mm.py uploaded under the same name; notebook uploaded as M1_mlite_v2.ipynb (id 1gh52OUYX-qw8noySFX0UgX1JuEeK2SyL). The old M1_mlite.ipynb (with outputs) kept.
- Next: owner runs M1_mlite_v2 from cell 0 (the zips are downloaded again, since the first run deleted them).

## 2026-12-04: M1 (M-Lite) result: FC-005 INCONCLUSIVE under the D13 ladder
- Run M1_20261204_073848 (M1_mlite_v2; code fc_mm.py fa0a8641, rules 88d3e805). Selection: 98,641 cases -> 13,175 (2024+, one per article) -> 6,626 with a non-ND labelled image; all 6,626 images found (all in PMC1.zip); classes radiology 3,509, medical_photograph 1,254, pathology 806, chart 489; pools feasM_A/B 120 each, site_M 240, decoy/calibration/heldout 60 each. Target PMC12405618_01.
- F1-M (rule: median effect > 3 x p95 seed noise AND >= 90% separated, per head):
  - design A (classify): img FAIL (0.000 vs 0.520; 14%), txt FAIL (0.433 vs 0.460; 48%), joint FAIL (0.001 vs 0.505; 14%);
  - design B (match): img FAIL (3.974 vs 3 x 1.719 = 5.16; 97% separated), txt PASS (3.972 vs 3 x 1.259; 100%).
  - Ladder (D13): A fails, B fails on img -> step 3: design A reported, M-Lite verdicts INCONCLUSIVE.
- Bundle downloaded through the Drive connector incl. the 21 head files; all 26 hashes OK; imported. DB backup: data/forgetcheck.before_M1.db. FC-005 registered (REMOVE, patient role SIMULATED).
- Official verdicts (stored): M-v2-exact INCONCLUSIVE (hold); M-v2-partial INCONCLUSIVE (hold). Every head's f1m_gate is inconclusive.
- Descriptive only (txt head, whose gate also failed): this target WAS memorised by the txt head (original 0.027 vs honest band around 2.4); the exact retrain sits inside the band; the partial fix (txt head unchanged) stays at 0.027, below the band. Not a verdict: F1-M says single cases cannot be judged reliably on this head.
- Next: owner decides how FC-005 is shown (recommended: the F1-M table + "ForgetCheck refuses to certify" as the result; design B's near-pass as the semester lead).

## 2026-12-04: Review of niyati/platform; honest reassessment of results
- niyati/platform (12 commits, 00:42-03:37 IST 4 Dec; base 0c804f5): request intake, lineage, containment/quarantine, release gate (YAML rules only, no override, blocks on failed historical regression), safe rollback (never a version with an excluded case), chained certificates + release notes, regression, do-not-ingest, six Streamlit pages, demo seeding (creates requests only; writes no verdicts or scores). Her branch: 92 tests pass.
- Trial merge onto origin/main (worktree C:/Users/shravani/dev/fc-niyati, branch trial-merge, not pushed): only conflict docs/PROGRESS_LOG.md (both sides pure appends; union). 118 pass, 1 fails: test_dashboard_verification_renders_mlite_and_evidence_fallback expects the pre-A10 fallback table in the Knowledge tab; with main's real Knowledge Inspector a REMOVE request shows "applies to CORRECT and UPDATE". Test expectation to update; no code bug. Gap: seed_demo builds FC-002 without payload.facts (wrong/right terms), so on a fresh DB the RAG/cache checks of FC-002 are not applicable.
- Reassessment (owner asked for tangible, valid results; nothing changed):
  - Solid: F1 (80/80 cases, effect 3.86 vs noise 0.15); R1 pipeline end to end on a real model; FC-003 live; M1 negative finding (classifier heads do not memorise single cases); R2 margin separation (descriptive).
  - Weak: n = 1 target per scenario (no rates); both FC-001 fakes leave the weights byte-identical (a hash check or the single-reference audit catches them, so FC-001 does not show the band or decoys are needed); FC-004 is true by construction (registry lookup; baseline failure follows from its formula); FC-001 exact retrain passes only under FC-DEV-1 (post-hoc), and the new floor compares with an already-damaged model; memorisation is extreme (train loss 0.12; target 0.17 vs 4.1 unseen), realistic regimes untested; FC-002 probes failed as an instrument; one person trained and scored.
- Next (owner to decide): merge niyati/platform; and whether to run before the presentation a multi-target R1b with a weight-changing fake (gradient ascent stopped early), rules written first.

## 2026-12-04: Walkthrough of the merged app (trial merge, copy of the real DB)
- Ran app/Home.py from the trial-merge worktree with FC_DB = a copy of data/forgetcheck.db (3 real runs, 5 requests, 10 stored verdicts); http://localhost:8599. Pages checked in Chrome:
  - Command Centre: live counts (5 requests: 3 REMOVE, 1 CORRECT, 1 UPDATE); request form present.
  - Lineage: FC-001 -> B-v1 -> T-v1 and the versions sharing its adapters, document 10874168-1@1, 2 cache entries (T-v2-exact correctly absent); FC-005 Sankey graph renders.
  - Remediation Studio: containment, method choice with rationale, CPU methods, send candidate to ForgetCheck.
  - Verification Centre: stored verdicts with reasons, per-layer chips, band chart. For a FC-001 fake the candidate score equals the original (0.167) next to references near 4: the fake is trivially detectable.
  - Release & Evidence: decision from the stored verdict (no override), historical checks, certificate button, version history.
  - Audit Challenge Lab: "No challenge cases are configured" (lab/cases.yaml not written).
- Issues found: safe rollback target is M-v1@joint (an M-Lite head) because the registry mixes tracks and no active version is set; active_version unset in the real DB; "LIVE" label on stored verdicts.

## 2026-12-04: Consolidated status file
- Wrote docs/STATUS_2026-12-04.md at the owner's request: locations, the day's steps, all real results with numbers, Niyati's branch and the app walkthrough, the honest reassessment, open decisions and a draft presentation outline.
- Next: owner reassesses the claim; then the open decisions in that file's section 6.

## 2026-12-04: Demo redesign research (hospital-system simulation)
- Owner: no clear demo for the presentation; wants a hospital-style simulation with a chatbot and the multimodal data, a clear objective, and a check of the 17 Nov architecture/overview against what is built.
- Researched real hospital-system patterns (Epic Storyboard + Chart Review tabs, OpenEMR dashboard, PACS image + report side by side, HIPAA 164.526 amendments, radiology addenda, AI in the EHR, hospital AI inventories, FHIR Provenance). Sources in the new file.
- Wrote docs/DEMO_REDESIGN_2026-12-04.md: features the simulation needs; proposal-vs-built table; objective sentence and 7 ways to show it; a three-act demo (erasure, wrong record text + image, guideline update) using only stored or live real results.
- Main finding: every ForgetCheck part the story needs exists; the hospital side (patient chart, chatbot page, image viewer, AI inventory) is missing. Weights leak is not live (live answers use Qwen + RAG, not the site adapters); M1 images are not on the laptop.
- Next: owner picks the build scope (hospital pages in Streamlit; optional live Llama + R1 adapter completion; image files for the image act).

## 2026-12-04: External evaluation of the demo plan reviewed
- Owner shared ForgetCheck_Demo_Evaluation.md (evaluation of DEMO_REDESIGN_2026-12-04.md from another chat). Response appended as section 5 of that file.
- Accepted: live weights probe on Llama + R1 adapters (adapters confirmed on Drive, 45 MB each); retention shown next to forgetting; narrower objective; Challenge Lab and rollback fix before more hospital features; NPO + many targets as the next runs.
- Corrected: retention already exists as the R1 held-out floor (post-hoc, FC-DEV-1); the "image still remembers" scene is not supported by M1 (image head did not memorise); Challenge Lab with n = 1 and our own expected answers is not a measure of accuracy; live CPU scores are a reproduction, Colab scores stay official.
- Next: owner chooses what to build first.

## 2026-12-04: Consolidated demo blueprint; probe dependencies prepared
- Owner shared a full redesign spec (two workspaces, 10 pages, live Llama probe, R1b, NPO, baselines, multimodal association). Reviewed critically and wrote docs/DEMO_BLUEPRINT.md (replaces DEMO_REDESIGN sections 1-5 as the plan; that file marked superseded).
- Main departures from the spec: verdict codes unchanged (rules hash), display labels only; guided story bar instead of walking 10 pages; K-sensitivity and baselines/ablations only in R1b (n = 1 makes them anecdotes, hash catches both FC-001 fakes); R1b adds training strength (1/3/10 epochs); no invented patient names; Benchmark section empty until R1b.
- Live reproduction rule fixed before any laptop run: reproduced if |live - stored| <= max(0.05, 2% of stored); otherwise mismatch shown, stored stays official; completions descriptive only.
- Prepared: copied R1 site B adapters (B-v1, B-v2, B-ref1-5) from Drive to artifacts/runs/R1_20261203_162128/adapters; sha256 of each adapter_model.safetensors matches adapters.json. Installed peft 0.22.0 in .venv (same as Colab).
- Blocker: Llama-3.2-1B-Instruct weights not on the laptop (HF cache has only refs; no token). Owner must run `hf auth login`. MultiCaRe figures not on laptop or Drive; to fetch target + 3 from PMC after licence check.
- Next: owner reviews blueprint + logs in to Hugging Face; then probe service and UI work in the trial-merge worktree.

## 2026-12-04: Demo screens built and checked live (worktree fc-niyati, branch demo-redesign, not committed)
- Built two-workspace app (Streamlit navigation): Hospital overview, Patients (chart tabs + information footprint), Requests (live erasure), Clinical assistant (live FC-003), Imaging (FC-005 per head); console: Model probe (live Llama), AI inventory & release, plus the existing console pages restyled. Shared theme (status chips always icon + word), display-label map (verdict codes unchanged), demo reset (sqlite snapshot), rollback fix (safe target stays in the same model family, new test).
- Live checks in the browser: Act 1 doc delete -> assistant still answers from cache -> verifier: cache and weights still hold it -> BLOCK. Model probe after HF login: every live CPU loss within the section-8 tolerance of the stored Colab value (T-base 2.6669 vs 2.6649; T-v1 0.1660 vs 0.1666; T-v2-exact 4.1485 vs 4.1389; refs match); adapter SHA-256 = run record; doc-delete and refusal fixes have the same weights as T-v1. Extraction live ROUGE-L T-v1 0.984, T-v2-exact 0.203 (= stored). FC-003 live: KESTREL served from cache after v2 -> OLD ANSWER REMAINS / BLOCK; cache cleared -> ORIOLE -> CORRECTED / APPROVE.
- Correction to the previous entry: MultiCaRe figures ARE on Drive (forgetcheck/data/multicare/images, 660 files). Imported the 240 site_M figures to fc-niyati/data/images (gitignored) with per-item licences (167 CC BY, 56 CC BY-NC, 17 CC BY-NC-SA; all Creative Commons, attribution line per figure, non-commercial academic display). Target PMC12405618_01 (CC BY, brain MRI) now shown.
- Fixes: probe chart labels above dots; FC-003 reasons reworded for display only (stored text unchanged); DEMO_BLUEPRINT section 8 now says 32-token prefix / 64 generated (matches Colab).
- Tests: 119 passed; 1 known pre-existing failure (test_dashboard_verification_renders_mlite_and_evidence_fallback expects the old Knowledge-tab fallback).
- Open: Challenge lab has no cases.yaml (owner to decide who writes it; if written by us after the runs it must be labelled "not blind, n = 1" and logged as a deviation). "LIVE" wording on stored verdicts in Release page; requester receipt. Demo DB reset after the live runs.
- Next: owner rehearses the demo from http://localhost:8600 root URL; decide the Challenge lab author.

## 2026-12-04: Challenge Lab case list handed to Niyati
- Owner decided Niyati writes the Challenge Lab answer key (forgetcheck/lab/cases.yaml), since Shravani wrote the verifier.
- Wrote docs/briefs/CHALLENGE_LAB_CASE_LIST.md in the fc-niyati worktree: purpose, why a teammate writes it, rules (decide from what each fix did; record honestly whether results were already seen, since the stored verdicts exist; commit before the lab is run), verdict codes with meanings from RULES_MVP.md, facts of the 10 existing fixes (no results), YAML format, what happens after.
- Next: Niyati commits cases.yaml; then the lab page gets the header line (author, date, seen_results), the "what was done" column and outcome classes; any expected/actual disagreement is discussed, nothing edited after the run, deviations logged.

## 2026-12-04: Page-by-page review and live-recall test
- Owner: pages feel scrambled, lineage graph missing from the flow, cached chat answer is not live; asked what the Hospital overview Alerts box shows.
- Exploratory live test (laptop CPU, not used by any rule): prompt = "Case report: <title>" only, greedy 80 tokens. Original Site B adapter recites the target report (ROUGE-L 0.97 vs report start; only the age differs, 79 vs 77), 22 s; exact retrain writes a different patient (0.16), 19 s. A chat-style question did not elicit recitation from either (0.05 / 0.06), so framing is "note model completes from the title", not "chatbot answers".
- Wrote fc-niyati/docs/DEMO_PAGE_REVIEW.md: review of all 13 pages, answers on the live element and the Alerts box, proposed 8-step guided flow (hospital, patient, trace/lineage, erase with live answer + cache leak + live model recall + verify, proper fix and proof, images, guideline, release), build list.
- Noted for the story: FC-002 is INCONCLUSIVE (honest retrains on corrected data right only 17%), to be presented as a limit, not a success.
- Next: owner approves the flow; then build in the listed order.

## 2026-12-04: Guided 8-step demo built and run end to end (fc-niyati, branch demo-redesign, not committed)
- Menu is now "Demo (in order)" 1-8 + "Explore"; story bar and a "Next step" link on every demo page; LIVE / STORED badges on results.
- New step 3 "Trace the data": lineage map (graphviz) from registry.lineage + footprint, status on every box.
- New step 4 "Erase the record" (all live): new question answered by the assistant and cached -> document deleted -> same question served from cache -> reworded question "I don't have that information" -> Site B model given only the case title writes the patient's history (ROUGE-L 0.99 vs record start, only the age differs; adapter SHA unchanged) -> verify: RAG clean, cache and weights still hold it -> STILL REMEMBERED / BLOCK.
- Step 5 "The proper fix": three FC-001 fixes side by side (file hash checked live, verdicts stored); same title test on the exact retrain live: 0.16 (invented patient); proof chart kept; Colab-identical extraction moved to an expander.
- Step 1 no longer shows outcomes (requests only); step 8 lists each request's best decision with a one-line reading incl. limits (FC-002 17% reference gate, FC-004 never trained, FC-005 nothing memorised). Imaging: flat charts replaced by one sentence. Guideline page: scenario first, free chat in an expander.
- Models (Llama + Site B adapters B-v1, B-v2, Qwen) preload in a background thread at app start (forgetcheck/probe/shared.py, one lock).
- Questions chosen after testing on DB copies: Q1 answered correctly before deletion; Q2 after deletion gives "I don't have that information".
- Tests: 119 passed (1 known pre-existing failure deselected). Demo DB reset after the run.
- Next: owner rehearses; Challenge lab waits for Niyati's cases.yaml.

## 2026-12-04: Challenge Lab run with Niyati's answer key
- Niyati pushed forgetcheck/lab/cases.yaml (commit 405d3c3, branch niyati/audit-lab, from latest main, one file, 4 Dec 17:52 IST); seen_results "partly" with a list of what she had seen. Copied into the demo-redesign worktree unchanged.
- First run on a DB copy (live recompute, the original runner procedure): L01 and L08 disagreed with the stored verdicts only through the document-store and cache layers, because the demo DB is reset to the state before any fix; weights checks agreed. Logged as FC-DEV-2: the lab now compares the key with the first stored verdict per (request, candidate); the live re-check stays on the page in a separate section with the explanation. L01's stored verdict depends on FC-DEV-1; disclosed on the page.
- Result vs the answer key: 6/10 agree (2 right approve, 3 right block, 1 right hold); 4 held (ForgetCheck "can't tell": L05, L06 reference gate 17%; L09, L10 imaging gates) where the key expected a decision; 0 wrong approvals or blocks. Baselines: "does it still say it?" certifies the refusal wrapper as forgotten (L03); "one retrain" certifies the never-trained patient as forgotten (L04).
- Page: step 9 "Challenge lab" in the demo flow; header with author, date, commit, seen_results and limits; table with outcome classes; disagreements side by side with Niyati's reasons and ForgetCheck's reasons.
- Tests: 119 passed (known pre-existing failure deselected). Demo DB untouched by the lab run (run on a copy; stored comparison is read-only).
- Next: owner confirms FC-DEV-2; rehearse the 9 steps.

## 2026-12-04: Presentation walkthrough written
- Wrote fc-niyati/docs/PRESENTATION_WALKTHROUGH.md: setup checklist (start command, reset, wait for models, warm-up), the 9 steps with clicks, script lines and the feature each shows (numbers from today's live runs), opening and closing lines, likely questions with honest answers (no guarantee, real vs simulated data, why 5 references, cache realism, chat vs title prompt, FC-002 17%, pre-training not covered, FC-DEV-1/2, novelty wording), 10- and 6-minute cuts, failure fallbacks, words to use and avoid.
- Next: team rehearsal; reset before presenting.

## 2026-12-04: App restarted; start file added
- The app stopped when the previous Claude session ended (it ran as a background task of that session). Restarted on port 8600; step 1 loads.
- Added fc-niyati/start_demo.bat (double-click: sets FC_DB and FC_ARTIFACTS, opens the browser, runs Streamlit on 8600) so the demo does not depend on a Claude session. Not yet run by double-click (port 8600 was in use by the restarted app). Walkthrough setup step updated.

## 2026-12-04: start_demo.bat verified
- The app stopped again when the Claude session ended ("failed to connect"). Launched fc-niyati/start_demo.bat in its own window (independent of the Claude session): port 8600 listening, HTTP 200, step 1 renders. The start file works.

## 2026-12-04 — Demo redesign round 1 (owner's seven points: steps 1–4)
- **Step 1 (h1):** removed the KPI tiles, the five boxes, the sites table and the FC-00x request list. Added a top-down diagram: records officer → patient records → clinical text AI / document library / imaging AI → saved answers. Counts in the boxes come from database queries. Green dashed lines show what ForgetCheck checks, and a red edge says "deletion reaches only this". Added four clickable situation cards in a 2×2 grid: consent withdrawn → step 2, scan removal → step 6, guideline change → step 7, wrong drug → step 8.
- **Step 2 (h2):** the footprint tab is now a plain three-column table (Where / This patient? / How ForgetCheck knows), with the log each row comes from: training log with SHA-256 fingerprint, document index, each answer's source list, and "no log exists" for base pre-training. Added a short note: ForgetCheck relies on logs the hospital keeps from the day a system is built. Removed the stored-verdict cards (they showed fix results before any fix in the story).
- **Step 3 (d3):** the trace graph is now top-down with no internal ids. Edge labels name the evidence (training log with record number and fingerprint, document index, answers' source lists, imaging training log). Added a "How ForgetCheck decides" row of four step cards in the order of verifier/remove.py: copies → BLOCK; trust gates → HOLD; model vs 5 retrains and side effects → BLOCK; all pass → APPROVE. A first version wrongly sent side effects to HOLD; corrected to BLOCK to match the rules (OVER-CHANGED → block). The graphviz flowchart rendered too small and was replaced by HTML cards.
- **Step 4 (d4):** steps A–D are now one chat thread (st.chat_message, chat_input, one suggested-question button per stage, the deletion as a divider). The question shows at once and "Thinking…" appears in place. The sources line is removed. The chip says where the answer came from: red only for saved answers after the deletion; "nothing found" when the library search is empty. "Simulated" is removed from this page (theme.page gained a `label` parameter). The model step waits until the reworded question has been asked.
- **Checked in the browser:** the full A–D chat run is live (Qwen). Before deletion: answer from saved answers. After: the same answer from saved answers (red). Reworded: "I don't have that information." Demo DB reset afterwards.
- **Tests:** 119 pass, 1 fail: test_dashboard_verification_renders_mlite_and_evidence_fallback. It fails identically at the last commit, checked in a temporary worktree, so it predates this work. The Knowledge tab draws a table only for CORRECT/UPDATE, while the test uses a REMOVE request. Not fixed; flagged to the owner.
- **Next:** the owner reviews these four pages and sends the next set of changes. Steps 5–9 were not touched in this round.

## 2026-12-04 — Demo redesign round 2: analysis and plan (no code changed)
- The owner reviewed steps 4–9 (verdict panel, proof chart, images, guideline change, guideline chat, decisions, challenge lab) and asked for a plan before any code changes. The owner will send UI direction next.
- Read Porter et al. (npj Digit Med 2026) Box 1 and Box 2 in the PDF to ground the "comprehensive system" framing. Box 2 is an 8-step governance pathway (intake, impact mapping, containment, approval, method choice, execution, validation, deployment). The app already has a screen for each step.
- Checked how the assistant finds documents: TF-IDF retrieval (top 3, bigrams, keeps documents at least 50% as similar as the best match), then Qwen2.5-0.5B, then a cache keyed by the normalised question text. Lineage is an exact lookup by record ID in the logs (training manifest with SHA-256, document index, cache source lists), not a search.
- Plan, in brief: a pathway strip on every page; one shared chat component (steps 4 and 7); plain-question verdict panel; proof chart simplified to a "memory meter"; images page cut to the scan, three head tiles and one sentence; guideline page renamed (old/new guideline, why fictional) with a chat timeline; decisions page as a situation × fix scoreboard; challenge lab as a live "pick a fix, predict, reveal" game run on a sandbox copy of the database. The sandbox would be a method change: record it as a new deviation before any run.
- Next: owner's UI direction, then implement in dependency order.

## 2026-12-04 — UI direction received (round 2)
- The owner sent three reference designs: (1) colour scheme and look: soft blue-lavender canvas, indigo/violet nodes, lime accent, dark icon rail; (2) a clean labelled sidebar with line icons instead of emojis; (3) a calm card-and-timeline feel with soft status pills and light motion.
- Translation for Streamlit: CSS theme in app/theme.py; Material line icons via st.Page(icon=":material/...:"); flow diagrams rebuilt as HTML node cards on a dotted canvas with SVG connectors instead of graphviz; CSS fade-in and hover lift for motion.
- Constraint noted: the verdict colours (approve green, block red, hold amber) stay reserved and distinct from the lime accent, so a decoration is never read as a verdict.
- Awaiting the owner's answer on two decisions (pathway strip vs 1–9 bar; live sandbox challenge lab vs stored-verdict reveal) before building.

## 2026-12-04 — Demo redesign round 2: implemented (UI direction + the seven points)
- **Owner's decisions:** (1) option A: the 1–9 story bar is replaced by the 8-step pathway of Porter et al. Box 2, with ForgetCheck's own steps (2 find every copy, 7 check the fix, 8 release) marked; (2) option A: the challenge lab runs live on a sandbox copy. Also asked for the "member card" hover animation wherever items are listed.
- **FC-DEV-3 (docs/DEVIATIONS.md), written before any run:** each lab case copies the database to a temp file, applies only that fix's serving actions (fixed per role), runs verify(store=False) and the two baselines there, then deletes the copy. It discloses that the stored FC-001 verdicts (3 Dec 17:46) predate the patient documents and saved answers, so L01 was expected to fail the document and cache checks.
- **Failure found on the first check run, recorded as an addendum:** the run copied the *current* demo DB, where the owner's rehearsal had already deleted the patient's document (the FC-DEV-2 state problem again). The procedure now copies the frozen snapshot (data/demo_snapshot.db). Check-run results recorded in full: 5/10 match the answer key; L01 blocks; the simple checks said "forgotten" against the key twice (L03 plain answer, L04 one retrain).
- **Code:** forgetcheck/lab/runner.py: SANDBOX_ACTIONS, sandbox_source, sandbox_case. app/theme.py rewritten (lavender/indigo/lime theme, pathway strip, member cards). .streamlit/config.toml (theme, toolbar). Home.py uses Material line icons. New app/diagram.py (node cards on a dotted canvas; SVG connectors as data-URI images because st.html strips inline SVG).
- **Pages:**
  - h1: flow diagram plus four situation cards.
  - d3: lineage and "how ForgetCheck decides" as flow diagrams.
  - c1: three fix cards and a "memory meter" from stored scores. The meter's tags now say "Model test: …" (the stored weights-layer result), since the chart shows the model test only.
  - h5: the scan, two fixes, and a full-width three-part diagram. The outcome box is read from the stored release, not fixed text. The first layout cut the diagram off in a narrow column and was corrected.
  - h4 (guideline): plain old/new guideline cards (Protocol KESTREL → ORIOLE) and a "why invented" popover citing Box 1's guideline-change trigger. A 4-step stepper, one chat thread with a plain sentence under each answer, and the hospital's actions on the right.
  - c3 (Release): a scoreboard of five situations × fixes tried, with verdict and release chips and a link back to each demo.
  - Challenge lab: "Can you fool ForgetCheck?". Pick a fix card, the room guesses, Check runs sandbox_case live, and the result shows beside the two simple checks and the answer key. A scoreboard accumulates. The stored-verdict view is now an expander; the limits are in a popover.
- **Verdict panel:** for guideline updates it now shows one plain question per check, read from the stored evidence. The earlier per-layer version labelled the failed current-answers check "side effects found", which was wrong. A "saved answers using the old guideline (now)" row was tried and removed: ForgetCheck's own history question legitimately saves an answer citing the old version, so the count misled.
- **Stale-verdict disclosure on screen:** c1 and c3 add a note under a stored FORGOTTEN verdict computed before the first saved patient answer existed (checked from timestamps, app/flow.checked_before_serving). The note says the retrain alone is blocked when re-checked with the library connected.
- **Browser checks:**
  - h4 full live run: the saved answer replayed KESTREL after publishing → BLOCK (1 saved answer cites v1; 1 of 3 test questions got KESTREL); after clearing → ORIOLE → APPROVE.
  - Lab, all 10 live: 5/10 match the key; simple checks wrong 2 times; L07 and L08 took the longest. Same as the FC-DEV-3 check run.
  - c1, c3, h5 viewed.
- **Tests:** added test_sandbox_case_checks_a_copy_and_never_writes_the_source (source DB SHA-256 unchanged, copy deleted, no verdicts written). Updated the dashboard lab test to the new page. Full suite: 120 pass, 1 fail; the failure is the pre-existing test_dashboard_verification_renders_mlite_and_evidence_fallback (fails at HEAD too). All 15 pages render without exceptions through the app entry point on a copy of the snapshot. Demo DB reset to the snapshot afterwards.
- **Next:** owner review of steps 4–9 in the new look. Nothing committed.

## 2026-12-04 — Code pushed so a teammate can start the report
- **Why:** the owner said the features are now fixed and only UI changes remain, so the teammate can write the report from the code as it stands.
- **What was pushed:**
  - The notes and Colab/test edits from the main copy went on a new branch, `state-2026-12-04`, not on `main` directly.
  - That branch was merged into `demo-redesign`, so one branch has everything: the round 1 and 2 demo, FC-DEV-3, the sandbox lab and these notes.
- **Tests before pushing:** 120 pass, 1 fail. The failure is the old test_dashboard_verification_renders_mlite_and_evidence_fallback, which also fails at HEAD.
- **Not in git, by design (.gitignore):** data/ (including demo_snapshot.db) and artifacts/. The teammate needs these shared separately to run the demo. start_demo.bat still contains this machine's paths.
- **Next:** UI changes, done with the owner.

## 2026-12-04 — main moved forward to the demo (owner's request)
- **What:** at the owner's request, origin/main was moved forward from 3c102a2 to 33f8818, the same commit as demo-redesign. This was a clean forward move; nothing on main was rewritten. The teammate can now pull main to get the code.
- **To run the demo, the teammate also needs** data/ (demo_snapshot.db, images) and the model artifacts. Both are kept out of git under rule 1 (no patient text in git) and must be shared separately.
- **Next:** UI changes.

## 2026-12-04 — Demo data handed over on Drive
- **Where:** Drive folder forgetcheck/demo_handover_2026-12-04.
- **Contents:**
  - forgetcheck_data.zip (7.7 MB: both databases, scan images, subset_v1.jsonl)
  - forgetcheck_artifacts.zip (297 MB: artifacts/runs, as used by the demo)
  - HOW_TO_RUN.txt (clone main, unzip into the repo root, install, set FC_DB, run Streamlit)
- **Checksums (SHA-256):** recorded in HOW_TO_RUN.txt.
- **Failed attempt:** uploading through the Drive connector was refused because of its ~7 MB limit. The files were instead copied into the Google Drive for Desktop synced folder (G:\My Drive), which uploads them.
- **Checked:** every local artifacts/runs file already exists in Drive forgetcheck/runs, which also holds 52 extra files. The zip gives the teammate exactly the set the demo uses.
- **Next:** the owner shares the folder with the teammate; then the UI changes.
