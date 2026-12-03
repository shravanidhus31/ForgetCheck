# What to do, in dependency order

Team: **Shravani**, **Anuj**, **Niyati**. Presentation: 5 Dec, on Shravani's laptop (a fixed date). Work is ordered by **what must exist first**, not by clock times.

**Names of every model version and bundle (real and FIXTURE):** [`docs/BUNDLES.md`](BUNDLES.md).

**Each person's full brief (v2: what exists, dependencies per step, numbered how-to):**
- Anuj: [`docs/briefs/BRIEF_ANUJ.md`](briefs/BRIEF_ANUJ.md): document store, cache, live answers, CPU fixes, UPDATE/CORRECT checks, lab case list, planted facts.
- Niyati: [`docs/briefs/BRIEF_NIYATI.md`](briefs/BRIEF_NIYATI.md): registry and lineage, requests, containment, release gate, safe rollback, certificate, regression, app pages.
- Shravani: below.

**Before building any feature:** check it in [`docs/PAPER_CHECK.md`](PAPER_CHECK.md) against the papers we rely on (Porter et al. 2026; Audit to Forget 2023; our overview and architecture). If the design changes, update that file first.

## The first goal: one request through the whole pipeline
FC-001, "remove one site-B patient":

> request → lineage → fixes (fake RAG-only, real retrain) → ForgetCheck verdicts → release gate → evidence report.

Everyone builds against the contracts and the FIXTURE bundle now. The real Colab bundle replaces it when it exists. Nothing advanced (NPO, regression polish) starts before FC-001 runs end to end on real data.

## Dependency map
```
contracts + FIXTURE bundle (done) ─┬─> Anuj A1-A7 ─────────────┐
                                   ├─> Niyati N1-N9 ───────────┤
                                   └─> verifier REMOVE (done) ─┤
F1 on Colab ─> R1 notebook ─> R1 run ─> import ────────────────┼─> FC-001 end to end (real)
F1 subset on Drive ─> Anuj A8 planted facts ─> R2 run ─────────┼─> FC-002 (real)
Anuj A3-A6 + A9 ───────────────────────────────────────────────┴─> FC-003 (live)
```

## Shravani, in order
0. **Status 3 Dec:** F1 PASSED (Gate G0 = GO). The M1 (M-Lite) and R1 (text REMOVE) notebooks are on Drive and running.
1. **F1 on Colab** (done). Run [F1_feasibility.ipynb](https://colab.research.google.com/drive/1R-hBecQjKWCx-lt-pixMMWcvJe7MC_N8) and paste the numbers from cells 2 and 5. It decides Gate G0 (go / escalate / fallback).
2. **Share `MyDrive/forgetcheck/data` with Anuj** (Viewer, by person, not by public link) once `subset_v1.jsonl` exists. He needs it for the planted facts.
3. **R1 notebook** (with Claude): 4 site adapters; 5 references without the target; 1 exact-retrain candidate; base-model scores; scores on the site, decoy, calibration and heldout pools; extraction probes; bundle with SHA256SUMS.
4. **Run R1, then import it:** `python -m forgetcheck import <bundle>`. Check `verify()` on FC-001 and FC-004.
5. **Page 4 tabs** (reference band, decoys, leakage, utility) as functions Niyati's page calls.
6. **R2 notebook and run** (CORRECT): needs Anuj's planted facts.
7. **Lab runner and baselines** (single-reference audit, plain answer check), reading Anuj's `lab/cases.yaml`.
8. **NPO run**, only after FC-001 works end to end on real data.
9. **Slides:** problem, literature (Porter, AFS, Gulati & Wunder, our paper), method, results; numbers only from evidence reports.

## Together, before the presentation
- Fresh install on Shravani's laptop from the README.
- The acceptance checklist in `docs/MVP_PLAN.md` section 14.
- A backup recording and a rehearsal.
