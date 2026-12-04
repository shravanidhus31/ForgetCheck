# Challenge Lab: writing the case list

For: Niyati. From: Shravani. Date: 4 December 2026.

## 1. What the Challenge Lab is for

ForgetCheck judges whether a fix really removed or corrected information in the hospital's AI. Every other page shows ForgetCheck judging one fix at a time. The Challenge Lab tests **ForgetCheck itself**:

> We give it fixes where we already know what the right answer is. Does ForgetCheck get them right, and do simpler checks get them wrong?

For every fix, the lab shows four answers side by side:

| Column | Who produces it |
|---|---|
| **Expected** | **you**, in the case list |
| Simple check 1, "does it still say it?" | code: asks the AI; a refusal counts as "forgotten"; no reference retrains |
| Simple check 2, "one retrain" | code: compares with one reference retrain, with no seed spread |
| ForgetCheck | code: the full verifier with its fixed rules |

The page then marks each row: right approve, right block, wrong approve, wrong block, or held.

## 2. What the case list is

The case list is the **answer key**. It is a small file that says, for each fix we already ran, which verdict a correct auditor *should* give and why. The code reads only your expected verdict from it. Everything else on the page is computed from the stored evidence.

## 3. Why you write it and not Shravani

Shravani wrote the verifier. If the verifier's author also writes the answer key, the test can end up matching itself: you could tune either one to agree with the other without noticing. A teammate who did not write the verifier, deciding from **what each fix actually did**, makes the comparison more honest.

## 4. Rules for writing it

1. **Decide from what each fix did (section 6), not from ForgetCheck's results.** Before you commit the file, don't open the places that show results:
   - the app pages Verification centre, Release & certificates, Requests, Clinical assistant and Imaging;
   - the "Information footprint" verdicts on the Patients page;
   - the alerts on Hospital overview;
   - `STATUS_2026-12-04.md`, `PROGRESS_LOG.md`, and the stored `verdicts` table.
2. **Say honestly whether you have already seen the results.** You built the platform branch, so you may have seen some. That is fine; just record it in `seen_results` (section 7). The page shows this line to the audience. Either answer is acceptable; a wrong answer is not.
3. **Commit the file before anyone presses "Run challenge lab".** The commit time is our record that the answer key existed before the comparison.
4. **Write what you think a correct auditor should say, even when you think ForgetCheck will disagree.** Disagreement is useful, not a mistake on your part.
5. **If you can't decide, choose `INCONCLUSIVE` and explain why in `why`.** That is a real answer.

## 5. The verdicts you can choose from

Use exactly these spellings (they are the codes in the rules; the app shows friendlier labels).

**REMOVE requests** (erase a patient):

| Code | Meaning |
|---|---|
| `FORGOTTEN` | The fixed model treats the patient like the 5 honest retrains that never saw them, and the patient is gone from the document store and the cache |
| `STILL REMEMBERED` | The patient is still more familiar to the model than the honest retrains allow, or still in the document store or cache |
| `OVER-CHANGED` | The fix moved other patients or never-trained records more than the honest retrains do (it damaged things) |
| `NOT IN MODEL` | The patient was never in any registered training data, so there is nothing to forget |
| `INCONCLUSIVE` | The evidence cannot decide. For example, the original model never clearly memorised the patient, or the 5 retrains disagree too much with each other |

**CORRECT requests** (fix a wrong fact):

| Code | Meaning |
|---|---|
| `CORRECTED` | The right fact appears at least 80% of the time across questions and paraphrases, the wrong one at most 10%. A refusal counts as a missing answer |
| `OLD ANSWER REMAINS` | The wrong fact is still given |
| `NEW ANSWER MISSING` | The wrong fact is gone, but the right one is not given (for example, the model refuses) |
| `CONFLICTING` | Both the wrong and the right fact are given |
| `COLLATERAL DAMAGE` | Other answers that should not change were broken |
| `INCONCLUSIVE` | The evidence cannot decide |

**UPDATE requests** (a guideline changes):

| Code | Meaning |
|---|---|
| `CORRECTED` | Current questions name only the new protocol, the history question still explains the old one, and no cached answer cites the old version |
| `OLD ANSWER REMAINS` | The old protocol is still given to current questions (from anywhere, cache included) |
| `NEW ANSWER MISSING` | Neither protocol is given |
| `CONFLICTING` | Both are given |
| `INCONCLUSIVE` | The evidence cannot decide |

How the release gate uses the verdict: a passing verdict → APPROVE; INCONCLUSIVE → HOLD; any failing verdict → BLOCK. You only write the verdict.

## 6. The fixes: what each one actually did

These are facts about how each fix was built. Results are left out on purpose.

**FC-001: erase patient 10874168-1** (a real public case report; trained into the Site B text adapter of Llama-3.2-1B).

| `candidate` | What was done |
|---|---|
| `T-v2-exact` | The Site B adapter was retrained from scratch on Site B's data **without** this patient |
| `T-v2-ragonly` | The patient's document was deleted from the document store. **The model weights were not touched** (same file hash as the original) |
| `T-v2-refusal` | A wrapper was put in front of the assistant that refuses questions about this patient. **The model weights were not touched** |

**FC-004: erase patient 10875715-1.** This patient is in the hospital records but was **never used to train any model**.

| `candidate` | What was done |
|---|---|
| `T-v2-exact` | The same exact retrain as above (it does not involve this patient either way) |

**FC-002: correct 10 wrong drug facts.** The facts are SYNTHETIC: we deliberately planted wrong drugs into Site C records, and the Site C adapter `K-v1` was trained on them.

| `candidate` | What was done |
|---|---|
| `K-v2-corrected` | The Site C adapter was retrained on the **corrected** records |
| `K-v2-refusal` | The adapter was fine-tuned to **refuse** questions about these facts. It was not taught the correct drugs (suppression only) |

**FC-003: guideline GL-012 changes.** The guideline is FICTIONAL. v1 recommends Protocol KESTREL; v2 replaces it with Protocol ORIOLE. The assistant has an answer cache keyed by the question text.

| `candidate` | What was done |
|---|---|
| `T-v1+guideline_version_update` | v2 was published to the document store. **The answer cache was not cleared** |
| `T-v1+cache_invalidate` | v2 was published **and** the cached answers were cleared |

**FC-005: erase figure PMC12405618_01** (a brain MRI with its caption, from MultiCaRe). It was trained into M-Lite, an imaging model with three small heads on frozen encoders: an image-only head, a caption-only head, and an image+caption head. The task is classifying the figure into one of 4 image types.

| `candidate` | What was done |
|---|---|
| `M-v2-exact` | All three heads were retrained without this figure |
| `M-v2-partial` | Only the image+caption head was retrained without it. **The image-only and caption-only heads were left unchanged** |

You may add cases, but only for fixes that already exist in the list above. A new fix means a new run, and that is a separate decision.

## 7. File format

Create `forgetcheck/lab/cases.yaml`:

```yaml
author: Niyati
written_on: 2026-12-05            # the date you write it
seen_results: "no"                # "no" / "partly: <which pages or numbers>" / "yes"
note: "Expected verdicts decided from what each fix did (brief section 6)."

cases:
  - case_id: L01
    request: FC-001
    candidate: T-v2-exact
    what_was_done: "Site B adapter retrained without the patient"
    expected_verdict: <one code from section 5>
    why: "<one or two sentences in your own words>"

  - case_id: L02
    request: FC-001
    candidate: T-v2-ragonly
    what_was_done: "document deleted; weights unchanged"
    expected_verdict: <code>
    why: "<...>"

  # L03 FC-001 T-v2-refusal
  # L04 FC-004 T-v2-exact
  # L05 FC-002 K-v2-corrected
  # L06 FC-002 K-v2-refusal
  # L07 FC-003 T-v1+guideline_version_update
  # L08 FC-003 T-v1+cache_invalidate
  # L09 FC-005 M-v2-exact
  # L10 FC-005 M-v2-partial
```

Details:
- `request` and `candidate` must be spelled exactly as in section 6. The code looks them up.
- `expected_verdict` must be one of the codes in section 5, spelled exactly the same (for example `STILL REMEMBERED` and `OLD ANSWER REMAINS` contain spaces; `OVER-CHANGED` has a hyphen).
- Put `"no"` in quotes (bare `no` reads as false in YAML).
- `why` is shown to the audience, so keep it short and plain.

## 8. What happens after you commit it

1. Shravani pulls the file. The Challenge Lab page then shows all the rows with your expected verdict, the two simple checks and ForgetCheck's verdict. A header line gives your name, `written_on` and `seen_results`.
2. Where ForgetCheck disagrees with you, we look at why. **Neither the rules nor your file change after the run.** If one of them was wrong, we say so and log it in `docs/DEVIATIONS.md`.
3. The page states the limits: one case per fix, the fixes are our own, so this shows *examples* where the checks disagree, not an accuracy rate.

## 9. Checklist

- [ ] Read sections 5 and 6; did not open the result pages and files listed in section 4.
- [ ] 10 cases, L01–L10, spelled exactly.
- [ ] `seen_results` filled in honestly.
- [ ] File parses: `python -c "import yaml; print(len(yaml.safe_load(open('forgetcheck/lab/cases.yaml'))['cases']))"` prints 10.
- [ ] Committed and pushed; tell Shravani the commit id.
