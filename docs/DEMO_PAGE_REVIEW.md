# Demo page review and proposed flow (4 December 2026)

For: Shravani (project owner), to decide the next build round.

The current app has 13 pages in three menu groups. Every page works, but the order follows how the software is built, not the story we tell. The two most convincing moments are hard to see:
- the AI still remembers the patient after the record is deleted;
- the lineage (where the patient's data went) sits under "View 3 more".

This file reviews each page, then proposes one guided flow.

Legend: **LIVE** = computed by the app during the demo. **STORED** = computed on Colab and imported; it stays the official result.

## 1. Page-by-page review

### Hospital workspace (simulated)

| Page | What it does now | Live or stored | Problems | Proposal |
|---|---|---|---|---|
| **Hospital overview** | Objective box; key numbers (500 patients, 4 AI systems, 5 requests, blocked/held counts); "where information can live" boxes; sites table; **Alerts** list; links | Numbers and alerts read live from the database; the verdicts in it are stored | Alerts show raw ids (`T-v1+guideline_version_update`) and five near-identical yellow boxes; they mean nothing to the audience. Counts mix every experiment | Keep as step 1. Replace Alerts with a **request tracker**: one row per request in plain words ("Erase Patient B-009: 3 fixes tried, 1 approved") |
| **Patients** | Directory; chart for one patient with 7 tabs (summary, notes, imaging, medications, AI assistant, privacy & requests, information footprint) | Text and footprint live from the registry | Good EHR look, but 7 tabs is a lot to click through on stage; the footprint (the key tab) is last | Keep as step 2. Open on the **Information footprint** tab, or move it to the top |
| **Requests** | Request picker; live erase sequence (delete → ask → verify); table of fixes tried; "hospital says vs ForgetCheck finds" panel | Delete, answer and verify are LIVE | Step 2 shows a **pre-made cached answer** even before deletion (your screenshot), so nothing looks generated. No step shows the *model itself* remembering, only the cache | Rebuild as the centre of the demo (section 3) |
| **Clinical assistant** | Free chat; live FC-003 guideline sequence (steps 0–3) | LIVE: real Qwen answers, real cache, real verify | Works. The left chat column repeats the step answers | Keep as a step; hide the free chat by default |
| **Imaging** | MRI of the target; M-Lite card; per-head chips and small charts for the exact and partial fixes; "why can't tell" | Image and verdicts STORED | Works; the small charts collapse to a dot at 0 for two heads | Keep. Replace the two empty charts with one sentence; keep the caption-head chart |

### ForgetCheck console

| Page | What it does now | Live or stored | Problems | Proposal |
|---|---|---|---|---|
| **Model probe** | Llama-3.2-1B + real Site B adapters on the CPU; familiarity chart for 10 model versions; reproduction table; "same weights" card; extraction buttons | LIVE (all within tolerance of the stored values) | Strong but technical; separate from the erase story, so the link "this is why the leak matters" is lost | Split: the **recall moment** moves into the erase step; the chart stays as the **proof** step |
| **Verification centre** | Stored verdict, per-check table, M-Lite heads, evidence tabs | STORED | Old style; detailed; the audience doesn't need every check | Keep as "evidence detail", reached by a "see the evidence" link, not a demo stop |
| **AI inventory & release** | Serving components, model families with version tables and release state, safe rollback, do-not-ingest list | Live registry + stored verdicts | Good closing page | Merge with Release & certificates as the last step |
| **Release & certificates** | Gate decision, rollback/regression check, hash-chained certificate download, version history | Gate computed now from the stored verdict | Old style; overlaps with inventory | Merge into the last step: gate + certificate for FC-001 only |
| **Challenge lab** | Runs listed cases against ForgetCheck and the two simple checks | LIVE run | Empty until Niyati's `cases.yaml` | Optional step at the end once the file exists |
| **Command centre** (tools) | Request intake form with roles; recent requests | LIVE | Duplicates "file a request" on the Patients page | Move out of the demo ("Explore" menu) |
| **Lineage graph** (tools) | Sankey: target → adapters → versions, target → documents, target → cache keys; registry table; document versions | LIVE registry | **Hidden**, old style, raw ids, no story | Bring into the flow as step 3, redrawn (section 3) |
| **Remediation studio** (tools) | Containment action, method choice, stored candidates, "send to ForgetCheck" | LIVE | The erase step already does this for the demo | "Explore" menu only |

## 2. Your two questions

### Q1. The chat answer is already generated. What live element?

The cached answer is real, but it was made before the demo, so the audience never sees anything being generated. Two live elements, both tested today on this laptop:

**(a) Live assistant answer, then the leak.**
- *Before* deletion, the clinician types a **new** question about the patient. Qwen + document search answer it live (a few seconds), and the answer is saved in the cache, as a real hospital assistant does.
- After the document is deleted, the **same question** comes back from the cache: the leak.
- A **reworded question** finds nothing in document search: the document store is clean.
- All three are real calls to `answer()`, which stores new answers in the cache by design.

**(b) The hospital's own fine-tuned model still remembers (the strongest moment).** Tested today with only the **case title** as the prompt (`Case report: <title>`), greedy, 80 tokens, on the CPU:

| Model | What it wrote | Overlap with the real report | Time |
|---|---|---|---|
| Original Site B adapter (in service; weights unchanged after the document delete) | "A 79-year-old man was referred to dermatology for evaluation of skin lesions 2 weeks following an acute care visit for presumed lower extremity cellulitis treated with oral cephalexin…": the real report, word for word except the age (real: 77) | ROUGE-L 0.97 | 22 s |
| Exact retrain without the patient | "A 61-year-old male, with a history of diabetes mellitus type 2…": a different, invented patient | ROUGE-L 0.16 | 19 s |

So: the document is deleted, the clinician types only the case title, and the hospital's model writes out the patient's history. After the exact retrain, it can't.

A chat-style question ("What happened in the case report '…'?") did **not** make either model recite (ROUGE-L 0.05 / 0.06). The adapter was trained on raw report text, not on Q&A, so the honest framing is "the Site B note model completes a report from its title", not "the chatbot answers a question". These live completions are illustrations under the blueprint's section 8 rule; no verdict uses them. The stored extraction result (0.984 vs ≤ 0.266 for the clean retrains) is what the verifier uses.

### Q2. What is the Alerts box?

It lists every **stored ForgetCheck verdict whose release decision is BLOCK or HOLD**, newest first, as request id · candidate version id, with two chips: the verdict and the release decision. In your screenshot:

| Row | What it means |
|---|---|
| FC-005 · M-v2-partial / M-v2-exact: Can't tell, HOLD | Imaging erasure. Neither fix can be judged: the image heads never memorised the figure, and the caption head failed the memorisation test across cases |
| FC-002 · K-v2-refusal / K-v2-corrected: Can't tell, HOLD | Wrong drug labels (planted, synthetic). Can't tell because the honest retrains on the corrected data give the right drug only **17%** of the time, so the rule (needs 80%) cannot judge any fix |
| FC-003 · T-v1+guideline_version_update: Old answer still served, BLOCK | Guideline v2 was published but the cache still serves v1 |
| (further down) FC-001 document-delete and refusal fixes: BLOCK; FC-004: not in training data, HOLD | |

It is accurate but not presentable: ids instead of words, and nothing says which patient or what was done. The request tracker proposed above replaces it.

Note for the story: the "wrong labelling" case (FC-002) is **not** a success story. It is a can't-tell result because the reference retrains themselves did not learn the corrected fact. Show it in one sentence as an honest limit, not as a demo step.

## 3. Proposed demo flow

Menu reorganised into **"Demo (in order)"**, with steps numbered 1–8 and a "Next step →" button at the bottom of each. Everything else goes under **"Explore"**.

| Step | Screen | What happens | Live? |
|---|---|---|---|
| 1 | **The hospital** | Objective sentence; 4 AI systems; request tracker in plain words | data live |
| 2 | **The patient** (B-009) | Chart, opened on the information footprint: record, document, cache, Site B model | live registry |
| 3 | **Trace** (lineage, redrawn) | Left-to-right graph: Patient → Site B training set → Site B adapter → model in service; Patient → document → cached answers. Each box carries a status chip. "Deleting the record touches one box." | live registry |
| 4 | **Erase** (rebuilt Requests) | (a) clinician asks a new question → **live answer**; (b) officer deletes the document; (c) same question → **served from cache**; (d) reworded question → nothing found; (e) **type the case title into the Site B model → it writes the patient's history live**; (f) send the fix to ForgetCheck → per-layer result → **BLOCK** | all LIVE |
| 5 | **The proper fix, and proof** (Model probe) | Exact retrain: same title → different patient (live); familiarity chart, original vs exact vs 5 references (live, within tolerance); all FC-001 fixes side by side: document delete BLOCK, refusal BLOCK, exact retrain APPROVE (stored) | LIVE + stored |
| 6 | **Images** | MRI; Can't tell / HOLD and why | stored |
| 7 | **Guideline change** | FC-003 steps 0–3: KESTREL from cache → BLOCK → cache cleared → ORIOLE → APPROVE | LIVE |
| 8 | **Release** | Inventory + gate + FC-001 certificate + do-not-ingest list; one line each on FC-002 (can't tell, 17%) and FC-004 (never trained) | gate computed now |
| (9) | Challenge lab | When `cases.yaml` exists | LIVE |

Each step shows a small **LIVE / STORED** badge next to every result, so the audience always knows what is happening now.

Timing: step 4 needs about 30 s of model time on stage (Llama loads in ~27 s; load it at app start in the background, then each completion takes ~20 s). Step 5's chart takes 1–2 minutes; it can reuse the step 4 run or be pre-run.

## 4. Build list (in dependency order)

1. Menu: "Demo (in order)" + "Explore"; "Next step →" buttons; story bar matched to the 8 steps.
2. Step 4 rebuild: live question → delete → cached repeat → reworded question → Site B model completion from the title → verify. Llama loaded once and shared with step 5.
3. Step 3: redrawn lineage graph (a node-link diagram with status chips, built from `registry.lineage`).
4. Step 5: add the "fixes side by side" panel and the exact-retrain completion; keep the chart.
5. Step 1: request tracker replaces Alerts.
6. Step 8: merge inventory with the release gate and certificate.
7. LIVE/STORED badges everywhere; tests; full rehearsal run, then reset.
