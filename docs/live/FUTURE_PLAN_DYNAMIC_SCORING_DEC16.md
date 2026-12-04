# Full-Month Dynamic Scoring & Adaptive Filter Study Plan (`Target Date: 2026-12-16`)

> **Status**: **SCHEDULED RESEARCH BLUEPRINT (Run Once Full-Month `Nov 16 – Dec 16` Data Is Recorded)**  
> **Builds Directly On**:
> - Completed Audit & Greeks Baseline: [`SCORING_AND_GREEKS_SUMMARY.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/SCORING_AND_GREEKS_SUMMARY.md)
> - Near-Term Precision & Timing Manifest: [`EXPERIMENT_MANIFEST_PRECISION_AND_TIMING.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/EXPERIMENT_MANIFEST_PRECISION_AND_TIMING.md)
> - Root Artifact Directory: `data/experiments/dec16_dynamic_scoring/` *(reports in `docs/live/dec16_dynamic_scoring/`)*

---

## 1. Why Wait for `2026-12-16` — And Why Static Filters Hit a Ceiling Today

Our November–early December dataset exposed a fundamental **Regime Parity Dilemma** that **cannot** be solved cleanly with static fixed thresholds:

1. **The Static Filter Trade-Off We Just Observed**:
   - **`ER_RV25`** (`Effort_Res` + static `rVOL >= 2.5`) improved **both** regimes simultaneously (`+₹2,030,519` Pre-Expiry, `+₹1,301,572` Post-Expiry Paper / `+₹734,283` Delayed), **but left `~₹840,000` of Post Paper & `~₹803,000` of Post Delayed profit untouched** vs. `TP_RV25_ATR25`.
   - **`TP_RV25_ATR25`** (`Tandem_Prod` + static `rVOL >= 2.5` + `ATR >= 0.25%`) exploded Post-Expiry to **`+₹2,141,776` Paper (`6/6` green) / `+₹1,537,496` Delayed**, **but harmed Pre-Expiry** (`+₹1,414,889` vs `+₹2,083,120` unpruned / `+₹1,987,056` Baseline `E10`).
   - Adding `day_pos >= 0.85` pushed Post fee drag down to `45.4%–50.2%` (`80%–85%` Delayed retention), yet cut Pre-Expiry by more than half because cheap `< 7 DTE` options profit enormously from **mid-range VWAP reclaims (`day_pos 0.45–0.75`)** and **moderate-ATR (`0.18%–0.24%`)** names.

2. **What Having a Full Month on `2026-12-16` Unlocks Statistical Power For**:
   - **`~22` Full Option Depth Sessions (`Nov 16 – Dec 16`)**: Covers an entire expiry cycle cleanly across **three distinct DTE convexity bands** instead of just two (`High-DTE > 18`, `Mid-DTE 8–17`, and `Low-DTE <= 7`), plus a **second independent Pre-Expiry / rollover week** so we never confuse *cycle DTE effects* with *one lucky trend week*.
   - **`~13` Consecutive Live Option Greeks Sessions (`Nov 30 – Dec 16`)**: Upstox Live Greeks (`delta, gamma, theta, iv, oi`) started `Nov 30`. Having `13+` sessions lets us replace equity-only proxies (`ATR%`) with **true causal option economics** (`Delta * ExpectedMove + 0.5 * Gamma * ExpectedMove^2` vs `Spread + Statutory Fees + Theta`), plus fit genuine rolling/walk-forward **Meta-Scorers** with a **strictly blind out-of-sample holdout week (`Dec 09 – Dec 16`)**.

---

## 2. Core Hypothesis: Replace Fixed Walls With a 3-Layer Causal Dynamic Architecture

Instead of picking *one* static cutoff (`rVOL >= 2.5` vs `ATR >= 0.25%` vs `day_pos >= 0.85`) and forcing every stock, market hour, DTE cycle, and track to obey it, test **three orthogonal dynamic adaptation mechanisms** (each isolated and benchmarked against our static champions):

### Pillar A — Smooth Continuous DTE & Cost-Economics Interpolation (`DYN-1`)
*Replaces rigid static thresholds with causal real-time trade affordability.*

1. **Continuous DTE Selectivity Schedule (`DTE ∈ [1, 30]`)**:
   Define normalized cycle stiffness $w_{\text{dte}} = \text{clip}\left(\frac{\text{DTE} - 5}{20},\; 0,\; 1\right)$ (purely known from calendar at `09:15`):
   - When `DTE = 28` ($w_{\text{dte}} = 1.0$, Post-Expiry `26DEC` contracts): smoothly tightens toward **`Tandem_Prod` + `rVOL >= 2.5` + `ATR >= 0.25%` (+ `day_pos >= 0.70–0.85`)** to prevent fee churn.
   - As `DTE` tightens toward `3–7` ($w_{\text{dte}} \to 0.0$, Pre-Expiry): smoothly relaxes toward **`Effort_Res` + `rVOL >= 2.25` + `ATR >= 0.16%` + `day_pos >= 0.35`** so high-gamma setups in mid-day pullbacks stay active.
   - Smooth threshold formulas tested cleanly:
     $$\text{ATR}_{\min}(\text{DTE}) = 0.16\% + 0.09\% \cdot w_{\text{dte}}, \qquad \text{day\_pos}_{\min}(\text{DTE}) = 0.35 + 0.45 \cdot w_{\text{dte}}$$
2. **Real-Time Edge-to-Cost Ratio (`ECR`) Gate (Live Greeks & Spread Aware)**:
   Using causal spot expectation $\widehat{\Delta S}$ (either `0.85 * ATR` or our Part 2 Ridge/HGBR $\hat{Y}_{\text{mfe}}$) and causal option contract quotes (`bid, ask, delta, gamma_itm_avg, theta`):
   $$\widehat{\text{OptMove}}_{\text{exp}} = |\Delta| \cdot \widehat{\Delta S} + \frac{1}{2} \Gamma_{\text{itm}} (\widehat{\Delta S})^2 - \theta_{\text{30m}}, \qquad \widehat{\text{Cost}} = P_{\text{ask}} \cdot (\text{spread\_pct} + 0.0024)$$
   Admit signal only when $\text{ECR} = \frac{\widehat{\text{OptMove}}_{\text{exp}}}{\widehat{\text{Cost}}} \ge \theta_{\text{ECR}}$.
   - **Why this is cleaner than static `ATR >= 0.25%`**: When an option contract is tightly quoted (`0.6%` spread) on a high-delta ITM/ATM strike during `3 DTE`, even a `0.19% ATR` move passes $\text{ECR}$ easily; when a sluggish `28 DTE` option has a `1.8%` spread + `0.24%` round-trip fee wall, `ECR` rejects marginal stocks automatically!

---

### Pillar B — Causal Intraday Market Regime Classifier (`DYN-2`: `Trend / Balanced / Chop`)
*Adapts filter strictness live during the trading day using zero-lookahead 215-stock breadth & signal-flow telemetry.*

Every 5 minutes (updated seamlessly from existing `CandleManager` SHM & `ScoringEngine` buffers — zero external index dependency):
1. **Causal Intraday Regime State Vector at $t_0$**:
   - **Cross-Sectional Directional Breadth (`|pct_above_vwap - 0.50|`)**: High when institutions drive broad directional trend (`Nov 18–20`, `Dec 01`); near `0.0` with high two-way reversals during chop (`Nov 23`, `Dec 02`).
   - **Active Universe Volatility Expansion (`median ATR% / 5-day baseline`)**: Detects dead low-range mornings vs expansion days.
   - **Rolling 15-Minute Flip & Failure Rate (`trailing_flip_ratio`, `signal_burst_density`)**: On choppy reversal days like `Dec 02`, stocks repeatedly trigger bull-then-bear flips (`is_flip = 1`) and `15m` invalidations spike early.
2. **Dynamic Regime Switching Policy (Contrasted vs Static Controls)**:
   - **`TREND_EXPANSION` Mode**: Enables **`Tandem_Prod` speed** + selective **`_has_recent_pole` lock release (`EXP-B1`)** under `flow_share >= 0.60, rVOL >= 2.5, ATR >= 0.25%` — harvesting runaway trend days aggressively.
   - **`BALANCED` Mode**: Defaults to **`Effort_Res` + `rVOL >= 2.5` + moderate `ECR`**.
   - **`CHOP_DEFENSE` Mode**: Tightens **`CLV >= 0.75`** (`E10` candle-close purity), bans direction reversals (`is_flip == 0`), requires **`day_pos >= 0.85`** + **`rVOL >= 3.0`**, and shifts capital/risk budget toward `EXP-C2` VWAP exhaustion fades (`Dec 02` protection!).

---

### Pillar C — Continuous Conviction Meta-Scorer & Per-Track Signal Routing (`DYN-3`)
*Ends the "one signal stream feeds all 23 tracks identically" assumption.*

1. **Unified Feature Vector at Entry $t_0$ (`S_meta`)**:
   Instead of hard binary `AND` gates that throw away sharp borderline setups, feed a compact, regularized **Causal Meta-Model** (`Logistic Regression` / `Calibrated GBDT` / `Ridge Utility Score`) trained **walk-forward on prior sessions (`< d`)**:
   - **Inputs**: `log(rVOL)`, `atr_pct`, `day_pos`, `flow_share`, `S_impulse (Tandem_Prod)`, `Effort_Res`, `CLV`, `is_flag`, `pole_height_pct`, `contr_bars`, `vwap_dist_atr`, `avwap_dist_atr`, `is_flip`, `seq`, `elapsed_sec`, `DTE`, `option_spread_pct`, **`live_ECR`**, and **`intraday_regime_state`**.
   - **Target**: Probability × Expected Risk-Adjusted Net Return $P(\text{ATM Option Net} > 0 \mid t_0) \cdot \mathbb{E}[\text{Net PnL}_\%]$.
2. **Track-Specific Routing & Threshold Calibration**:
   Our `AccuScore` matrix proved tracks fail and thrive for totally different microstructure reasons:
   - **`opening_thrust_convex_ATM` / `_runner_ATM` (`39–45%` WR)**: Prioritize **speed** (`Tandem_Prod` conviction, lower latency `< +120s`) + morning ORB coil boost (`EXP-C1`).
   - **`structural_convexity_runner_ATM` & `trend_pullback_runner_ATM`**: Prioritize **clean directional tick flow (`Effort_Res`) + `is_flip == 0`** (`+6/6` green days previously).
   - **`fast_momentum_OTM` / OTM Sleeves**: Require strictly **high `DTE`-normalized `ECR` & `ATR% >= 0.25%`**, because our audit proved `fast_momentum_OTM` jumps to `+₹114k` on clean gated flow yet bleeds `-₹7.3k` avg when fed unfiltered churn!
   - **`volatility_expansion_ATM`**: Pair exclusively with **`REG_HGBR` / `REG_QUANTILE`** expected-MFE targets (which lifted its win rate from `11.5% -> 21.9%`).

---

## 3. Experimental Matrix & Zero-Leakage Validation Protocol (`22+` Days)

### Chronological Walk-Forward Split (`Nov 16 – Dec 16`)
| Window | Dates | Est. Sessions | Strict Purpose |
|---|---|---:|---|
| **Block 1 (Pre-Expiry Cycle 1 + Discovery)** | `Nov 09 – Nov 23` | `6` Opt + `4` Spot | Historical base calibration for Meta-Scorer & DTE curve initialization (`Nov 25–Dec 08` walk-forward start) |
| **Block 2 (Post-Expiry & Early Dec + Live Greeks Begin)** | `Nov 25 – Dec 08` | `10` Opt (`7` Live Greeks) | Expanding & rolling walk-forward hyperparameter check & ablation across `DYN-1`, `DYN-2`, `DYN-3` |
| **Block 3 (BLIND HOLDOUT — Final Confirmation)** | **`Dec 09 – Dec 16`** | **`6` Opt (`6` Live Greeks)** | **Zero tuning allowed.** Freeze dynamic equations/meta weights daily (`fit < d`, predict `d`) and run pure OOS confirmation covering **Mid-to-Pre Expiry transition of Dec series**. |

### Regression Window & Selective Target Horizon Ablation (`Monthly vs. Rolling Weekly`)
With `~22` option sessions by `Dec 16`, we can test whether slow full-month pools beat fast regime-adapting trailing windows across both `FIXED`, `REG_SELECTIVE`, and full `REG` exits (with `option_convexity_scaling` cleanly disabled under all Delta/Gamma `G1–G4` modes):
- **`WIN_EXPANDING_MONTH`** (`All prior days < d`, growing up to `~22` sessions): Maximum sample size (`~10k–15k` rows) for fitting deep interactions (`REG_HGBR`) and stable baseline weights, at the risk of overweighting mid-Nov pre-expiry characteristics during slower Dec sessions.
- **`WIN_ROLLING_WEEKLY_5D` / `WIN_ROLLING_7D`** (`Strictly trailing 5 or 7 sessions < d`): Fast regime adaptation (`~2,000–4,000` recent rows) so targets, `q80` stop-losses, and Meta-Scorer thresholds track current India VIX, expiry DTE, and December liquidity shifts immediately (`REG_RIDGE` & `Quantile` regularized to prevent small-sample noise).
- **`WIN_EXP_DECAY_HALFLIFE_7D`**: Expanding history weighted with exponential half-life `7` trading days — testing the smooth Pareto compromise between variance reduction (monthly) and regime agility (weekly).

### Mandatory Benchmark Ladder (Must Beat Static Champions Across *Every* Regime)
| Config Group | Exact Definition | Success Criterion |
|---|---|---|
| `STATIC_E10` | `ScoringEngine 3.1` Baseline | Reference control |
| `STATIC_ER_RV25` | `Effort_Res` + static `rVOL >= 2.5` *(Current best static Pre+Post balance)* | Must beat in **Post** (`+₹734k D` baseline) AND stay `>=` in **Pre** |
| `STATIC_TP_RV25_ATR25` | `Tandem_Prod` + static `rVOL >= 2.5, ATR >= 0.25%` *(Current #1 Post Paper)* | Must approach/beat in **Post (`>= +₹2.1M P`)** WITHOUT suffering Pre-Expiry drawdown (`>= +₹2.0M P`) |
| `DYN_1_DTE_ECR` | Continuous DTE interpolation + Option Edge-to-Cost Ratio (`ECR`) | Wins **both** Pre & Post cleanly (`>= 5/6` green P & D per regime) |
| `DYN_2_REGIME_SWITCH` | `DYN_1` + Causal Intraday Regime (`Trend / Balanced / Chop`) + Pole Unlock | Cuts `Dec 02`-style choppy bleed (`MaxDD` reduction `>= 25%`) |
| `DYN_3_TRACK_ROUTED_META` | Walk-forward Meta-Scorer + Per-Track Routing (`ALL_23` vs `ACCUSCORE_CORE_8`) + `REG_SELECTIVE / FULL` + `Live Greeks G4` across **5 Capital Tiers (`₹50k–₹250k`)** | #1 overall `AccuScore` & `ROIC%` across budgets, `Fee% <= 50%` Post, `Delayed Retention >= 75%` |

---

## 4. Pre-Work Checklist Before `2026-12-16` Run

- [ ] **Daily Incremental Cache (`scripts/research_scoring_greeks/stage1b_extract.py`)**: Keep running Stage `1B` single-day cache extraction after each market close (`Dec 04 – Dec 16`) so all `~22` compact `day_<date>.pkl` & `equity` feature rows are ready immediately on `Dec 16` without re-reading `22 × 1.7 GB` raw option parquets (`~37 GB`) in one sitting.
- [ ] **Check `Nifty 50` & `VIX` Spot Coverage (`IMPROVEMENTS.md Part 1 #7`)**: Confirm `NSE_INDEX:Nifty 50` is recorded inside `equity_ticks.parquet` for Dec sessions so index trend/VIX joins seamlessly with synthetic F&O breadth in `DYN-2`.
- [ ] **Execute Delayed Signal-vs-Fill Target Parity Fix (`IMPROVEMENTS.md Part 1 #8`)**: Test whether keeping Delayed `target_price` signal-anchored + `stop_loss` fill-anchored (plus stale-chase guard) alters `DYN-1/2/3` Delayed retention cleanly on `Dec 16`.
- [ ] **Keep Resource Ceilings Safe**: Evaluate `22` days strictly via 1-day-at-a-time compact bundles (`max_workers <= 4`, `gc.collect()` per worker batch) so host memory remains comfortably under `~7 GiB` / `16 GiB`.
