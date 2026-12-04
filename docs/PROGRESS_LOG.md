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
