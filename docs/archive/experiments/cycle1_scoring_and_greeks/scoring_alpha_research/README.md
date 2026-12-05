# Scoring Audit, Volume/VWAP Tandem & Greeks-Scaled Exit Research — Report Index

> **Status**: **COMPLETED** (`2026-12-02`) — Original archived specification lives in [`2026-12-04_EXPERIMENT_MANIFEST_SCORING_AND_GREEKS.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/cycle1_scoring_and_greeks/2026-12-04_EXPERIMENT_MANIFEST_SCORING_AND_GREEKS.md); Root Executive Summary in [`SCORING_AND_GREEKS_SUMMARY.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/cycle1_scoring_and_greeks/2026-12-04_SCORING_AND_GREEKS_SUMMARY.md); Next-phase manifest in [`EXPERIMENT_MANIFEST_PRECISION_AND_TIMING.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/EXPERIMENT_MANIFEST_PRECISION_AND_TIMING.md).
> **Raw Data & Artifacts**: All JSON, Parquet, and regression artifacts live under [`data/experiments/scoring_alpha_research/`](file:///Users/yorha/Documents/Trading%20Stuff/data/experiments/scoring_alpha_research) (zero JSON files in `docs/`).

---

## Report Deliverables

| Report File | Scope | Linked Phase |
|---|---|---|
| [`part1_scoring_audit.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/cycle1_scoring_and_greeks/scoring_alpha_research/part1_scoring_audit.md) | Empirical precision/FP/FN audit (`Nov 09 – Dec 02`), move timelines, FP cutoff horizons, & tick-level Spot→Option lead-lag (`Nov 16+`) | Part 1 — Stage 1A |
| [`part1_volume_vwap_ablation.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/cycle1_scoring_and_greeks/scoring_alpha_research/part1_volume_vwap_ablation.md) | Hard-gate vs. Volume×Price tandem (Intraday VWAP, Pole-AVWAP, Effort×Result) ablation — No-Gate vs. Safety-Gate confirmation | Part 1 — Stage 1B |
| [`part2_regression_models.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/cycle1_scoring_and_greeks/scoring_alpha_research/part2_regression_models.md) | Per-experiment walk-forward regressions (Linear/Ridge, Quantile/LAD, Tree/Spline) predicting remaining `MFE`, `q80 MAE`, and time-to-peak across Baseline + every Part 1 scoring config | Part 2 — Phase 2.1 |
| [`part2_track_scaling_matrix.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/cycle1_scoring_and_greeks/scoring_alpha_research/part2_track_scaling_matrix.md) | Full cross-product matrix (`104` configs): Baseline + **every Part 1 experiment run separately** × (`Fixed` vs. `Regressed Dynamic` per family) × (`Linear` vs. `Assumed-Delta`), verified across `Nov 16+` (Pre/Post split, `23` tracks) | Part 2 — Phase 2.2 |
| [`part2_greeks_contrast_nov30_dec02.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/cycle1_scoring_and_greeks/scoring_alpha_research/part2_greeks_contrast_nov30_dec02.md) | Exact Greeks subset (`Nov 30 – Dec 02`, `260` config runs) across **every** Group 1–4 configuration: `Linear` vs. `Assumed Delta` vs. `Actual Delta only` vs. `Actual Delta + Avg Gamma` (strike below & ITM-symmetric) | Part 2 — Phase 2.3 |
