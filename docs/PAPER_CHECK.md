# Paper check: every feature against the papers we rely on

**Rule:** before a feature is built, it is checked here against the papers it rests on: a quote with its page, whether our design matches, and the gap if not. Only papers we have read in full are quoted:
- **[P]** Porter et al., "Machine unlearning as a governance imperative for clinical AI", *npj Digital Medicine* 9:876 (2026). A Perspective with no experiments. READ in full.
- **[A]** Zhou et al., "A unified method to revoke the private data of patients in intelligent healthcare with audit to forget" (AFS), *Nature Communications* 14:6255 (2023). Image and tabular classifiers. READ in full.
- **[O]** Our own design pages (proposal v3): *ForgetCheck Functional Overview* and *ForgetCheck Architecture* (3 Dec 2026). They are designs, not evidence.

Other papers keep the reading status they have in `docs/MVP_PLAN.md` (e.g. Gulati & Wunder 2611.33525 PARTIAL). Novelty wording stays "not found in our searches".

Status key: ✅ matches · 🔧 changed after this check · ⏳ gap, planned · ⚠️ limit we must state.

---

## 1. The test bed (the hospital system)

| Feature | What the paper says | Our design | Status |
|---|---|---|---|
| One adapter per site (sharding) | [P] p.3: "systems expecting frequent or large-scale deletion should be designed for partitioning from the outset (e.g., sharding)". Table 1: partitioning "supports targeted removal for data in the affected shard". | Frozen base + one LoRA per site; removal retrains one site adapter | ✅ |
| Fine-tuning covers only part of what the model knows | [P] p.3: "For fine-tuned foundation models, unlearning addresses only the fine-tuning contribution, not what the base model learned." | 2024+ cases only (after the Llama 3.2 cutoff); the certificate must say the base model is not covered | ✅ data rule; ⚠️ goes in every certificate's "not covered" list (Niyati, N7) |
| RAG store separate from weights | [P] p.1: "We distinguish unlearning of model parameters from deletion in retrieval-augmented systems ... and from full retraining." p.3: with RAG, "unlearning becomes largely document deletion rather than model modification". | Weights, RAG and cache get separate verdicts. A RAG delete never counts as weight removal | ✅ |
| Response cache in scope | [P] p.3: "Prompt histories, retrieval logs, any fine-tuning data, and the base model itself may still remain in scope". p.4: "If any node is missed, a residual signal persists." | Cache layer check | ✅ cache. ⚠️ We keep no retrieval log in the MVP, so "retrieval logs" goes in "not covered" |
| Versioned data and models, registry, lineage | [P] p.3: "a model registry, robust data lineage, versioned datasets and models, and append-only audit logs". Box 1: "dataset manifest, consent and licence status, and lineage to model versions". | Manifests, adapters, model_versions tables; every version kept; append-only audit log enforced by database triggers | ✅. ⏳ "consent and licence status" per record (Niyati, N2) |

## 2. Requests and governance (Porter Box 2 is our pipeline)

| Box 2 step | What [P] p.4 says | Our design | Status |
|---|---|---|---|
| 1 Intake | "log the request, verify authority, and define scope and trigger" | Request row, SIMULATED role check, audit event | 🔧 `Request.trigger` added (withdrawal / erroneous_record / guideline_change) |
| 2 Impact mapping | "use the model registry and data-lineage records to identify affected models, versions, and services" | `registry.lineage()` | ✅ (Niyati) |
| 3 Containment | "decide whether to continue, restrict, roll back, or suspend deployment pending remediation" | Was missing from our plan | 🔧 `governance.rollback.contain()` added as a stub (Niyati, N4) |
| 4 Approval | "set the required assurance level, acceptable downtime, and validation margins" | Thresholds pre-registered in `rules/rules_mvp.yaml`, hashed into every verdict | ✅ |
| 5 Method choice | "select retraining, approximate unlearning, partitioned unlearning, or certified unlearning; document the rationale" | Remediation Studio | 🔧 `RemediationResult.approach` and `.rationale` added. Box 1 also asks for a "declared approach ... with an assurance target" |
| 6 Execution | "lock the baseline, perform unlearning in a controlled environment, and record artefacts and forget targets" | The original version is never changed; Colab bundles carry hashes; `excluded_ids` on every candidate | ✅ |
| 7 Validation | "run the pre-specified validation battery; if thresholds fail, roll back or escalate" | `verify()` → gate; block, hold or approve | ✅. ⏳ escalation is a logged event (Niyati, N5) |
| 8 Deployment | "update the registry and audit log, publish release notes, monitor drift, and close the case" | Gate updates the active version | ⏳ release notes and case closing (Niyati, N7). ⚠️ drift monitoring is not in the MVP |

| Feature | What the paper says | Our design | Status |
|---|---|---|---|
| Thresholds fixed in advance | [P] p.3: "pre-register a validation plan for each ... Failed validation should trigger rollback and escalation". p.2: "pre-specified non-inferiority thresholds". | Rules written before results; sha256 in every verdict; changes go to DEVIATIONS | ✅ |
| Rollback | [P] Box 1: "rollback capability". p.5: "Where assurance thresholds cannot be met, model disgorgement may be the only defensible remedy". [O] Architecture panel b: "fail or over-forgotten → roll back to the previous version". | **We do not follow [O] here.** Rolling back to the previous version would bring an erased patient back. Safe rollback = the newest version whose manifests hold no excluded ID, otherwise quarantine | 🔧 (design decided in the guidemap; Niyati, N6) |
| Release notes for clinicians | [P] p.3: "Clinician-facing revision notes in EHRs should explain what changed, why, and with what effect on performance and calibration." Box 1: "clinician-facing release notes". | Was missing | ⏳ a release-note section in the certificate (Niyati, N7) |
| Do-not-ingest list | [O] Overview step 9: "The deleted IDs go on the do-not-ingest list". | `exclusions` table | ⏳ filled when a REMOVE is approved (Niyati, N8) |
| Re-check past requests | [A] p.7: the institution may retrain when degradation "exceeds the institution's predefined budget" or "introduces new data". [O] Overview: "full retrain, then all past requests checked again". | Historical regression: re-run stored checks on every new active version | ⏳ (Niyati, N9). Retrain budget: semester |
| Deadline clock | [O] Overview: "GDPR one month; DPDP 'reasonable time'". [P] Box 1: "Operational service levels: timelines". | `Request.deadline` | ⏳ shown on page 1; certificate says whether it was met (Niyati) |

## 3. The verifier (ForgetCheck itself)

| Check | What the paper says | Our design | Status |
|---|---|---|---|
| Exact retrain is the yardstick | [P] p.3: "Exact unlearning will remain a gold standard against which more practical methods are judged." p.4: naive fine-tuning "preserved a large fraction of diagnostic performance on data that were meant to be removed, whereas full retraining reduced that performance substantially". | References are exact retrains of the site adapter without the target | ✅ |
| Several references, not one | [A] p.9: "all reported values were the average of 5 replicate experiments" (no spread reported). Our paper: the retrain reference moves with the seed. | K = 5 references; spread reported; a spread gate | ✅. ⚠️ K = 5 with one target is a pilot band (not the full assurance) |
| Two-sided band (over-forgetting) | [A] Table 2 p.5: AFS (k = 0.75) QF100 p = 1.08e-03, below an honest retrain without the data (Independent teacher k = 0.75: 1.57e-01). *Our reading, not the paper's claim:* a forget set that looks less member-like than a true retrain is over-forgetting. [P] p.3: "catastrophic forgetting". | Above the band = OVER-CHANGED, flagged for review | ✅ |
| Calibration data kept apart | [A] Fig. 4a p.4: the calibration dataset is "Disjoint" from the training data; thresholds are fitted on it (Algorithm 1, p.10). | `calibration` pool sets tau (seed wobble); it is never used as decoys or targets | ✅ |
| Can we judge a single patient? | [A] Table 1 p.5: at query size 1, QO p = 1 and QNO p = 1 for every method. [A] p.7: "AFS is not applicable for individual-level forgetting ... perform the forgetting as a batch once the amount of data reaches the required threshold". | Our method differs: a per-record LOSS compared with K retrains of the same record, not a set t-test. Whether it works at n = 1 is exactly what **F1** tests. If the target was not memorised → INCONCLUSIVE, never a pass | ⚠️ depends on F1. ⏳ batching queue (semester) |
| Dose-response validity gate | [A] Fig. 4e p.4: the audit p-value falls as the share k of trained samples in a mixed query set QM falls. | Planned gate: requests 0/25/50/75/100% trained must order correctly | ⏳ semester |
| Checker independent of the fix | [A] Algorithm 2 p.10: `loss_AFS = loss_classification + loss_KD + loss_audit`, so AFS is graded by the test it optimises (our observation). [O] Overview Fig. 1: ForgetCheck "never depends on the fix team's numbers". | The verifier never trains, reads raw scores and live tables itself, and ignores any status the fix code writes | ✅. ⚠️ In the MVP one person runs both training and scoring on Colab; the independence is in the code path, and the roles are SIMULATED |
| Hidden memory (extraction probe) | [P] p.3: assurance "depends on the threat model, the strength of the unlearning method, and the residual signal that can be recovered from the modified model". [A] p.5: fine-tuning or retraining only the last layers "is not enough to forget the information". | Prefix → greedy continuation → ROUGE-L, compared with the references | ✅ (runs in R1) |
| Collateral damage | [P] p.3-4: "a dermatology AI that unlearns melanoma cases from one group may underperform for patients of similar skin types". [P] p.5: thresholds pre-specifying "both absolute floors and tolerable relative degradation". | Relative: retained same-site cases vs references. **Fixed floor:** never-trained held-out cases vs the untouched base model | 🔧 `heldout_floor` added to the rules (before any MVP result) and to the code. ⏳ similar-patient and subgroup checks: semester |
| Membership test as part of the battery | [P] p.5: "a core battery of checks (discrimination, calibration, key subgroups, membership inference where feasible) re-run after each event". | Per-record LOSS, Min-K% and ZLib are membership scores | ✅ membership. ⚠️ calibration and subgroups are not in the MVP, so they go in "not covered" |
| Approximate fixes are weaker evidence | [P] p.3: "approximate methods are best understood as risk-reduction tools and may be inadequate where the trigger is consent-driven privacy erasure". | NPO (if run) is judged by the same band | ⚠️ an NPO certificate must carry this sentence (Niyati, N7) |
| Never-trained requests | [O] Overview: "Says 'not in the model, nothing to remove' instead of a false alarm". Our paper: standard audits misread never-learned requested authors in 18 of 18 TOFU runs. [A] Fig. 4a shows QNO (never trained) is what an audit must reject. | Registry check → NOT IN MODEL, release on hold, a "not in model" certificate (not a forgetting certificate) | ✅ |
| Repeat until it passes | [A] p.2: "These two processes should be repeated until the new model passes the evaluation." [O] Architecture b: "still remembered → stronger fix, check again". | A blocked candidate goes back to the Remediation Studio; each attempt is stored | ✅ by design (Niyati page 3) |

## 4. CORRECT and UPDATE

| Feature | What the paper says | Our design | Status |
|---|---|---|---|
| Wrong labels or records | [P] p.2: "A sepsis model may have been trained on outcome labels later found to be erroneous"; "relabelling or masking may correct the data pipeline, while retraining or unlearning addresses the model's learned dependence on the affected data. In practice, clinical remediation may require both." | Planted wrong facts (SYNTHETIC). A corrected-data retrain changes the weights; a RAG record replacement changes only the retrieval layer and is labelled "retrieval-level correction" | ✅ (Anuj) |
| Guidelines change | [P] p.2: "Similar issues arise when tumour taxonomies change, laboratory reference ranges are updated, or practice guidelines are reversed." Box 1 trigger: "guideline or label changes". | Versioned FICTIONAL guidelines, stale-cache check, history question | ✅ (Anuj). [O] marked the guideline case "demo only"; it stays a bounded verification demo, not a research claim |
| Refusal is not a correction | [P] p.2: relabelling vs retraining are "not interchangeable" (above). | A refusal counts as NEW ANSWER MISSING | ✅ (rules) |

## 5. What this check changed
1. Added the `heldout_floor` check, a fixed floor anchored to the base model (rules + code + test).
2. Added the optional fields `Request.trigger`, `RemediationResult.approach` and `RemediationResult.rationale`.
3. Added the `contain()` stub for the containment step.
4. Added to Niyati's brief: release notes, case closing, consent/licence status, escalation event, NPO caveat sentence, and the fixed "not covered" list.
5. Restated that we do **not** follow the architecture page's "roll back to the previous version"; we use safe rollback.

All rules changes were made before any MVP model was trained, so none of them is a deviation.
