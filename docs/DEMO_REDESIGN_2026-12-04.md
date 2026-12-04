# Demo redesign: a hospital-system simulation for ForgetCheck (4 Dec 2026)

> **Superseded as the plan by `DEMO_BLUEPRINT.md` (4 Dec 2026).** Kept as history.

Why: the six Streamlit pages show ForgetCheck's internals, but not the hospital around it. The audience never sees a patient chart, the clinical chatbot, or the X-ray, so the problem ("the record is gone but the AI still knows") is never shown, and the objective is unclear. This file has (1) what real hospital systems contain, (2) the proposal vs what is built, (3) how to make the objective clear, (4) the proposed demo.

---

## 1. What a hospital system looks like, and what our simulation needs

Sources are listed at the end. Layouts vary by vendor and site; we copy common patterns, never a vendor's name, logo or look.

| Real pattern | What it is in real systems | What we copy for the demo |
|---|---|---|
| **Patient banner / storyboard** | Epic moved the patient header to a left-side "Storyboard" with activity tabs across the top; demographics are reachable from it. OpenEMR's dashboard has demographics on the left and problems on the right. | Left column on every patient screen: case ID, age, sex, site (A-D), year, and **flags**: "used to train: Site A adapter v1", "erasure request open", "amended record". |
| **Chart Review tabs** | Tabs for encounters, notes, labs, imaging, procedures, medications; Results Review shows results over time. | Tabs: **Summary · Notes (case report) · Imaging · Medications · AI Assistant · Privacy & Requests**. |
| **PACS / imaging viewer** | Worklist; image shown with the report and prior studies side by side. | Imaging tab: the MultiCaRe image on the left, its caption/report on the right, label shown as a chip. |
| **Amendments / addenda** | HIPAA 45 CFR 164.526: patient may request amendment; entity acts within 60 days; accepted amendments are appended or linked, not deleted, and relevant parties notified. Radiology: an addendum is added to the signed report; the original stays visible; the change is notified. | "Request amendment" button on a note or an image label → the record shows an **addendum** with who/when. This is the trigger for FC-002 (wrong drug) and FC-005 (wrong label). |
| **Erasure / consent** | GDPR Art. 17, India DPDP Act 2023; handled by records / privacy office, with a deadline. | "Privacy & Requests" tab: erasure form, deadline clock, status timeline (already in Niyati's request intake). |
| **AI inside the EHR** | Epic's generative features: draft replies to patient messages (clinician reviews before sending), chart summaries. Human review is the norm. | **AI Assistant tab**: a chat that answers from documents, shows its sources (doc@version), model version, and "from cache". |
| **AI model inventory / registry** | Health systems are building AI inventories: what each model does, what data it reached, version history (MSK Model Registry, Vanderbilt VAMOS, Inova, Mount Sinai). Escalation path: pause, recalibrate, retire. Epic's open-source Seismometer validates models locally (not generative ones yet). | **"AI in service" screen**: text assistant (Llama-3.2-1B + 4 site adapters), X-ray model (M-Lite), RAG store, response cache; each with version, training data, status (in service / quarantined / held). ForgetCheck sits here as the release check. |
| **Provenance / audit trail** | FHIR Provenance records how a resource was created or updated; AuditEvent records use. | Lineage view (built): record → adapter version → model versions → documents → cache entries; certificate chain (built). |

**Features the unlearning simulation needs (minimum):**
1. A patient chart that shows the record and *where it went* (training, documents, cache, image model).
2. A chatbot that really answers, with sources, so the leak is visible.
3. A request button inside the chart (erase / amend / guideline update), as a clinician or records officer would use.
4. A hospital-side "done" status (record deleted, addendum added) next to ForgetCheck's verdict, so the gap is visible.
5. The AI inventory with a release switch that ForgetCheck controls (approve / block / hold).
6. Role switch: clinician, records officer, ML team, auditor (simulated roles, labelled).

---

## 2. Proposal (17 Nov, v3) vs what is built (4 Dec)

| Proposal item | Built? | Note |
|---|---|---|
| **a. System the hospital runs** | | |
| Frozen base LLM 1B-3B + one LoRA per site (4 sites) | ✅ | Llama-3.2-1B; sites simulated from one dataset |
| Records registry: record → shard → adapter version, hashes | ✅ | lineage page |
| Do-not-ingest list | ✅ | table `exclusions`; used by rollback |
| RAG store + clinical assistant | ✅ partial | 169 docs (guidelines + case reports); live answers use **Qwen2.5-0.5B + RAG, not the site adapters**. Weight memory is shown only from Colab scores |
| **b. One request** | | |
| Intake (erase, correct, site removal), deadline clock | ✅ | site removal not exercised |
| Remedy chooser: RAG delete, exact shard retrain | ✅ | |
| Remedy: NPO / RMU (approximate) | ❌ | only listed; both FC-001 fakes leave weights unchanged |
| Executor: new version, old kept, hashes | ✅ | |
| Release gate, rollback | ✅ | rollback picks an X-ray head (bug) |
| Escalate loop (still remembered → stronger fix) | ⚠️ | gate mentions it; no automatic loop |
| Batch queue for "can't tell" | ❌ | verdict is HOLD; no batching |
| Hash-chained certificate stating limits | ✅ | |
| Receipt to requester | ❌ | |
| **c. Inside ForgetCheck** | | |
| Before/after score, K-retrain two-sided band | ✅ | K = 5 |
| Decoys inside the request | ⚠️ | in code; least tested; FC-004 is a registry lookup |
| Calibration set, validity gates (memorised? references work?) | ✅ | F1, F1-M, references gate (FC-002 HOLD) |
| Hidden probes: paraphrase | ⚠️ | 3 phrasings in FC-002; probes failed as an instrument |
| Hidden probes: partial ID, relearning | ❌ | |
| Leak across weights / RAG / cache | ✅ | RAG + cache live; weights from stored scores |
| Per-modality check (image / report / both) | ✅ code, ❌ result | M1: heads did not memorise → INCONCLUSIVE |
| Side effects by subgroup | ❌ | certificate lists it as "not in the MVP" |
| Four verdicts + NOT IN MODEL + correction verdicts | ✅ | |
| **d. Lifetime** | | |
| Retrain budget, full retrain, re-verify all past requests | ⚠️ | historical regression re-check ✅; budget and full retrain ❌ |
| Derived copies (merged, quantized, distilled) | ❌ | cache only (stretch item) |
| **Functional overview** | | |
| Track M data: MIMIC-CXR (credentialed) | changed | MultiCaRe v3.0.1 (open, no credentialing); images are case-report figures of mixed types, not only chest X-rays |
| Track M model: image + report encoder classifier | ✅ | M-Lite: frozen ResNet18 + MiniLM, MLP heads |
| Planted test cases with known answers (Challenge Lab) | ❌ | `lab/cases.yaml` not written |
| Dashboard | ✅ | 6 pages, but internal-facing; no patient chart, no chatbot page, no image viewer |

**The demo gap in one line:** every ForgetCheck part needed for the story exists, but the *hospital side* (chart, chatbot, image viewer, AI inventory) is missing, so the audience cannot see what is being protected or why.

---

## 3. Making the objective clear

**One objective sentence, on screen the whole time:**
> When a hospital must remove or correct information, deleting the record is not enough: the AI may still know it. ForgetCheck checks every place the AI could still hold it, and blocks release until it is gone, or says honestly that it cannot tell.

Ways the demo carries it:
1. **Open with the failure, not the tool (30 s).** Records officer deletes a patient's record → green "Deleted" in the chart → clinician asks the assistant about that patient → it still answers, from the cache. The problem is shown before any explanation.
2. **Two columns side by side: "Hospital says" vs "ForgetCheck finds".** Hospital: record deleted ✓, addendum added ✓, guideline v2 published ✓. ForgetCheck: weights ✗, documents ✓, cache ✗ → BLOCK.
3. **A "where does this information live?" map per patient:** chart record · document store · answer cache · text model (site adapter) · image model (image / caption / both). Each lights up green or red after a fix. This is the architecture, shown as the patient's footprint instead of a diagram.
4. **Five verdict words only,** with colour: Forgotten / Corrected (approve), Still there (block), Not in model, Can't tell (hold). "Can't tell" is shown as a strength: the system refuses to give a false certificate.
5. **The release switch in the AI inventory** flips only from ForgetCheck's verdict. Nobody can override it.
6. **Close on the certificate** with its "what this does not cover" list.
7. **A real / simulated strip** at the bottom of every screen: "Real models and real operations on public case reports; hospital, roles and names simulated; wrong drugs planted; guidelines fictional."

---

## 4. Proposed demo: three acts in one hospital

Screens: **AI in service** (inventory) → **Patient chart** (banner + tabs) → **ForgetCheck verdict panel** (slides in from the right, with the existing Verification Centre behind it).

| Act | Trigger in the chart | What the hospital shows | What ForgetCheck finds (real results) | Live or stored |
|---|---|---|---|---|
| **1. Erasure** (FC-001, FC-004) | Records officer: "Erase this patient" on case 10874168-1 | Record deleted, document removed | Fake fixes (document delete only; refusal wrapper): weights still hold the case (0.167 vs band ~4.1) → **BLOCK**. Exact retrain → **FORGOTTEN** (under FC-DEV-1, say so). Second request for a never-trained case → **NOT IN MODEL**, where the single-reference audit wrongly certified "forgotten" | cache + document leak live; weights from R1 scores |
| **2. Wrong record** (FC-002 text, FC-005 image) | Clinician: "Amend" a medication line; radiologist: "Correct label" on an image | Addendum shown, original kept | FC-002: **CAN'T TELL** (references give the right drug only 17%; margins as supporting evidence). FC-005: per-modality chips image / caption / both → **CAN'T TELL** (the model never memorised single cases, F1-M failed) | stored (R2, M1) |
| **3. Guideline update** (FC-003) | Clinical lead publishes GL-012 v2 | "v2 active" | Assistant still answers v1 from the cache → **STILL THERE, BLOCK**; clear cache → **CORRECTED** | fully live |

**Optional strongest live moment (needs downloads; decide first):** load Llama-3.2-1B + the R1 site adapter on the laptop, give it the first sentence of the target case, and let it complete the rest of the case word for word; then load the exact-retrain adapter and show it cannot. This makes the weights leak live instead of a number. Needs: the R1 adapters from Drive (the local R1 bundle has none), gated Llama access on the laptop, a timing test on CPU.

**Needed for the image act:** the actual image files for the M1 cases shown (target PMC12405618_01 and 2-3 others). They are not on the laptop; they are in MultiCaRe `PMC1.zip` on Zenodo / the Colab Drive copy. Check each figure's licence on its PMC page before showing it.

**Build approach (recommended):** add the hospital pages to the existing Streamlit app (same DB, same verifier, no new numbers), restyled as an EHR-style layout: patient banner left, tabs on top, chat panel, image viewer, inventory. The existing six pages stay as the "ForgetCheck console" the auditor opens.

---

## Sources
- Epic layout (institutional training pages): [Western University, chart review](https://support.westernu.edu/TDClient/1848/Portal/KB/ArticleDet?ID=155956); [Johns Hopkins, Storyboard tip](https://medicine-matters.blogs.hopkinsmedicine.org/2020/02/epic-tip-of-the-week-february-28-2020/); [Rady Children's Storyboard tip sheet](https://www.rchsd.org/documents/2020/12/pediatric-grand-rounds-storyboard-tip-sheet.pdf/); [Ottawa Hospital, Storyboard vs header](https://ottawahospital.on.ca/wp-content/uploads/2020/11/How-to-Switch-between-Storyboard-and-Workspace-Header.pdf); [Iowa Epic support](https://epicsupport.sites.uiowa.edu/node/571)
- OpenEMR dashboard: [OpenEMR v7 new patient record](https://www.open-emr.org/wiki/index.php/HOWTO:_Create_a_New_Patient_Record_-_OpenEMR_v7); [OpenEMR v6+ walkthrough](https://www.open-emr.org/wiki/index.php/OpenEMR_v6+_Walkthrough)
- PACS (vendor material, unverified claims): [Philips enterprise imaging](https://www.philips.com/healthcare/resources/landing/enterprise-imaging/diagnostics); [RADIN PACS](https://www.radinhealth.com/radin-pacs)
- Amendments: [45 CFR 164.526 (Cornell LII)](https://www.law.cornell.edu/cfr/text/45/164.526); [AHIMA practice brief](https://journal.ahima.org/Portals/0/archives/AHIMA%20files/Patient%20Access%20and%20Amendment%20to%20Health%20Records%20(2013%20update).pdf); [MedPro, EHR amendments](https://resource.medpro.com/EHR-amendments)
- Radiology addenda: [RSNA change-in-results notification](https://rsna.org/uploadedFiles/RSNA/Content/Science_and_Education/Quality/change-in-results-notification-PQI-QIC5.pdf); [UW Radiology addendum guidelines](https://wiki.radiology.wisc.edu/index.php/Addendum_Guidelines); [RCR audit on addenda](https://www.rcr.ac.uk/career-development/audit-quality-improvement/auditlive-radiology-templates/issuing-addenda-to-radiological-reports-ensuring-that-discrepant-reports-discovered-at-mdts-are-properly-recorded-qsi-ref-xr-704/)
- AI in the EHR: [Epic and Microsoft, GPT-4 in EHRs](https://www.epic.com/epic/post/epic-and-microsoft-bring-gpt-4-to-ehrs); [Epic AI for clinicians](https://epic.com/software/ai-clinicians); [Becker's, UNC In Basket pilot](https://www.beckershospitalreview.com/healthcare-information-technology/ehrs/how-unc-healths-epic-chatbot-pilot-will-inform-the-way-ai-is-used-in-ehrs/)
- AI governance: [Seismometer (GitHub)](https://github.com/epic-open-source/seismometer); [Fierce Healthcare on Seismometer](https://www.fiercehealthcare.com/ai-and-machine-learning/epic-releases-ai-validation-software-health-systems); [TechTarget, centralising AI management](https://www.techtarget.com/healthtechanalytics/feature/As-AI-tools-multiply-health-systems-are-centralizing-AI-management); [Vanderbilt VAMOS (medRxiv)](https://www.medrxiv.org/content/10.1101/2025.06.05.25329034.full.pdf)
- Provenance: [FHIR Provenance](https://hl7.org/fhir/provenance.html)

The trade-press and vendor sources above are summaries, not primary documents; the legal and FHIR pages are primary.

---

## 5. Response to the external evaluation (ForgetCheck_Demo_Evaluation.md, 4 Dec)

**Accepted:**
- The weights leak must be shown on the real model: add a "model probe" mode (Llama-3.2-1B + R1 adapters, RAG and cache off). The R1 adapters are on Drive (45 MB each). The chat stays Qwen + RAG and is labelled as such.
- Show retention next to forgetting.
- Narrow the objective: "checks the supported components"; NOT IN MODEL means "not in the registered training data", not "the base model never saw it"; the K = 5 band is empirical, not a guarantee.
- Challenge Lab before more hospital features; fix the rollback bug.
- NPO (a fake that changes the weights) and many targets are the most valuable new runs. Rules are written before each run.

**Corrected or limited:**
- Retention already exists as the R1 over-forgetting (held-out) check. It needs to be shown, not built. Caveat: that floor was moved after the results were seen (FC-DEV-1).
- The cross-modal scene ("text forgotten, image still remembers") cannot be shown, even as an illustration. The M1 image head did not memorise single cases (14% separated), so there is no image memory to leave behind. The honest lead is design B (text PASS, image 97% separated but effect 3.97 < 5.16) plus the proposed synthetic-association challenge set, as a new run with rules fixed first.
- M1 design A classified image type (4 classes), not a disease.
- Challenge Lab: C2 and C3 change no weights, so a hash check also catches them. C6 and C7 need new runs. With one case each and expected answers written by us, the lab shows behaviour, not verifier accuracy. Label it "not blind, n = 1 per case". False-approval rates need many targets (R1b).
- Live re-scoring on the laptop (CPU, float32) will differ slightly from the Colab scores (GPU). The stored Colab scores stay official; the live numbers are shown as a reproduction.
- Title: "multimodal" only with "tested; no verdict-level result yet".

**Split:**
- No new runs: hospital pages, model-probe mode, retention shown, Challenge Lab with the existing cases, rollback fix.
- New runs (rules first, Colab): R1b many targets + NPO fake; multimodal synthetic associations; FC-002 probes in question-and-answer form.
