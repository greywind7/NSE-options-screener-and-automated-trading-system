# Scoring Audit, Volume/VWAP Tandem & Greeks-Scaled Exit Research — Report Index

> **Status**: Planned (`2026-12-02`) — Master specification lives in [`EXPERIMENT_MANIFEST_SCORING_AND_GREEKS.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/EXPERIMENT_MANIFEST_SCORING_AND_GREEKS.md).
> **Raw Data & Artifacts**: All JSON, CSV, Parquet, and regression model artifacts for this suite must be written strictly under [`data/experiments/scoring_alpha_research/`](file:///Users/yorha/Documents/Trading%20Stuff/data/experiments/scoring_alpha_research) (never under `docs/`).

---

## Planned Report Deliverables

| Report File | Scope | Linked Phase |
|---|---|---|
| `part1_scoring_audit.md` | Empirical precision/FP/FN audit (`Nov 09 – Dec 02`), move timelines, FP cutoff horizons, & tick-level Spot→Option lead-lag (`Nov 16+`) | Part 1 — Stage 1A |
| `part1_volume_vwap_ablation.md` | Hard-gate vs. Volume×Price tandem (Intraday VWAP, Pole-AVWAP, Effort×Result) ablation — No-Gate vs. Safety-Gate confirmation | Part 1 — Stage 1B |
| `part2_regression_models.md` | Per-experiment walk-forward regressions (Linear/Ridge, Quantile/LAD, Tree/Spline) predicting remaining `MFE`, `p80 MAE`, and time-to-peak across Baseline + every Part 1 scoring config | Part 2 — Phase 2.1 |
| `part2_track_scaling_matrix.md` | Full cross-product matrix: Baseline + **every Part 1 experiment run separately** × (`Fixed` vs. `Regressed Dynamic` per family) × (`Linear` vs. `Assumed-Delta`), verified across `Nov 16+` (Pre/Post split, `23` tracks) | Part 2 — Phase 2.2 |
| `part2_greeks_contrast_nov30_dec02.md` | Exact Greeks subset (`Nov 30 – Dec 02`) run across **every** Group 1–4 configuration: `Linear` vs. `Assumed Delta` vs. `Actual Delta only` vs. `Actual Delta + Avg Gamma` (strike below & ITM-symmetric) | Part 2 — Phase 2.3 |
