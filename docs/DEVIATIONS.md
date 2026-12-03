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
