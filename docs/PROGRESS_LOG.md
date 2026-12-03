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
