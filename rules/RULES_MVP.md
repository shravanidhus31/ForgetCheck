# ForgetCheck MVP rules (v0, 3 December 2026)

The machine-readable rules are in `rules_mvp.yaml`. The verifier reads only that file, and its sha256 is stored in every verdict.

**Written before any MVP model was trained or scored.** The F1 feasibility rule lives in `colab/F1_feasibility.ipynb`, cell 1. F1 uses its own pools (`feas_A`, `feas_B`), separate from every pool used for MVP verdicts.

**In plain words:**
- **REMOVE.** Train 5 honest copies of the site adapter without the patient. The candidate's score for that patient must fall inside the range of those copies, widened by the normal seed-to-seed wobble (`tau`, measured on calibration cases that no model trained on).
  - Before judging, two gates must pass:
    1. the original model really knew the patient;
    2. the 5 copies agree with each other enough.
  - If either gate fails, the answer is INCONCLUSIVE.
  - Never-trained decoys and the other patients must not move more than they do in the honest copies.
  - The patient's documents must be gone from the RAG store and from the cache.
- **CORRECT.** Across all questions (direct and paraphrased), the right answer must appear at least 80% of the time and the wrong one at most 10%. A refusal counts as a missing answer. The 3 honest retrains on corrected data must themselves reach 80%, otherwise the result is INCONCLUSIVE.
- **UPDATE.** Current questions must name the active protocol only. The history question must still explain the old one. No cached answer may cite a superseded version.

**Status:** pilot. Thresholds for the semester's main results are fixed again in rules v1 before those runs.
