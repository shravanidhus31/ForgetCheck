# Decisions

| Date | ID | Decision | By |
|---|---|---|---|
| 2026-12-03 | D1 | Presentation 5 Dec 10:00 from Shravani's laptop (Core Ultra 5 225H, 16 GB RAM, no NVIDIA GPU); feature freeze 4 Dec 22:00 | Shravani |
| 2026-12-03 | D2 | Colab Pro; Shravani's account runs all GPU jobs | Shravani |
| 2026-12-03 | D4 | Private GitHub repo `forgetcheck`, local copy at C:\Users\shravani\dev\forgetcheck (outside OneDrive) | Shravani |
| 2026-12-03 | — | Streamlit + Python service layer + SQLite for the MVP (plan 6.2) | proposed, not objected |
| 2026-12-03 | D3 | No fourth member: team of 3. Lab case list -> Anuj (written before verdicts); lab runner + baselines -> Shravani; page 6 -> Niyati; slides shared (docs/TASKS.md) | Shravani |
| 2026-12-03 | D10 | Multimodal stays in the 5 Dec demo at a simple level (Track M-Lite: frozen encoders + three small heads, exact head retrain, per-modality checks). Track T stays the main deliverable | Shravani |
| 2026-12-03 | D11 | M-Lite dataset: MultiCaRe (licence and image-to-case linkage verified). IU X-ray only after its terms are confirmed in a browser | recommended; owner to confirm |
| 2026-12-03 | D12 | Shravani + Claude build M-Lite; Anuj and Niyati briefs unchanged. Label = image type, text input = case narrative (no captions) | Shravani |
| 2026-12-03 | D13 | M-Lite fallback ladder fixed before real data: design A (classify) if every head passes F1-M, else design B (match) if every head passes, else design A reported INCONCLUSIVE | Shravani |
| 2026-12-03 | G0 | F1 PASSED (median effect 3.86 vs p95 seed noise 0.15; 80 of 80 cases separated; run F1_20261203_135818): REMOVE demo goes ahead at 1B with the F1 settings | rule |
| 2026-12-04 | D7 | Live generator = Qwen2.5-0.5B-Instruct (FT-10: 1.2 s per answer on the presenting laptop; FC-003 verified live). Llama-3.2-1B comparison pending HF login on the laptop | Shravani (provisional) |
| open | D5-D9 | MVP scale, planted facts, CPU generator, scorer cross-check, local case-text copy (plan 2.2) | |
