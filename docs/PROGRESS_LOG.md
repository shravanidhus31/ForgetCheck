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
