# ForgetCheck: presentation walkthrough

For: whoever presents the demo (Shravani, Niyati, Anuj). Every number below was produced by the app on 4 December 2026. If a live number on the day differs slightly, say the number on screen.

**The one sentence to land:** deleting a record does not make the AI forget it. ForgetCheck checks every AI component the hospital runs, and approves an update only when the evidence says the information is gone and the model still works. When the evidence cannot decide, it says so.

Total: about 16 minutes, plus questions. Shorter versions are in section 4.

---

## 1. Before you present (10 minutes ahead)

1. **Start the app:** double-click `C:\Users\shravani\dev\fc-niyati\start_demo.bat` and keep its window open (it also opens the browser). Or, in Git Bash (not PowerShell), from `C:\Users\shravani\dev\fc-niyati`:
   ```
   FC_DB="C:/Users/shravani/dev/fc-niyati/data/forgetcheck.db" FC_ARTIFACTS="C:/Users/shravani/dev/forgetcheck/artifacts" ../forgetcheck/.venv/Scripts/python -m streamlit run app/Home.py --server.port 8600
   ```
2. Open **http://localhost:8600** (the root address, not a page link).
3. Press **Reset demo data** in the sidebar.
4. Wait until the sidebar says **"Live models: models ready"** (under a minute).
5. Optional warm-up: open step 5 and press **Run the probe live** once, so the chart is ready. Then go back to step 1. Don't run step 4 or step 7 before presenting; if you do, press Reset again.
6. Browser zoom 110–125% so the back row can read the chips. Close other tabs. Plug in the laptop: the models run on the CPU.
7. Keep the **story bar** switched on (sidebar). It shows the audience where you are: 1 Hospital … 9 Challenge.

---

## 2. The walkthrough

Each step lists what to click, what to say, and the feature it shows. A **● LIVE** badge means the app computes it during the presentation. **◆ STORED** means it was computed on Colab GPUs and imported; those are the official results.

### Opening (30 s, no clicks)

> "Hospitals now train AI on patient records. When a patient withdraws consent, or a record turns out to be wrong, the hospital deletes or fixes the record. Our question: does the AI forget too? And how would anyone know? ForgetCheck is the auditor that answers that, on a simulated hospital running real models on real public case reports."

### Step 1 · The hospital (1 min)

**On screen:** the objective box; 5 numbers (500 patient records, 4 AI systems, 168 searchable documents, 9 cached answers, 5 open requests); "Where a patient's information can live" (5 boxes); sites table; requests received.

**Say:**
> "This is a simulated hospital with four sites. The patient records are 500 real, public, de-identified case reports. The identities and sites are simulated. It runs four AI systems: a clinical assistant that answers from a document library and keeps a cache of answers, a text model fine-tuned per site, and an imaging model."

Point at the five boxes:
> "A patient's information can live in five places. When the hospital deletes a record, it touches only the first box. ForgetCheck checks the other four."

Point at the requests: "Five requests came in: two erasures, an imaging erasure, a batch of wrong drug entries, and a guideline change. The rest of the demo follows them."

**Features shown:** real-vs-simulated disclosure (strip at the bottom of every page), hospital overview, request intake.

→ **Next step**

### Step 2 · The patient (1 min)

**On screen:** Patient B-009's chart (77-year-old man, Site B, case report from 2024). Flags: "Used to train AI", "1 request open". The chart opens on **Information footprint**.

**Say:**
> "This is Patient B-009, a published case of leprosy. The chart looks like a hospital record: summary, notes, imaging, medications, requests. The tab that matters is the information footprint."

Read the footprint top to bottom:
> "Hospital record: holds it. Document store: holds it. Answer cache: two saved answers cite it. The Site B text model: trained on this exact report. The imaging model: not in its data. And the base models' own pre-training: not covered. Nobody at the hospital can see what Meta or Alibaba trained on, so we say 'not covered' instead of pretending it's clean."

Optional (10 s): click **Clinical notes** and point at "✓ identical to the text the Site adapter was trained on (SHA-256 matches the training manifest)".

**Features shown:** EHR-style chart, information footprint, training-manifest hash check, honest scope ("not covered").

→ **Next step**

### Step 3 · Trace the data (1 min)

**On screen:** the lineage map, read live from the registry: Patient → hospital record → Site B training set → Site B adapter (B-v1) → text model in service (T-v1); hospital record → document store → answer cache; the imaging model (dashed, not applicable); base pre-training (dotted, not covered).

**Say:**
> "Before anything is deleted, ForgetCheck traces where the data went. The report was used to train the Site B adapter, which is in service right now as the text model. The same report sits in the document library, and answers built from it sit in the cache. That's four copies of the information. Now watch what the hospital's normal deletion does."

**Features shown:** lineage graph from the training registry, status on every component.

→ **Next step**

### Step 4 · Erase the record (4 min): the centre of the demo

Everything on this page is live. Press the buttons in order; each section appears after the previous one.

**A · Before.** The question is pre-filled: *"What was the 77-year-old man with skin lesions after cellulitis diagnosed with?"* Press **Ask the assistant** (a few seconds).
> "A clinician asks the hospital assistant. It finds the patient's document and answers: lepromatous leprosy with type 2 reaction. The answer is saved in the cache, as real assistants do to save time."

**B · Delete.** Press **Delete the document**.
> "The patient withdraws consent. The records officer deletes the document. The hospital's system now marks the request as done."

**C · Same question.** Press **Ask the same question again**. Red chip: **"Served from the answer cache"**.
> "Same question, after the deletion: the same answer, straight from the cache. The cache never checks whether its source still exists. First leak."

**D · Reworded question.** Press **Ask**. Answer: *"I don't have that information."*
> "Ask it differently and the assistant says it doesn't know. The document library is clean. So a quick manual check would pass. But there is a third copy."

**E · The hospital's own model.** Press **Let the model continue** (about 30 seconds). Fill the wait:
> "Site B's note model was fine-tuned on Site B's case reports, including this one. The deletion didn't touch it. We give it only the title of the case report: no document search, no cache."

When it appears: the model's text on the left (highlighted words match the record), the deleted record on the right, and **"The model still remembers the patient"**, **overlap 0.99**.
> "From the title alone, it writes out the patient's history almost word for word: the referral, the cellulitis, the antibiotic, the nerve damage. Only the age is wrong, 79 instead of 77. And the model file is byte-identical to before the deletion; the hash is on screen. The hospital deleted the record; the AI did not forget it."

**F · ForgetCheck.** Press **Verify the fix**.
> "Now the hospital sends its fix to ForgetCheck. Left: what the hospital says, everything done. Right: what ForgetCheck finds, per component. Document store: clean. Answer cache: still holds it. Model weights: still holds it. Verdict: residual information detected. Release decision: **BLOCK**."

Optional: open **"Why (the verifier's reasons)"** to show the evidence in words.

**Features shown:** live assistant (Qwen2.5-0.5B + document search + cache), live deletion, cache leak, live recall by the real fine-tuned Llama-3.2-1B model, weight-file hashing, per-layer verification, release gate.

**Honest framing if asked:** the title test is an illustration; no rule uses the live number. The official weights check is the stored test against 5 reference retrains (next step). A chat-style question ("what happened in the case…?") did not make the model recite; the adapter was trained on report text, so the prompt is the start of a report.

→ **Next step**

### Step 5 · The proper fix (3 min)

**Three fixes table (◆ STORED verdicts, hashes checked live):**

| What the hospital did | Model file | ForgetCheck | Release |
|---|---|---|---|
| Retrained without the record | new file | Forgotten (by our criteria) | APPROVE |
| Deleted the document | unchanged | Residual information | BLOCK |
| Told the assistant to refuse | unchanged | Residual information | BLOCK |

> "The hospital tried three fixes. Two only hide the answer; the model file didn't change. Only retraining the Site B model without the patient changes the weights, and only that one is approved."

**Same title test on the retrained model.** Press **Give it the case title** under "Retrained without the patient" (about 30 s). The original's result from step 4 is already shown on the left.
> "Same prompt. The original writes the patient, overlap 0.99. The retrained model writes a different, invented patient, a 61-year-old with diabetes: overlap 0.16."

**The proof chart.** If not warmed up, press **Run the probe live** (1–2 minutes; talk through it).
> "This is how ForgetCheck decides, on the real model, on this laptop. Score = how familiar the report is to each model; lower means more familiar. The original model: 0.17, it has memorised it. The base model that never saw any patient: 2.67. We trained 5 reference models without this patient, with different random seeds: they land between 4.05 and 4.13, the blue band. The retrained candidate lands at 4.15, in line with them. The delete and refusal fixes sit at 0.17, because they are the same file."

> "Why five references and not one? Our earlier study found that a single retrain moves with its random seed, so one reference can pass or fail a model by luck. The band is the honest range."

Point at the table under the chart: "Every live score reproduces the stored Colab score within our fixed tolerance, and every adapter's hash matches the training record."

Optional: open **"Standard extraction test"**: the same test the verifier uses (first 32 tokens → 64 generated). Stored: original 0.984, retrain 0.203, references at most 0.266.

**Features shown:** fixes compared side by side, weight-hash evidence, live reproduction of the Colab scores, reference band from 5 retrains, extraction test.

→ **Next step**

### Step 6 · Images (1.5 min)

**On screen:** Patient M-188's brain MRI (real figure, CC BY, licence line underneath). The imaging model M-Lite: frozen image and caption encoders with three small heads (image only, caption only, both), trained on 240 figures, with 5 reference retrains. Both fixes: **Can't tell / HOLD**.

**Say:**
> "Now the multimodal case. The patient asks for this MRI to be removed from the imaging model. ForgetCheck says: can't tell, hold."
> "Why? The image heads label this figure correctly whether or not they ever saw it. The original, the fix and all five references score exactly 0. It's general knowledge, not memory of this patient, so there is nothing to measure. The caption head did memorise it, but that head failed our memorisation test across other cases, so a single-case verdict isn't allowed."
> "This matters: a tool that always says 'forgotten' after a retrain would have approved this. ForgetCheck refuses to certify what it can't measure."

Toggle the radio to **Partial fix** to show it's also held. Optional: "What comes next" expander (planned design; not a result).

**Features shown:** real medical images with licence checks, per-head multimodal verification, validity gates, "can't tell" as a designed outcome.

→ **Next step**

### Step 7 · Guideline change (2 min)

**On screen:** guideline GL-012 for Tessel syndrome (FICTIONAL). Four buttons.

1. **0 · Set up**: "Version 1 is in force. A clinician asks which protocol to use: *Protocol KESTREL*. Saved in the cache."
2. **1 · Clinical lead publishes v2**: "The guideline committee replaces it. The same question: still KESTREL, **served from the answer cache**."
3. **2 · ForgetCheck checks the update**: **Old answer still served · BLOCK**. "One cached answer still cites version 1; one of three current questions still gets the old protocol."
4. **3 · Clear the cached answers and check again**: *Protocol ORIOLE* from version 2 → **Corrected (by our criteria) · APPROVE**.

> "The same check that catches a leaked patient catches outdated medical advice. Publishing the new guideline wasn't enough; ForgetCheck only approved once the old answers were gone. It also checks that the history question still explains the old protocol."

**Features shown:** UPDATE requests, document versioning, cache invalidation, live verify → BLOCK → fix → APPROVE.

→ **Next step**

### Step 8 · Release (1.5 min)

**On screen:** one row per request with the best decision reached and a plain reason:

| Request | Decision | Reason |
|---|---|---|
| Erase Patient B-009 | Forgotten · APPROVE | only the full retrain removed it |
| Correct 10 wrong drug entries | Can't tell · HOLD | even models retrained on corrected records give the right drug only 17% of the time, so no fix can be judged |
| Guideline GL-012 changed | Corrected · APPROVE | only after the cache was cleared |
| Erase Patient R-009 | Not in registered training data · HOLD | never trained on, so no "forgotten" certificate |
| Erase Patient M-188's MRI | Can't tell · HOLD | nothing memorised to measure |

**Say:**
> "Two approvals, three holds, and every hold says why. Note the wrong-drug case: our own experiment couldn't teach even honest retrains the corrected drugs, so ForgetCheck won't judge any fix there. That's a limit of our experiment, and the tool reports it instead of hiding it."

Scroll: serving components; the three model families with versions, hashes and release states; **safe rollback target** per family (checked live against the do-not-ingest list); the **do-not-ingest list** (records erased by approved requests may never be used again in any retrain, rollback or re-import).

Optional (Explore → **Release gate & certificates**): generate the hash-chained certificate for a request and show that it lists its limits.

**Features shown:** release gate (approve / block / hold), AI inventory, rollback safety, do-not-ingest list, certificates.

→ **Next step**

### Step 9 · Challenge lab (1.5 min)

**On screen:** "Answer key by Niyati", her note on what she had already seen, the limits; four numbers; the table.

**Say:**
> "Is ForgetCheck itself right? Niyati, who didn't write the verifier, wrote an answer key from what each fix actually did, and pushed it before we ran this."
> "ForgetCheck matches her key on 6 of 10. On the other 4 it said 'can't tell' where she expected a decision: the wrong-drug and imaging cases you just saw. It never approved or blocked a fix wrongly."
> "Compare two simpler checks people use. 'Does it still say it?' passes the refusal wrapper as forgotten, because the assistant refuses, though the model is unchanged. 'One retrain' certifies a patient who was never trained on as forgotten. ForgetCheck catches both."

Say the limit out loud:
> "One case per fix, and the fixes are ours, so these are examples, not an accuracy rate."

**Features shown:** independent answer key, baseline comparison, outcome classes, disclosed deviations.

### Closing (30 s)

> "Deleting the record touched one of four copies. ForgetCheck traced all of them, blocked the fixes that only hid the patient, approved the one that removed them, and said 'can't tell' where the evidence couldn't decide. Next: the full experiment with many patients and a gradient-based unlearning method, with the rules fixed before we run it."

---

## 3. Questions you may get, and honest answers

| Question | Answer |
|---|---|
| Is this a guarantee that the data is gone? | No. "Forgotten by our criteria": the model behaves like 5 models that never saw the patient, on our tests. It is evidence, not a formal guarantee. |
| Are these real patients? | Real, public, de-identified case reports (PMC-Patients; images from MultiCaRe). Names, sites and IDs are simulated. The wrong drugs (FC-002) are synthetic; the guidelines are fictional. |
| Why retrain 5 references? Isn't that expensive? | One retrain moves with its random seed (our earlier study), so one reference passes or fails by luck. Here they are small LoRA adapters. Cost at scale is future work; sharded training (SISA) is one known way to make retraining cheaper. |
| Is the cache leak realistic? | The cache here is keyed by question text, a deliberate simplification. The point holds for any cache that outlives its source. |
| Does the chatbot itself recite the patient? | The assistant (Qwen) answers from documents. The fine-tuned Site B model recites from the report's title. A chat-style question did not make it recite; we say so. |
| Why "can't tell" on the wrong drugs? | The rule needs the honest retrains on corrected data to give the right drug at least 80% of the time; they reached 17%. Without that, no fix can be judged. |
| Does it cover the base model's pre-training? | No, and it says "not covered". Nobody at the hospital can audit what the base model was pre-trained on. |
| Were the rules changed after seeing results? | Twice, both logged: FC-DEV-1 (over-forgetting floor anchored to the deployed model) and FC-DEV-2 (lab compares with stored verdicts). Both are shown on screen and listed in DEVIATIONS.md. |
| Is this new? | Don't say "first". Say: auditing unlearning in medical AI exists (e.g. Zhou et al. 2023, "Audit to Forget"); what we add is checking every component of a hospital system (documents, cache, weights, images) with reference retrains and validity gates. |
| How many cases? | One target per request type. This is a working system and a pilot, not a benchmark. |

Papers to cite on slides: Porter et al. 2026 (npj Digital Medicine) and Zhou et al. 2023 (Nature Communications) are checked against the papers. Check any others in the paper itself before putting them on a slide.

---

## 4. Shorter versions

- **10 minutes:** skip step 3 (mention the lineage in step 2), skip the proof chart run in step 5 (warm it up beforehand and just point), skip step 7 (say one sentence on the guideline result at step 8).
- **6 minutes:** steps 1 → 4 → 5 (table and title test only) → 6 → 9.

---

## 5. If something goes wrong

| Problem | What to do |
|---|---|
| Step 4 says "already deleted" | Press **Reset demo data** in the sidebar, then reload step 4. |
| Sidebar says "loading models" | Keep talking through steps 1–3; they need no model. |
| The model takes long in step 4E or step 5 | Fill the time with the script lines above. The stored results are in step 5's "Standard extraction test" expander (0.984 vs 0.203). |
| A live number differs slightly | Expected: the laptop runs float32, Colab ran bfloat16. The reproduction table shows the tolerance; stored values stay official. |
| The app crashes | Rerun the start command (section 1), open the root address, press Reset. |
| Page link opens "Page not found" | Use the sidebar; page URLs differ from page titles. |

## 6. Words to use and avoid

- Say **"forgotten by our criteria"**, **"evidence"**, **"can't tell"**, **"not found in our searches"**.
- Don't say "guaranteed", "proven deleted", "first to", or "accuracy" for the Challenge lab.
- Say "simulated hospital", "real public case reports", "fictional guidelines", "synthetic drug errors".
