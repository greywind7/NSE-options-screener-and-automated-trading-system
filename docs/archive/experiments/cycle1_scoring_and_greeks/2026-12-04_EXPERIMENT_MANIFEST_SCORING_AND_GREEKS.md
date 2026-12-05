# [ARCHIVED] Experiment Manifest: Independent Scoring Audit, Volume/VWAP Tandem & Parametric Greeks Scaling

> **ARCHIVE STATUS**: Retired on `2026-12-04` after all Stage `1A–2.3` runs (`13` Part 1B streams, `104` Groups 1–4 configs, `260` Group 5 Greeks configs) completed cleanly.  
> **Superseded By**: [`EXPERIMENT_MANIFEST_PRECISION_AND_TIMING.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/EXPERIMENT_MANIFEST_PRECISION_AND_TIMING.md)  
> **Final Results**: [`SCORING_AND_GREEKS_SUMMARY.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/cycle1_scoring_and_greeks/2026-12-04_SCORING_AND_GREEKS_SUMMARY.md)  
> **Raw Data / JSON / Model Artifacts**: [`data/experiments/scoring_alpha_research/`](file:///Users/yorha/Documents/Trading%20Stuff/data/experiments/scoring_alpha_research) *(never place experiment JSONs under `docs/`)*  
> **Cost & Baseline References**: Canonical statutory charges in [`core/common/charges.py`](file:///Users/yorha/Documents/Trading%20Stuff/core/common/charges.py), Scoring Engine 3.1 (`E10_W3_CAP3`) in [`SCORING_ENGINE_3_1.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/sys/SCORING_ENGINE_3_1.md), historical false-positive baseline in [`SCORING_FALSE_POSITIVE_ANALYSIS.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/SCORING_FALSE_POSITIVE_ANALYSIS.md), and retired track legacy findings in [`EXPERIMENT_45_51_LEGACY_SUMMARY.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/EXPERIMENT_45_51_LEGACY_SUMMARY.md).

---

## 1. Datasets & Ground-Truth Availability Audit

| Scope | Dates Covered | Sessions | Primary Parquet / Baseline Artifacts | Notes & Boundaries |
|---|---|---:|---|---|
| **Spot Signal Analysis (`Part 1A`, Regression Train)** | `2026-11-09`, `11-11`..`11-13`, `11-16`..`11-20`, `11-23`, `11-25`..`11-27`, `11-30`, `12-01` *(+ `12-02` once collated)* | `15–16` | `recordings/<date>/equity_ticks.parquet` + `data/index/index_YYYYMMDD.json` | `1.6M–3.7M` equity ticks/session; schema verified `{token, symbol, ltp, volume, bid, ask, bid_qty, ask_qty, exchange_timestamp, received_timestamp}`. Note `volume` is cumulative day volume (`delta_vol` yields exact causal intraday VWAP). |
| **Options Verification (`Part 1B`, `Part 2.2`)** | **Pre-Expiry**: `2026-11-16`..`11-23` (`6`d)<br>**Post-Expiry**: `2026-11-25`..`12-01` (`5`d) *(+ `12-02` once collated)* | `11–12` | `recordings/<date>/option_depth.parquet` + dated manifests | Excludes `Nov 09–13` (`11-11`/`11-13` only recorded `~333k–339k` sparse option rows). `Nov 16+` contains full `5.0M–14.2M` rows/session across option chains. |
| **Live Option Greeks Contrast (`Part 2.3`)** | `2026-11-30`, `2026-12-01`, `2026-12-02` | `3` | `option_depth.parquet` (`oi, iv, delta, theta, gamma, vega, rho`) | Verified non-null & non-zero starting **`2026-11-30`** (`12.3M`, `14.2M`, `12.9M` rows). `Nov 30–Dec 02` all fall inside Post-Expiry `26DEC` contracts. |

> [!NOTE]
> **`paper_delayed` Execution Audit Completed (`2026-12-02`)**: Checked [`BaseTrack.on_order_result()`](file:///Users/yorha/Documents/Trading%20Stuff/common/tracks/base_track.py#L622-L643), [`FastMomentumTrack.evaluate_exit_rules()`](file:///Users/yorha/Documents/Trading%20Stuff/common/tracks/fast_momentum.py#L64), and [`ColumnarSimEngine._run_direct_option_simulation()`](file:///Users/yorha/Documents/Trading%20Stuff/simulation/columnar_sim_engine.py#L1294-L1295). **Confirmed NOT anchored separately**: currently **both** `target_price` and `stop_loss` are overwritten off the delayed `fill_price`. Added to [`IMPROVEMENTS.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/IMPROVEMENTS.md) (`Part 1 #8`) with signal-anchored target + fill-anchored SL + stale-chase guard requirements.

---

## 2. Prompt Critique & Methodological Safeguards

### What Strongly Hits the Mark
1. **Evaluating Scoring Independently First (`Part 1`)**: Our previous 51-track suite conflated signal quality with downstream option-selection, spread gates, and fixed exit tracks. Auditing alerts directly on forward spot tick paths and causal option lead-lag isolates *where alpha is actually born vs. leaked*.
2. **Expanding False Positives Beyond Price Alone**: Distinguishing *directional failures* from *low-volume follow-through stalls* is vital because statutory charges (`0.23% × sell_value + ₹40` + `18% GST`) plus bid-ask spread turn low-volume breakouts negative even when spot never reverses hard.
3. **Volume + Price in Tandem (VWAP / AVWAP / Effort×Result)**: Replacing or relaxing hard orthogonal boolean gates (`close >= req_trig AND curr_rov >= 2*avg_rov AND clv >= 0.75`) with continuous joint price×volume features avoids rejecting explosive high-rVOL moves that miss one arbitrary threshold by 1–2%, while optional post-gates separate raw signal lift from liquidity protection.
4. **Dynamic Regressed Exits + Greeks Scaling (`Part 2`)**: Replaces arbitrary static percentages (`15%`, `25%`, `1800s`) that fail across 1-DTE vs. 30-DTE regimes, and uses `BaseTrack.on_opportunity(..., target_pct_override=..., sl_pct_override=...)` directly.

### Critical Methodological Adjustments Built Into This Manifest
1. **Operationalizing False Negatives Without Hindsight Bias**:
   - **FN-A (Near-Miss Gate Rejection Audit)**: Audit every candidate bar during tick replay that passed structure (or broke 3–5 bar high/low / valid pole) and failed **only 1–2 gates** (`min_pole_pct`, `curr_rov >= 2.0*avg_contr_rov`, `has_recent_pole` lock, `clv >= 0.75`, `elapsed >= 15s`, `pure_3bar_expansion_pct`, `max_alerts_per_symbol = 3`), checking which missed setups delivered clean continuation (`MFE_30m >= max(0.8%, 2.0*ATR)`, `MAE_30m < 0.4%`, forward `rVOL >= 1.5x`).
   - **FN-B (Unconditioned Impulse Mover Catalog)**: Scan all `215` stocks across valid continuous bars (`09:30–15:00`) for large realized trend impulses (`MFE >= max(1.0%, 2.5*ATR)` with initial drawdown `< 0.4%` & `rVOL >= 1.5x`) and record exact lead/lag offset of any `ScoringEngine` trigger (`missed`, `late > 1 bar`, `on-time`, `early`).
2. **Breakout Open vs. Remaining Move Correction**:
   - Because breakouts fire mid-candle (at `trigger_price >= breakout_open` for Bull, `<=` for Bear), using full move from `breakout_open` directly as `target_pct` would double-count gains already realized between candle open and trigger! Regressions therefore predict **remaining favorable spot excursion from entry** (`E[MFE_spot] = max(0, predicted_peak_from_open - realized_bar_move)` and direct `E[MFE_spot | entry]`), alongside **quantile/percentile MAE** rather than mean MAE.
3. **Use 75th/80th-Percentile MAE of Winners (`1.5× Median` / `q80`) for Stop-Loss**:
   - Raw average winner MAE is skewed near zero, so `1.0× mean MAE` clips normal noise on winning trades. Fitting **Quantile (`q50` × `1.5` and `q80`) MAE** on confirmed winning paths preserves legitimate follow-through before scaling to option spread floors.
4. **Spot-to-Option Lead-Lag Test Before Assuming Delay**:
   - Empirically measure option `bid`, `ask`, and `mid` response at `Δt ∈ {0ms, +250ms, +500ms, +1s, +2s, +5s, +15s, +30s, +60s}` post-alert on `Nov 16+` to verify whether options truly lag `ScoringEngine3` (Paper edge) or reprice/widen inside `200–500ms` (Delayed penalty).
5. **Strike Symmetry Verification on Averaged Neighbor Gamma (`Part 2.3`)**:
   - For **CE (`BULL`)**, spot rising `S -> S + ΔS` moves moneyness toward `K - step` (numerical strike below, deeper ITM). For **PE (`BEAR`)**, spot falling `S -> S - ΔS` moves moneyness toward `K + step` (numerical strike above, deeper ITM), whereas `K - step` for PE moves OTM!
   - To honor the request literally *and* verify Put-Call symmetry, `Part 2.3` explicitly contrasts **Both**:
     - `GAMMA_AVG_BELOW`: $\Gamma_{\text{eff}} = \frac{1}{2}\big(\Gamma(K) + \Gamma(K - \text{step})\big)$ (exact numerical strike below).
     - `GAMMA_AVG_ITM_DIR`: $\Gamma_{\text{eff}} = \frac{1}{2}\big(\Gamma(K) + \Gamma(K_{\text{next\_ITM}})\big)$ (`K - step` for CE, `K + step` for PE).
   - Option target projection uses Taylor expansion $\Delta P_{\text{target}} = |\Delta| \cdot \Delta S + \frac{1}{2} \Gamma_{\text{eff}} (\Delta S)^2$ (with theta drag tested optionally), and SL uses linear $|\Delta| \cdot \Delta S_{\text{dd}}$ (or bounded Taylor) floored above spread noise.
6. **Strict Walk-Forward Validation (Zero In-Sample Leakage)**:
   - Spot regressions & FP/FN threshold discovery never evaluate on the exact days they are fitted on: use **Expanding Date Walk-Forward CV** across `Nov 09 – Dec 02` (train on days `< d`, predict strictly out-of-sample on day `d`, minimum `4` prior sessions for training, guaranteeing clean OOS predictions for all `Nov 16+` option simulations!).
7. **Full Exhaustive Coverage (`No Winner-Only Shortlisting` & Full `23`-Track Replay)**:
   - **Zero Part 1 drop-offs before Part 2**: Every single scoring experiment executed in Stage `1B` (`NoGate`, `Gated`, Timing, Volume×Price Tandem, VWAP, AVWAP, Effort×Result, and Data-Tuned) advances **individually and separately** through **all** Part 2 groups (`Groups 3, 4, and 5`), alongside Baseline `P1_BASE_E10` (`Groups 1, 2, and 5`).
   - All experiments evaluate cleanly across the full active `23`-track ensemble using pre-sliced contiguous option-token NumPy arrays (`~50–120 MB`/day) so no track archetype or Part 1 hypothesis is truncated.

---

## 3. Detailed Experiment Catalog

### Part 1 — Independent Scoring Audit, Lead-Lag & Volume/VWAP Tandem

#### Stage 1A: Diagnostic Audit (`Nov 09 – Dec 02` Equity, `Nov 16+` Options)
| Study ID | Analysis Objective | Key Metrics & Slicing Dimensions | Output Artifact |
|---|---|---|---|
| `S1A-ACC` | **True Precision, Multi-Flavor FP & Gate Attribution** | Directional hit (`+0.5%/-0.3%`, `+1.0×ATR/-0.75×ATR`), Volume-confirmed hit (fwd 1–2 bar `rVOL >= 1.5x`), Stall FP (`|move| < 0.25%` + low fwd rVOL), Structural invalidation (`INV_15m`), sliced by Archetype, `ATR%`, `rVOL`, `CLV`, `bar_elapsed`, `VWAP dist`, `pole_height`, `contr_bars`, `retrace%`, `time_of_day`, `seq/flip` | `data/experiments/scoring_alpha_research/part1_audit_events.parquet` |
| `S1A-FN` | **False Negative Discovery (`FN-A` Near-Miss + `FN-B` Mover Catalog)** | Gate-by-gate drop tally on high-move/high-volume events (`CLV`, `RoV`, `pole_height`, `recent_pole_lock`, `3bar_exp`, `elapsed`, `cap3`) + timing offset distribution (`missed` vs `late > 1 bar` vs `on-time`) | `docs/archive/experiments/cycle1_scoring_and_greeks/scoring_alpha_research/part1_scoring_audit.md` |
| `S1A-TIME` | **Move Lifecycle, Early/Late Timing & FP Invalidation Cutoff** | Distribution of `t_to_breakout_start`, `t_to_MFE`, pre-breakout `MAE` before trend expansion (`drawdown before breakout`), and survival curve $P(\text{eventual winner} \mid \text{elapsed } \tau \text{ without move})$ to identify empirically optimal FP cutoff $\tau_{\text{FP}}$ | `part1_scoring_audit.md` |
| `S1A-LAG` | **Spot-to-Option Ask/Bid Lead-Lag (`Nov 16+`)** | Event-study aligned at spot trigger `t0`: cumulative spot move vs option `ask` move, `bid` move, spread expansion, and realizable fill slippage at `+0ms, +250ms, +500ms, +1s, +2s, +5s, +15s, +30s, +60s`, contrasting Pre-Expiry vs Post-Expiry | `part1_scoring_audit.md` |

#### Stage 1B: Hypothesis Test A — Optimal Detection & Volume/VWAP Tandem (`Nov 16+` Sim Confirmation)
Every hypothesis runs on Stage 1A audit diagnostics (`Nov 09+`) and is confirmed in [`ColumnarSimEngine`](file:///Users/yorha/Documents/Trading%20Stuff/simulation/columnar_sim_engine.py) (`Nov 16 – Dec 02`, canonical statutory charges, Paper & Paper-Delayed, Pre vs. Post-Expiry split). Each scoring variant gets its own explicit ID so **all `13` scoring variants** carry forward individually into Part 2:

| Exp ID | Family | Hypothesis Definition | Post-Gate Variant |
|---|---|---|---|
| `P1_BASE_E10` | Control | Production `ScoringEngine 3.1` (`E10_W3_CAP3`: `15s`, `Flag25`, `3Bar0.45`, `ATR/Spread 2.0x`, `Cap3`) | Standard E10 gates *(Baseline)* |
| `P1_BASE_H0` | Control | Unfiltered `H0_BASELINE` reference (`0s`, `raw_ols`, no cap, no ATR/spread gate) | Unfiltered control |
| `P1_FLAG_EARLY_RAW` | Timing | Earlier Flag trigger on confirmed 5m compression (`CLV >= 0.55`, `elapsed >= 5s` once `c.close >= pole_zone` & thrust confirms) | `NoGate` (spread `3%` only) |
| `P1_FLAG_EARLY_GATED` | Timing | Same `P1_FLAG_EARLY` scoring | `+ATR/Spread 2.0x + Cap3` |
| `P1_TANDEM_PROD_RAW` | Vol×Price | Joint Volume×Price Impulse Score replacing binary thrust/RoV thresholds: $S_{\text{imp}} = \text{clip}(\frac{\text{curr\_rov}}{\text{base\_rov}}, 0, 5) \times \frac{\Delta S_{\text{bar}}}{\text{ATR}} \times \text{CLV} \ge \theta$ | `NoGate` (spread `3%` only) |
| `P1_TANDEM_PROD_GATED` | Vol×Price | Same `P1_TANDEM_PROD` scoring | `+ATR/Spread 2.0x + Cap3` |
| `P1_VWAP_ALIGN_RAW` | VWAP Tandem | Joint breakout + causal **Intraday VWAP** directional alignment, slope & non-exhausted z-band | `NoGate` (spread `3%` only) |
| `P1_VWAP_ALIGN_GATED` | VWAP Tandem | Same `P1_VWAP_ALIGN` scoring | `+ATR/Spread 2.0x + Cap3` |
| `P1_AVWAP_FLAG_RAW` | Anchored VWAP | Replace/blend Flag OLS contraction trendline with **Pole-Anchored VWAP (AVWAP)** trigger | `NoGate` (spread `3%` only) |
| `P1_AVWAP_FLAG_GATED` | Anchored VWAP | Same `P1_AVWAP_FLAG` scoring | `+ATR/Spread 2.0x + Cap3` |
| `P1_EFFORT_RES_RAW` | Vol Flow | Signed tick/bar **Volume Effort-vs-Result** displacement-weighted volume pressure vs contraction absorption | `NoGate` (spread `3%` only) |
| `P1_EFFORT_RES_GATED` | Vol Flow | Same `P1_EFFORT_RES` scoring | `+ATR/Spread 2.0x + Cap3` |
| `P1_DATA_TUNED_GATED` | Data-Driven | Stage `1A` OOS ROC/Precision-Recall calibrated thresholds + empirical FP early time-stop | `+ATR/Spread 2.0x + Cap3` |

> **Exhaustive Advancement Invariant (No Shortlisting)**: **Every** Stage `1B` scoring configuration (`12` non-baseline experiments + `P1_BASE_E10` baseline = `13` total scoring streams) advances **separately and unconditionally** into **all** Part 2 groups (`Groups 1–5`).

---

### Part 2 — Parametric Expected-Move Regressions & Greeks-Based Scaling

#### Phase 2.1: Per-Experiment Causal Feature Engineering & Regression Benchmarking (Walk-Forward OOS)
- **Targets Predicted Separately per Scoring Stream $S \in \{\text{Baseline}, \text{All } 12 \text{ Stage 1B Experiments}\}$** at signal time $t_0$ (horizon $H = 30\text{ min}$, all ATR/pct normalized):
  1. $Y_{\text{mfe}}$: Remaining favorable spot move `(peak_spot_30m - trigger_price) / trigger_price` (contrasted against `breakout_open` formulation minus realized open-to-trigger).
  2. $Y_{\text{mae\_win}}$: Adverse spot excursion before peak on legit/winning alerts (`q50 × 1.5` and `q80` downside risk, floored against noise).
  3. $Y_{\text{time}}$: Expected elapsed seconds to peak / move completion (`timeout_dyn`).
- **Strictly Causal Features at $t_0$**: `spot_price`, `minutes_from_open` (piecewise/harmonic time-of-day), `atr_pct`, `rvol`, `rov_ratio`, `clv`, `bar_body_pct`, `open_to_trigger_pct`, `vwap_dist_atr`, `intraday_range_consumed`, `same_day_seq`, `same_day_flip`, `archetype` (`FLAG` vs `PURE`), and Flag-conditional features (`pole_height_pct`, `pole_bars`, `pole_vol_mult`, `contraction_bars`, `contr_retrace_pct`, `contr_range_atr`).
- **Regression Families Tested Separately for Each Scoring Experiment (Expanding Daily Walk-Forward CV across `Nov 09 – Dec 02`)**:
  - `REG_RIDGE`: Standardized Ridge Regression (log / positive-clipped MFE & MAE) — closed-form linear equation.
  - `REG_QUANTILE`: Quantile Regression (`L1` / pinball loss at $q_{0.50}$ for target MFE & $q_{0.75}/q_{0.80}$ for winner MAE SL cushion).
  - `REG_HGBR`: Regularized shallow `HistGradientBoostingRegressor` (`max_depth=3`) to test nonlinear interactions (time-of-day × ATR × pole height) vs linear equations.

#### Phase 2.2: Exhaustive Parametric & Scaling Matrix (`Nov 16 – Dec 02`, Pre vs Post Split)
Every scoring experiment from Stage `1B` is evaluated **separately** across `Groups 1–4` over the full `23`-track ensemble:

| Matrix Group | Scoring Scope Covered | Exit Parameterization | Option Translation Scaling (Run Separately) |
|---|---|---|---|
| **Group 1** | **Baseline** (`P1_BASE_E10`) | Fixed Track Defaults (`config/tracks/*.json`) | Linear Convexity (`option_convexity_scaling`) |
| **Group 2** | **Baseline** (`P1_BASE_E10`) | Dynamic Regressed ($\hat{Y}_{\text{mfe}}, \hat{Y}_{\text{mae}}, \hat{Y}_{\text{time}}$) per regression family | **2A**: Linear Convexity Scaling<br>**2B**: Assumed Delta ($\hat{\Delta} \cdot \Delta S / \text{ask}$, **no Gamma**) |
| **Group 3** | **Every** non-baseline Part 1 config (`P1_BASE_H0` + all `11` Stage `1B` variants = `12` configs, run separately) | Fixed Track Defaults (`config/tracks/*.json`) | **3A**: Linear Convexity Scaling<br>**3B**: Assumed Delta (**no Gamma**) |
| **Group 4** | **Every** non-baseline Part 1 config (`P1_BASE_H0` + all `11` Stage `1B` variants = `12` configs, run separately) | Dynamic Regressed ($\hat{Y}_{\text{mfe}}, \hat{Y}_{\text{mae}}, \hat{Y}_{\text{time}}$) fitted **specifically per experiment & regression family** | **4A**: Linear Convexity Scaling<br>**4B**: Assumed Delta (**no Gamma**) |

#### Phase 2.3: Actual Greeks Contrast Subset (`Nov 30 – Dec 02`, `3` Sessions with Live `delta, gamma, theta, iv`)
**Group 5** runs **every configuration from Groups `1–4`** (`Baseline` + **all** Stage `1B` experiments, **both** Fixed Track Defaults `Group 1/3` and Dynamic Regressed Parameters `Group 2/4`) on the `Nov 30 – Dec 02` live-Greeks sessions, contrasting all five scaling modes side by side:

| Greeks Mode | Option Target Translation ($\Delta P_{\text{tgt}}$) | Option SL Translation ($\Delta P_{\text{sl}}$) | Purpose |
|---|---|---|---|
| `G0_LINEAR` | Fixed / Regressed target × `compute_convexity_scale()` | Existing floor + linear convexity | Production baseline on `Nov 30–Dec 02` |
| `G1_ASSUMED_DELTA` | $\hat{\Delta}_{\text{assumed}} \cdot \Delta S_{\text{mfe}}$ (no $\Gamma$) | $\max(\text{spread\_floor}, \hat{\Delta}_{\text{assumed}} \cdot \Delta S_{\text{mae}})$ | Exact contrast baseline against live Greeks |
| `G2_ACTUAL_DELTA` | $|\Delta_{\text{live}}| \cdot \Delta S_{\text{mfe}}$ | $\max(\text{spread\_floor}, |\Delta_{\text{live}}| \cdot \Delta S_{\text{mae}})$ | Live Upstox v3 Delta only (first-order) |
| `G3_DELTA_GAMMA_BELOW` | $|\Delta_{\text{live}}| \cdot \Delta S + \frac{1}{2}\Gamma_{\text{below}} (\Delta S)^2$, where $\Gamma_{\text{below}} = \frac{\Gamma(K) + \Gamma(K - \text{step})}{2}$ | Spread floor + bounded linear/convex adverse move | Exact "contract gamma avg strike below" rule |
| `G4_DELTA_GAMMA_SYM` | $|\Delta_{\text{live}}| \cdot \Delta S + \frac{1}{2}\Gamma_{\text{itm}} (\Delta S)^2$, where $\Gamma_{\text{itm}} = \frac{\Gamma(K) + \Gamma(K_{\text{next\_ITM}})}{2}$ | Same + optional live $\theta$ holding-cost adjustment | Put-Call symmetry check (`K - step` CE / `K + step` PE) & theta awareness |

---

## 4. System Resource Budget & Code Architecture Plan

Host hardware verified: **`10` CPU cores / `16 GiB` RAM**. Because running Part 2 across **every** Part 1 experiment creates a large configuration matrix (`~13` scoring streams × `{Fixed, 3 Regression families}` × `{Linear, Assumed Delta}` on `Nov 16+`, plus `5` Greeks modes across **all** of them on `Nov 30–Dec 02`), pre-extraction and compact caching are mandatory to avoid crashing:

1. **Three-Stage Decoupled Cache Pipeline (`scripts/research_scoring_greeks/` — code strictly separated from Markdown/JSON reporters)**:
   - **Stage A (Sequential Single-Pass Feature & Bundle Extractor)**: Loads each date's `equity_ticks.parquet` once (`gc.collect()` after each date), evaluates all `13` scoring stream triggers + causal intraday VWAP + forward spot outcome windows (`1m, 3m, 5m, 10m, 15m, 30m`), and saves compact Parquet/NPZ bundles in `data/experiments/scoring_alpha_research/bundles/`. Peak RAM stays `< 2.5 GB`.
   - **Stage B (Per-Stream Vectorized Audit & Regression Training)**: Fits `REG_RIDGE`, `REG_QUANTILE`, and `REG_HGBR` per scoring stream in expanding daily walk-forward CV on tabular arrays (`~10–30 MB`), completing all streams in seconds.
   - **Stage C (Memory-Bounded Option Replay + Pre-Computed Exit Grid)**: Extracts **only** option tokens touched by the union of all `13` scoring streams (`~50–150 MB`/day instead of `1.7 GB`/day `option_depth.parquet`) into contiguous NumPy arrays (`bid, ask, ts` + `delta, gamma, theta` on `Nov 30+`). Checkpoint results per `(date, exp_id, group)` to disk (`data/experiments/scoring_alpha_research/`) so partial runs resume safely without rework, and cap worker processes strictly at **`max_workers = 2` (max `3` only when bundle `< 150 MB`)** with explicit `gc.collect()` so peak system RAM stays under `~6–7 GB`.
2. **Modular Code vs. Clean Reporting**:
   - Research modules (`audit_engine.py`, `tandem_signals.py`, `regressions.py`, `greeks_sim.py`, `run_suite.py`) write structured JSON/Parquet outputs strictly into [`data/experiments/scoring_alpha_research/`](file:///Users/yorha/Documents/Trading%20Stuff/data/experiments/scoring_alpha_research).
   - A dedicated lightweight reporter module builds Markdown deliverables under [`docs/archive/experiments/cycle1_scoring_and_greeks/scoring_alpha_research/`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/cycle1_scoring_and_greeks/scoring_alpha_research/README.md) and updates an executive summary under `docs/live/`.

---

## 5. Execution Checklist

- [x] **Step 0**: Verified `2026-12-02` recording completeness (`3.39M` equity ticks, `12.92M` option rows).
- [x] **Step 1 (`Part 1A`)**: Causal tick audit (`Nov 09 – Dec 02`), FP/FN discovery, move-lifecycle curves, & `Nov 16+` Spot→Option Lead-Lag study -> [`part1_scoring_audit.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/cycle1_scoring_and_greeks/scoring_alpha_research/part1_scoring_audit.md).
- [x] **Step 2 (`Part 1B`)**: All `13` scoring variants (Control + Timing + Volume/VWAP Tandem `Raw` & `Gated` + Data-Tuned) confirmed across Pre/Post Expiry (`Nov 16 – Dec 02`) -> [`part1_volume_vwap_ablation.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/cycle1_scoring_and_greeks/scoring_alpha_research/part1_volume_vwap_ablation.md).
- [x] **Step 3 (`Part 2.1`)**: Fitted & walk-forward validated `MFE / q80_MAE / Time` regressions (`REG_RIDGE`, `REG_QUANTILE`, `REG_HGBR`) separately for every scoring stream -> [`part2_regression_models.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/cycle1_scoring_and_greeks/scoring_alpha_research/part2_regression_models.md).
- [x] **Step 4 (`Part 2.2`)**: Executed Groups `1–4` full matrix (`104` configs across all `13` streams × Fixed & Regressed × `Linear` & `Assumed Delta`, Pre/Post Expiry) -> [`part2_track_scaling_matrix.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/cycle1_scoring_and_greeks/scoring_alpha_research/part2_track_scaling_matrix.md).
- [x] **Step 5 (`Part 2.3`)**: Executed `Group 5` Greeks contrast (`Nov 30 – Dec 02`, `260` total config evaluations across all `5` scaling modes) -> [`part2_greeks_contrast_nov30_dec02.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/cycle1_scoring_and_greeks/scoring_alpha_research/part2_greeks_contrast_nov30_dec02.md) & [`SCORING_AND_GREEKS_SUMMARY.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/cycle1_scoring_and_greeks/2026-12-04_SCORING_AND_GREEKS_SUMMARY.md).
