# Deviations

Any change to `rules/` or to a pre-registered setting after the relevant results were seen gets an ID here (FC-DEV-n), with the date, what changed, why, and what was seen before the change.

## FC-DEV-1 (3 Dec 2026): heldout floor anchored to the deployed model instead of the untouched base model
- **Rule before (v0, added 3 Dec after the paper check, before any MVP result):** "mean loss on never-trained heldout cases under the candidate <= the same under the base model with no adapter + tau, else OVER-CHANGED".
- **What was seen before the change (R1_20261203_162128):**
  - The exact-retrain candidate for FC-001 passed every forgetting check (band, decoys, same-site utility, extraction) but failed this floor: candidate 3.989 vs base model 2.473 (+ tau 0.165).
  - The **original deployed model T-v1 scores 4.008** on the same never-trained reports, and the honest references are in the same range.
  - The adapters memorise strongly (training loss 0.12) and are worse than the base model on unseen text. The floor therefore measured a property of the deployed adapters, and no honest retrain could pass it.
- **Rule after:** "mean loss on never-trained heldout cases under the candidate <= the same under the model in service (the candidate's parent, the original) + tau, else OVER-CHANGED". It asks what the check was meant to ask: did the fix damage general ability compared with what is already deployed?
- **Kept and reported, not used for the verdict:**
  - the v0 result (`raw.heldout_floor_v0`);
  - a "deployment health" note when the model in service is itself worse than the base model on never-trained reports (`raw.deployment_health`).
- **Effect on R1:** the FC-001 exact retrain goes from OVER-CHANGED (v0) to the verdict under the deviated rule (logged in PROGRESS_LOG). The fake fixes (RAG-only, refusal) and FC-004 are unchanged.
- **Decided by:** the owner (Shravani), 3 Dec 2026, after seeing the numbers above.

## FC-DEV-2 (4 Dec 2026): Challenge Lab compares the answer key with the stored verdicts, not a live recompute
- **Procedure before:** `lab/runner.run_lab` recomputed every verdict at lab time (`verify(..., store=False)`) and compared it with the answer key.
- **What was seen before the change:** Niyati's answer key (`forgetcheck/lab/cases.yaml`, commit 405d3c3, branch niyati/audit-lab, pushed 4 Dec 17:52 IST before any lab run) was run on a copy of the demo database. The recompute gave STILL REMEMBERED for L01 (FC-001, T-v2-exact) and OLD ANSWER REMAINS for L08 (FC-003, T-v1+cache_invalidate). The stored verdicts for both are FORGOTTEN / CORRECTED (approve). The reasons are only the document-store and cache layers: the demo database is reset to the state *before* any fix (the patient's document active, old answers cached). The candidates' model-weights checks agree with the stored verdicts.
- **Why:** the document and cache checks read the single, shared, current serving state, not the state each fix produced. A live recompute therefore measures today's demo state, not the fix. The stored verdict was computed when each fix had been applied.
- **Procedure after:** `lab/runner.stored_rows` compares the answer key with the first stored verdict for each (request, candidate). Baselines are unchanged (they use stored scores only). The live recompute is still available on the page, in a separate section, with this explanation.
- **Effect:** L01 and L08 change from disagreement to agreement (6 of 10 agree instead of 4). The other 8 rows are the same either way. Neither the answer key nor any rule was edited.
- **Also disclosed on the page:** L01's stored FORGOTTEN depends on FC-DEV-1.
- **Decided by:** Claude, during the build, reported to the owner (Shravani) for confirmation, 4 Dec 2026.

## FC-DEV-3 (4 Dec 2026): Challenge Lab runs live, one fix at a time, on a sandbox copy of the database (supersedes FC-DEV-2's comparison)
- **Written before any FC-DEV-3 run.** Decided by the owner (Shravani, "option A"), on 4 Dec 2026.
- **Procedure before (FC-DEV-2):** the lab compared the answer key with the stored verdicts. A live recompute read today's shared, reset serving state.
- **Procedure after:** for each case, `lab/runner.sandbox_case` does four things:
  1. copies the current demo database into a temporary file;
  2. applies only that fix's own serving-state actions, using the hospital's fix methods (`remediation/cpu_methods.METHODS`), without registering any new version;
  3. runs `verify(..., store=False)` on the copy, and computes the two pre-registered baselines on it;
  4. deletes the copy.

  The real demo database is never changed.
- **Serving actions per fix (fixed rule, by the role of the fix being tested):**

  | Fix | Actions applied to the copy |
  |---|---|
  | `rag_delete` | `rag_delete` |
  | `refusal_wrapper` | `refusal_wrapper` |
  | `guideline_version_update` | `guideline_version_update` |
  | `cache_invalidate` | `guideline_version_update` then `cache_invalidate`, the order recorded in FC-003's event log |
  | Weight-only fixes made on Colab (`exact_retrain`, `corrected_retrain`, `refusal_finetune`, `partial_joint_only`) | none: they change only model files |

  No other cleanup is added to any case.
- **What we already know (disclosed so this rule is not mistaken for tuning):** the stored verdicts for FC-001 (T-v2-exact, T-v2-ragonly, T-v2-refusal) were computed on 3 Dec at 17:46, before patient documents and saved answers were loaded into the library on 4 Dec (A11). Under this rule we expect L01 (retrain only) to fail the document and cache checks: a retrain alone leaves the patient's document and saved answers in place. Niyati's own reason for L01 states that its pass "depends on the patient's document and cached answers being absent". We expect L08 to pass, because its fix clears the cache after publishing the new guideline. These expectations come from FC-DEV-2's evidence, not from a run under this rule.
- **Unchanged:** the answer key (`forgetcheck/lab/cases.yaml`, commit 405d3c3), every rule in `rules/rules_mvp.yaml`, the baselines and the stored verdicts. The stored-verdict comparison stays available on the page as a secondary view.
- **Addendum (4 Dec 2026, after one check run, before any page or presentation use):**
  - **The check run:** it was run once from the command line to confirm the runner works and leaves the real database byte-identical (SHA-256 the same before and after). It copied the *current* demo database. The owner had run step 4 in the app after the last reset, so the patient's document was already deleted in that database. `rag_delete` therefore found nothing to delete in L02.
  - **The flaw:** this is the same state dependency FC-DEV-2 described.
  - **Fix:** every case now copies the frozen pre-fix snapshot (`data/demo_snapshot.db`), so the result never depends on what was clicked in the demo. When no snapshot exists (unit tests), the given connection is copied.
  - **Check-run results, recorded in full:**
    - Six cases came out as the rule predicted. L01 STILL REMEMBERED (block); L02 and L03 STILL REMEMBERED (block); L04 NOT IN MODEL (hold); L07 OLD ANSWER REMAINS (block); L08 CORRECTED (approve).
    - Four cases were held: L05, L06, L09 and L10 INCONCLUSIVE (hold).
    - Answer-key matches: 5 of 10 (L02, L03, L04, L07, L08).
    - The simple checks said "forgotten" where the answer key did not: plain answer on L03 and one retrain on L04 (2). On L01 both simple checks said "forgotten", agreeing with the key, while ForgetCheck blocked because the document and saved answers remain.
    - Timing: guideline cases L07 took 15 s and L08 79 s (live assistant answers on CPU); every other case under 0.3 s.
