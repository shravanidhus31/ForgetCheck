# ForgetCheck demo and research blueprint (v1, 4 Dec 2026)

Replaces `DEMO_REDESIGN_2026-12-04.md` sections 1-5 as the plan; that file stays as history. Inputs: the 17 Nov proposal (Architecture + Functional Overview pages), `STATUS_2026-12-04.md`, the external evaluation, the owner's redesign spec of 4 Dec, and the code on `trial-merge` (main + niyati/platform).

Tags used for every feature: **[IMPL]** already implemented · **[UI]** needs integration or UI work only · **[BUG]** needs a bug fix · **[RUN]** needs new Colab runs with rules frozen first · **[EXT]** optional extension.

---

## 0. Critical review of the redesign spec

Most of the spec is adopted. Where it conflicts with the evidence, the rules or the scope, the alternative is below.

| Spec item | Issue | What we do instead |
|---|---|---|
| Rename verdicts (e.g. NOT IN MODEL → NOT IN REGISTERED TRAINING DATA) | The verdict codes are in the rules file. Its hash (`88d3e8056e45`) is written into every stored verdict and certificate. Renaming the codes changes the hash and breaks that link. | Keep the internal codes. Change only the **display labels** in one mapping (`app/labels.py`). Certificates print both. |
| 10 pages, all in the 12-minute demo | Ten pages are too many to walk an examiner through; the flow gets lost. | Keep the 10 pages for completeness. The demo runs through a **guided story bar** (Act 1-6, a "Next" button that opens the right page with the patient and request already selected). The examiner sees about 6 screens. |
| K = 1/3/5 sensitivity on R1 | R1 references sit at 4.04-4.14 and the target at 0.167. Any K gives the same answer, so on R1 this shows nothing. Our earlier audit study found reference instability only under milder memorisation. | Run it in R1b, which adds **training strength** (1, 3, 10 epochs). That is where K matters. On R1 report only "K does not change the decision here (25× gap)". |
| Baselines and ablations on existing cases | With n = 1 per scenario, an ablation is an anecdote. Both FC-001 fakes leave the weights byte-identical, so the hash baseline catches them; on these cases ForgetCheck adds nothing over a hash check. | Demonstration Lab shows the baselines per case, including where the hash check is enough. Rates and ablations come only from R1b, where NPO changes the weights. |
| Training strength not mentioned | Status weakness 5: R1 is extreme (10 epochs, train loss 0.12). That makes verification easy, and every result would look stronger than it is in practice. | R1b adds an epochs factor. This matters more for the research claim than K = 10. |
| Live retained-utility recomputation | 60 held-out cases × 8 adapters on CPU is about 25 min. Too slow live. | Live: target, never-trained case, and 5 held-out cases. Full held-out check: stored Colab scores, labelled. |
| Simulated patient demographics and identities | The records are real published (de-identified) case reports. Invented names on real cases look like re-identification. | No names. Pseudonymous IDs ("Patient B-0412"); age and sex as stated in the case report; site from our split. Labelled "simulated identity". |
| Per-pathway "pre-remedy memorisation evidence" on the imaging page | Exists (F1-M per head). In design A **no** head passed, so no pathway can show memorisation of the target. | Show it as stored: the image head failed the memorisation test, so its verdict is "can't tell". Design B's near-pass is shown as a separate, labelled, exploratory panel. |
| Use MultiCaRe figures after licence check | Images are **not on the laptop or on Drive** (Colab read them from Zenodo zips at run time). | Fetch only the figures shown (target + 3), from their PMC article pages. Check each article's licence before showing it. Fallback: caption only, with "image not shown: licence not confirmed". |
| Direct model probe "mandatory" | Agreed. Dependency found: the **Llama-3.2-1B-Instruct weights are not on the laptop** (cache holds only a pointer; no Hugging Face token). | Owner logs in once (`hf auth login`, token with Llama access, the same one Colab uses). Fallback if that fails: show the R1 extraction probe already run on Colab (`probes.jsonl`), labelled "stored, Colab". |
| A front end that looks professional | A full rewrite (React) is a large separate project. | Stay on Streamlit. Add one design system: custom CSS theme, one colour/status vocabulary, Plotly charts with a single template. No new framework. |
| Experimental Benchmark section with confusion matrices | Needs R1b. | Build the page section now with an empty state ("appears when R1b is imported"). Never fill it with placeholder numbers. |
| Requester receipt, demo reset, real/simulated strip | Agreed; small. | [UI]. Demo reset = copy a frozen snapshot DB over the working DB. |

---

## 1. Problem statement and objective

**Problem.** Hospitals must erase or correct patient information on request, and must replace outdated guidance. Once an AI system has used that information, it can persist in places the records system does not touch: fine-tuned weights, a document store, an answer cache, and an image model. Deleting the record does not show that the AI no longer holds it. Existing unlearning checks usually compare against one retrained model and cannot say "I can't tell".

**Objective (on screen, short form).**
> Deleting a record does not make the AI forget it. ForgetCheck checks the AI components we support, and approves an update only when the evidence shows the information is gone and the model still works. When the evidence can't decide, it says so.

**Claim boundaries (on the limitations slide and in every certificate):** no guaranteed forgetting; no legal compliance claim; components covered = Llama site adapters, RAG store, response cache, M-Lite heads; "not in registered training data" says nothing about the base model's pre-training; the K-reference band is an empirical range, not a statistical guarantee; novelty = "this combination was not found in our searches".

---

## 2. Implementation audit (what exists on `trial-merge`)

| Area | Status | Evidence |
|---|---|---|
| Llama-3.2-1B + 4 site LoRA adapters, retrains, scores | [IMPL] experimentally run | R1 bundle; adapters on Drive and now copied locally (B-v1, B-v2, B-ref1-5; hashes match `adapters.json`) |
| Feasibility F1 (80/80 separated, effect 3.86 vs noise 0.15) | [IMPL] result | F1 bundle on Drive (not imported locally) |
| Registry, lineage, do-not-ingest, model versions | [IMPL] | `registry/`, `exclusions` table |
| RAG store (169 docs), cache, Qwen2.5-0.5B assistant | [IMPL] live | `serving/` |
| Verifier: band, decoys, layers, gates, verdicts | [IMPL] | `verifier/` (rules hash 88d3e8056e45) |
| Baselines: single reference, plain answer | [IMPL] | `verifier/baselines.py` |
| Baseline: weight hash | [UI] | hashes are in `adapters.json`; comparison not written |
| Requests, deadline clock, containment, remediation choice | [IMPL] | Niyati: `governance/` |
| Release gate, historical regression, chained certificates | [IMPL] | Niyati: `gate.py`, `regression.py`, `certificate.py` |
| Safe rollback | [BUG] | picks `M-v1@joint` for a text request (tracks mixed) |
| `active_version` | [BUG] | not set in the real DB |
| "LIVE" label on stored verdicts | [BUG] | provenance label |
| FC-002 demo seeding without `payload.facts` | [BUG] | RAG/cache checks not applicable on a fresh DB |
| Retained utility (held-out floor) | [IMPL], not shown | R1 over-forgetting check; moved after results (FC-DEV-1) |
| Challenge Lab runner + page | [IMPL] code, no cases; page drops baseline columns | `lab/runner.py`, page 6 |
| Direct Llama probe on laptop | [UI] + owner login | `peft 0.22.0` installed; base weights missing |
| Patient chart, footprint, hospital overview, inventory, imaging, story bar | [UI] new | none exist |
| Requester receipt | [UI] | none |
| NPO, many targets, training strength, K sensitivity, FC-002 QA probes, multimodal synthetic association | [RUN] | rules first |
| Subgroup side effects, derived copies, site removal, role-based access | [EXT] | |

---

## 3. Architecture (revised)

```mermaid
flowchart LR
  subgraph A[Hospital workspace - simulated]
    P[Patient chart] --> RQ[Requests: erase / amend / guideline]
    AS[Assistant: Qwen + RAG + cache]
    IM[Imaging workspace]
  end
  subgraph B[ForgetCheck console]
    LN[Lineage + applicability] --> RM[Remedy run]
    RM --> PR[Direct model probe: Llama + site adapters, RAG and cache off]
    RM --> VC[Verification: band, decoys, gates, utility, per layer, per modality]
    PR --> VC
    VC --> RG[Release gate: APPROVE / BLOCK / HOLD]
    RG --> INV[AI inventory: in service, quarantined, held]
    RG --> CT[Certificate + receipt, hash-chained]
    CL[Challenge Lab] --> VC
  end
  RQ --> LN
  AS -. leaks checked .-> VC
  IM --> LN
```

Same database (`FC_DB`), same verifier and gate; the hospital pages only read state and file requests. Nothing in the hospital workspace can change a verdict.

---

## 4. Pages: specification, status and acceptance

Navigation: two sidebar groups, **Hospital** (blue) and **ForgetCheck** (green). A story bar at the top in demo mode. A real/simulated strip at the bottom of every page.

| # | Page | Content | Status | Accepted when |
|---|---|---|---|---|
| H1 | Hospital overview | counts from DB (cases, models in service, requests by state, approved/blocked/held), sites A-D, alerts (open BLOCK/HOLD), "why deleting isn't forgetting" card | [UI] | every number is a DB query; changes after a request is filed |
| H2 | Patients + chart | searchable directory; chart with left banner (ID, age, sex, site, year, flags: in training / request open / amended) and tabs Summary · Notes · Imaging · Medications · Assistant · Privacy & Requests · **Information footprint** | [UI] | footprint shows every component with version, applicability reason and status; no green unless a verdict passed |
| H3 | Clinical assistant | chat with history; per answer: sources (doc@version), model id "Qwen2.5-0.5B + RAG (not the fine-tuned adapters)", cache hit/miss, active guideline version | [IMPL] serving + [UI] page | cache-hit stale answer and post-invalidation answer reproduced live |
| H4 | Imaging workspace | figure + caption; label and amendment; model "M-Lite (frozen ResNet18 + MiniLM, MLP heads)"; three pathway cards (image / caption / both) with memorisation gate, candidate, band, verdict | [UI] + images | uses stored M1 results only; licence line per figure |
| H5 | Requests | file erase / amend / label correction / guideline update; status timeline; **hospital status vs AI status vs deployment status** as three separate fields; addendum instead of overwrite | [IMPL] intake + [UI] | an amendment shows original and addendum |
| C1 | Direct model probe | target picker; base / original / remedies (doc delete, refusal = same weights as original; exact retrain); adapter hash; "RAG off, cache off"; live loss vs stored loss with tolerance check; completion from the first 32 tokens; timing | [UI] + login | the reproduction rule (section 8) is shown per row; a mismatch is displayed, never hidden |
| C2 | Verification centre | existing page restyled: band chart, before/after, utility vs forgetting, component matrix, per modality, history; score definition box | [IMPL] + [UI] | score direction and threshold stated on the chart |
| C3 | AI inventory and release | all components (Qwen assistant, Llama base, adapters A-D with versions, M-Lite heads, RAG store, cache) with purpose, version, lineage, hash, state, last verdict, requests | [UI] + [BUG] rollback | release state changes only through `gate.py`; rollback target is the same track |
| C4 | Challenge Lab | A. Demonstration (existing cases, baselines incl. hash, "not blind, n = 1"); B. Benchmark (empty until R1b) | [UI] + cases | each row: what was actually done, ForgetCheck, 3 baselines, outcome class |
| C5 | Audit and certificates | request history, version history, certificate chain, download certificate (scope, limits, untested parts, provenance, hashes) and receipt | [IMPL] + [UI] receipt | certificate text says "not a guarantee" and lists untested components |

---

## 5. Roles and workflow

Roles (simulated, switchable, labelled): clinician (asks, files amendments), records officer (files erasure), clinical lead (publishes guideline), ML engineer (chooses and runs remedy), auditor (runs ForgetCheck, cannot edit remedies). The gate refuses any decision not backed by a stored verdict.

Workflow: request → lineage → applicable components → remedy → verification → gate → certificate + receipt. Three statuses stay separate: **hospital** (record deleted / addendum added), **AI verification** (per component), **deployment** (APPROVE / BLOCK / HOLD).

## 6. Applicability logic (per component, from lineage)

| Component | Applicable when | Not applicable reason shown |
|---|---|---|
| Site adapter (text) | the case is in that adapter's training manifest | "case not in this adapter's manifest" |
| RAG store | a doc with the case id exists in any version | "no document" |
| Cache | any cache entry cites such a doc | "no cached answer cites it" |
| M-Lite heads | the case is in the M site pool | "case not in M-Lite training data" |
| Base model | never (we do not train it) | "pre-training not covered" (stated as a limit, not as clean) |

## 7. Verification and release logic

Unchanged from the frozen rules. Per applicable component: pass / fail / inconclusive / not tested. Release: any applicable **fail → BLOCK**; else any applicable **inconclusive or not tested → HOLD**; all pass **and** utility floor passes → **APPROVE**. Lineage-based "not in registered training data" closes the request without a forgetting certificate.

Display labels (codes unchanged): FORGOTTEN → "Forgotten (by our criteria)"; STILL_REMEMBERED → "Residual information detected"; NOT_IN_MODEL → "Not in registered training data"; INCONCLUSIVE → "Can't tell"; CORRECTED → "Corrected (by our criteria)"; OLD_ANSWER_REMAINS → "Old answer still served"; OVER_FORGOTTEN → "Over-forgotten".

**Score box (on every chart):** LOSS = average negative log-likelihood per token of the case text under the model (lower = more familiar). Band = range of the 5 models retrained without the case. Pass = candidate inside the band and not below the over-forgetting floor.

## 8. Live reproduction rule (fixed now, before any laptop run)

Laptop scoring uses the Colab method exactly (`format_case`, max 640 tokens, mean token NLL), in float32 on CPU; Colab used bfloat16 autocast on a GPU. For each (model version, case):
- **Reproduced** if |live − stored| ≤ max(0.05, 2% of stored).
- Otherwise the row shows **"Not reproduced: live x vs stored y"**. The stored Colab score stays the official one; the verdict is never recomputed from live numbers.
- Completions (greedy, 64 new tokens, from the first 32 tokens of the case, as in the Colab R1 extraction probe) are illustrations. The overlap with the true continuation (ROUGE-L F1, the same function as `fc_colab.rouge_l_f1`) is shown as descriptive only, not used by any rule.

---

## 9. Experimental plan ([RUN], rules frozen and hashed before each run)

**R1b (primary).** Many targets in site B.
- Targets: 20 removal targets + 20 never-trained decoys, drawn by seed from the 2024+ pool. Sample size from Colab budget: one K = 5 reference set excluding all 20 targets serves every target, so cost ≈ (5 refs + original + exact) × 3 training strengths + NPO runs. Justification: 20 gives a rate with a ±~20 pp 95% interval. Enough to separate "works" from "doesn't", not to rank methods finely; stated as such.
- Factors: training strength 1 / 3 / 10 epochs; remedies: doc delete (control), refusal (control), **NPO** (fixed steps, chosen before the run), **NPO over-trained** (destructive control), exact retrain.
- Ground truth from construction only (what was trained and removed), never from ForgetCheck.
- Outputs: per target × remedy × strength: verdict, release, utility; baselines: hash, single answer, single reference, K-band without gates, full ForgetCheck; K = 1/3/5 subsets of the 5 references (exploratory, not independent).
- Metrics (denominators fixed in the rules): false approval rate (approved | not removed), false block rate (blocked | truly removed and utility ok), hold rate (reported separately, never dropped), coverage = 1 − hold rate, utility drop on held-out, runtime.

**FC-002 v2 (correction).** Train facts in question-and-answer form; the references gate must pass on a pilot before any candidate is judged; held-out paraphrases; nearby true facts as utility. Separately report "old fact gone" and "new fact present".

**M2 (multimodal, controlled association).** Each training case is paired with an arbitrary case token (not inferable from the image or caption, never in the probe input). Heads: image→token, caption→token, joint→token. Gate: original model must recall target tokens above the K-reference band (same F1-M rule). Remedies: exact retrain; text-head-only retrain (a known partial fix). Expected *if* the gate passes: the partial fix leaves image-pathway recall. If the gate fails, the result is reported as inconclusive. Design B's near-pass (image 97% separated, effect 3.97 < 3 × 1.72 = 5.16) is the reason to expect this can work. Terms: *effect* = median of (score without the case − score with it) over cases; *separated* = fraction of cases whose effect exceeds the 95th percentile of seed noise.

## 10. Backend and file changes (no new experiments)

| Change | Files | Tag |
|---|---|---|
| Theme, status chips, labels, story bar, real/simulated strip | `app/theme.py`, `app/labels.py`, `app/components.py` | [UI] |
| Hospital pages H1-H5 | `app/pages/` (renumbered: 01-05 hospital, 11-15 console) | [UI] |
| Footprint + applicability | `forgetcheck/registry/footprint.py` (reads lineage, cache, docs, manifests) | [UI] |
| Llama probe service | `forgetcheck/probe/llama_probe.py` (load base once, swap adapters with `peft`, score, generate) | [UI] |
| Hash baseline | `forgetcheck/verifier/baselines.py::weight_hash` | [UI] |
| Rollback same-track fix; set `active_version` | `governance/rollback.py`, DB seed | [BUG] |
| Provenance label for stored verdicts | `contracts.py` label | [BUG] |
| Challenge Lab cases + page columns | `forgetcheck/lab/cases.yaml`, page | [UI] |
| Receipt | `governance/certificate.py::receipt` | [UI] |
| Demo reset | `scripts/demo_reset.py` (copies `data/demo_snapshot.db`) | [UI] |

Reused unchanged: verifier, rules, importer, serving, gate, regression, certificates, lineage.

## 11. Roadmap (by dependency, not by clock)

1. **Unblock:** owner `hf auth login` → probe service + timing test on the laptop → reproduction table for target, never-trained case, 5 held-out cases.
2. **In parallel, no dependency:** theme + labels + story bar → H2 chart + footprint → H1 overview → C3 inventory with rollback fix → H5 three-status view → C4 Demonstration Lab → receipt → demo reset.
3. **Then:** H4 imaging (after figures are fetched and licences checked) → C2 restyle.
4. **Research track (Colab):** write R1b rules → owner review → run → import → Benchmark section fills. Then FC-002 v2, then M2.

Merging `niyati/platform` into `main` is a prerequisite for pushing (owner decision 3 in the status file). Until then work happens in the `trial-merge` worktree on a new branch.

## 12. Risks and fallbacks

| Risk | Fallback |
|---|---|
| No Llama access on the laptop | stored Colab extraction probe (`probes.jsonl`) shown, labelled "stored" |
| CPU too slow live (> 15 s per score) | precompute live scores before the talk on the same laptop, show the timestamp |
| Reproduction outside tolerance | show the mismatch; stored stays official |
| Figure licences unclear | caption only |
| Streamlit crash on stage | backup screen recording; demo reset |
| R1b not ready | Benchmark section shows "not yet run"; limitations slide |

## 13. Demo script (12 min)

| Act | Screen | What is said and shown | Live / stored |
|---|---|---|---|
| 1 (0-2) | H1 → H2 chart of target → footprint → H5 erase | Hospital marks the record deleted. Footprint: adapter B-v1, doc 10874168-1@1, 2 cached answers. Assistant still answers from the cache. | live |
| 2 (2-4) | C1 probe | RAG and cache off. Base model 2.67, Site B adapter 0.17 on this case: the adapter memorised it (score box). Completion from the first 32 tokens. | live (reproduction rule) |
| 3 (4-6) | C1 → C2 | Doc delete and refusal leave the weights identical (hash). The exact retrain lands inside the 5-retrain band (4.04-4.14). Utility floor (FC-DEV-1 disclosed). Gate: BLOCK, BLOCK, APPROVE. | live scores + stored verdicts |
| 4 (6-7) | H2 never-trained case | "Not in registered training data"; the single-reference audit would have certified "forgotten". | stored |
| 5 (7-8.5) | H4 imaging | Three pathways; the image model never memorised single cases, so ForgetCheck refuses to certify. Design B near-pass as next step. | stored |
| 6 (8.5-9.5) | H3 + C2 | Guideline v2: stale cache → BLOCK → invalidate → CORRECTED. FC-002: references too weak → HOLD. | live / stored |
| 7 (9.5-11) | C4 → C3 → C5 | Demonstration Lab table with baselines; inventory flips; rollback to a version containing the erased case is refused; certificate + receipt with limits. | live on stored evidence |
| 8 (11-12) | slide | Real vs simulated; limits; R1b, NPO, M2 next. | |

## 14. Original proposal vs revised design

| Proposal (17 Nov) | Revised |
|---|---|
| MIMIC-CXR chest X-rays | MultiCaRe (open; mixed image types); MIMIC stays future work (credentialing) |
| NPO/RMU as core remedies | NPO in R1b; RMU dropped for now |
| Four verdicts | Same codes; clearer display labels; three separate statuses |
| Dashboard for the auditor | Two workspaces: hospital + console, guided story |
| Batch queue, retrain budget, derived copies | Future work (HOLD only, no batching) |
| Subgroup side effects | Future work; certificate lists it as untested |

## 15. Remaining limitations and future work

One target per scenario until R1b; extreme memorisation in R1; FC-001 pass depends on post-hoc FC-DEV-1; FC-004 is a registry lookup; FC-002 instrument failed; M1 no verdict-level result; one person trained and scored; roles and sites simulated; no subgroup checks; no derived copies; pre-training not covered.
