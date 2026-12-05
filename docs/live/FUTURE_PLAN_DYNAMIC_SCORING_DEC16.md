# Full-Month Dynamic Scoring & Adaptive Filter Study Plan (`Target Date: 2026-12-16`)

> **Status**: **SCHEDULED RESEARCH BLUEPRINT (Run Once Full-Month `Nov 16 – Dec 16` Data Is Recorded)**  
> **Builds Directly On**:
> - Completed Audit & Greeks Baseline: [`SCORING_AND_GREEKS_SUMMARY.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/cycle1_scoring_and_greeks/2026-12-04_SCORING_AND_GREEKS_SUMMARY.md)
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

### Pillar A — Physics-Derived Dynamic `ATR_min(Delta, Gamma, Cost)` Scaling & Cost Economics (`DYN-1`)
*Replaces arbitrary static/guessed `ATR%` floors with an exact analytical relation derived from option convexity.*

1. **Analytical Solution for Minimum Spot ATR Requirement (`ATR_min` from Option Greeks — Zero Guessing)**:
   Rather than guessing `0.18%` for Pre-Expiry and `0.25%` for Post-Expiry, derive the **exact minimum spot volatility** needed so a nominal `m`-ATR spot impulse ($\Delta S / S = m \cdot \text{ATR}_{\%}$, e.g. $m \in [1.0, 1.5]$ over a 5m–15m holding window) clears a required **Option Premium Return Hurdle $H_{\text{opt}}$** (bid-ask spread + `0.23%` statutory sell-side fees + ₹40 flat/trade + target safety buffer, typically $\approx 3.0\%–3.5\%$ option premium equivalent):
   - Expand relative option return $\Delta C / C$ using causal live contract price $C$, underlying spot $S$, and live/BS Greeks $(\Delta, \Gamma, \theta)$:
     $$\frac{\Delta C}{C} \approx \underbrace{\left(\frac{S \cdot |\Delta|}{C}\right)}_{\Omega\text{ (Option Leverage)}} \cdot (m \cdot \text{ATR}_{\%}) + \frac{1}{2} \underbrace{\left(\frac{S^2 \cdot \Gamma}{C}\right)}_{\Lambda_\Gamma\text{ (Normalized Gamma)}} \cdot (m \cdot \text{ATR}_{\%})^2 - \frac{\theta_{\text{hold}}}{C}$$
   - Solving $\Omega \cdot x + \frac{1}{2}\Lambda_\Gamma \cdot x^2 = H_{\text{eff}}$ (where $x = m \cdot \text{ATR}_{\min}$ and $H_{\text{eff}} = H_{\text{opt}} + \theta_{\text{hold}}/C$) yields an exact closed-form root with **zero guesswork**:
     $$\text{ATR}_{\min}(C, S, \Delta, \Gamma, \theta) = \frac{-\Omega + \sqrt{\Omega^2 + 2 \Lambda_\Gamma H_{\text{eff}}}}{m \cdot \Lambda_\Gamma} \qquad \left(\text{and simplifies to }\frac{H_{\text{eff}}}{m \cdot \Omega}\text{ as }\Gamma \to 0\right)$$
   - **Why this mathematically explains our Cycle 1–2 empirical split**:
     - On `28 DTE` Post-Expiry contracts ($C/S \approx 3.8\%$, $|\Delta| \approx 0.50 \implies \Omega \approx 13$, low $\Gamma$): for $H_{\text{eff}} \approx 3.25\%$, $m = 1.0 \implies \text{ATR}_{\min} \approx 3.25\% / 13 \approx \mathbf{0.25\%}$!
     - On `2–5 DTE` Pre-Expiry contracts ($C/S \approx 1.4\%$, $|\Delta| \approx 0.50 \implies \Omega \approx 35$, large $\Gamma$): $\Lambda_\Gamma$ contributes strong quadratic convexity, pulling the solved break-even floor down to **$\approx 0.10\%–0.16\%$** (bounded below only by equity spread & noise floors)!
   - **Empirical Verification Step (`Dec 16` Calibration)**: Before locking constants $(m, H_{\text{opt}})$, fit and audit the empirical iso-profit surface of `(5m ATR%, DTE, C/S, |Delta|, Gamma, Theta) -> P(Option Net > 0)` over the full `~22`-session (`Nov 16–Dec 16`) dataset to verify whether the theoretical quadratic relation holds quantitatively across both low-IV and high-IV stocks.

2. **Real-Time Edge-to-Cost Ratio (`ECR`) Gate (Live Greeks & Spread Aware)**:
   Using causal spot expectation $\widehat{\Delta S}$ (either `m * ATR` or our Part 2 Ridge/HGBR $\hat{Y}_{\text{mfe}}$) and causal live option quotes (`bid, ask, delta, gamma_itm_avg, theta`):
   $$\widehat{\text{OptMove}}_{\text{exp}} = |\Delta| \cdot \widehat{\Delta S} + \frac{1}{2} \Gamma_{\text{itm}} (\widehat{\Delta S})^2 - \theta_{\text{30m}}, \qquad \widehat{\text{Cost}} = P_{\text{ask}} \cdot (\text{spread\_pct} + 0.0024)$$
   Admit signal only when $\text{ECR} = \frac{\widehat{\text{OptMove}}_{\text{exp}}}{\widehat{\text{Cost}}} \ge \theta_{\text{ECR}}$.
   - **Fallback Continuous DTE Control (`DYN-1b`)**: Also retain the simple calendar-only smooth schedule $w_{\text{dte}} = \text{clip}((\text{DTE}-5)/20, 0, 1)$ as an ablation control to measure how much incremental alpha live contract-level Greeks $(\Omega, \Lambda_\Gamma, \text{spread})$ add over pure DTE scaling.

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

### Two-Stage Overlapping A–Z Verification Protocol (`Nov 16 – Dec 19+`)
Unless an isolated selective probe is explicitly scoped (like [`EXPERIMENT_MANIFEST_ATR_DYNAMIC_GREEKS.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/EXPERIMENT_MANIFEST_ATR_DYNAMIC_GREEKS.md)), full-cycle testing runs **everything A–Z** (all kept winners **AND** all rejected hypotheses across Cycle 1 & Cycle 2) in **two sequential, overlapping stages**:

| Stage | Window | Causal Rule (`fit < d`) | Exact Verification Purpose |
|---|---|---|---|
| **Stage A — Strict Blind Out-of-Sample Confirmation** | **`Dec 03 – Dec 19+` (`~15` Trading Days)** | Structural filter rules & thresholds frozen `<= Dec 02`; ML regression/meta-scorer weights refit **causally overnight (`fit < d`)** so each closed day updates tomorrow's live weights. | Prove on 15 unseen days covering both choppy regimes & Dec's low-DTE expiry whether: **(1)** promoted winners (`A1`, `B1`, `B1b`, `A5b`, `REG_SELECTIVE`, `DYN_STALL`, `DYN-ATR`) **still hold**, AND **(2)** previously rejected ideas (`H0`, `VWAP_ALIGN`, `AVWAP_FLAG`, `FLAG_EARLY`, `DATA_TUNED`, `C1 ORB-Coil`, `C2 Midday-Fade`, far-DTE `G3/G4`) were **genuinely right to be rejected**. |
| **Stage B — End-to-End Unified Cycle Verification** | **`Nov 16 – Dec 19+` (`~30` Full Sessions)** | Continuous causal daily walk-forward end-to-end across the entire 30-day archive (**no blind day exclusion**, running Rolling `7d` vs Expanding `30d` vs Half-Life `7d`). | Verify end-to-end cycle metrics cleanly: full `Pre + Post + Pre2` equity curves, confirm Stage A blind rankings overlap & hold over the full 30-day sample without regime bias, and benchmark `1`-lot optimal concurrency $\to$ `k`-lot multi-lot scaling. |

### Regression Window & Selective Target Horizon Ablation (`Monthly vs. Rolling Weekly`)
With `~22` option sessions by `Dec 16`, we can test whether slow full-month pools beat fast regime-adapting trailing windows across both `FIXED`, `REG_SELECTIVE`, and full `REG` exits (with `option_convexity_scaling` cleanly disabled under all Delta/Gamma `G1–G4` modes):
- **`WIN_EXPANDING_MONTH`** (`All prior days < d`, growing up to `~22` sessions): Maximum sample size (`~10k–15k` rows) for fitting deep interactions (`REG_HGBR`) and stable baseline weights, at the risk of overweighting mid-Nov pre-expiry characteristics during slower Dec sessions.
- **`WIN_ROLLING_WEEKLY_5D` / `WIN_ROLLING_7D`** (`Strictly trailing 5 or 7 sessions < d`): Fast regime adaptation (`~2,000–4,000` recent rows) so targets, `q80` stop-losses, and Meta-Scorer thresholds track current India VIX, expiry DTE, and December liquidity shifts immediately (`REG_RIDGE` & `Quantile` regularized to prevent small-sample noise).
- **`WIN_EXP_DECAY_HALFLIFE_7D`**: Expanding history weighted with exponential half-life `7` trading days — testing the smooth Pareto compromise between variance reduction (monthly) and regime agility (weekly).

### Zero-Pruning Preservation Mandate (Re-Test ALL Prior Cycle-1 & Cycle-2 Experiments Across `~15` Blind Days & Full `30`-Day Dataset)
We explicitly **preserve every hypothesis tested in Cycle 1 & Cycle 2** rather than filtering only on early Nov–Dec winners. Running the entire catalog over the next `~15` blind trading days (`Dec 03 – Dec 19+`) AND pooled across `30` full cycle days (`~Nov 16 – Dec 19+`) prevents survivorship bias and answers two critical questions:
1. **Out-of-Sample Persistence of Cycle-2 Winners**: Do `EXP-B1-POLE-UNLOCK`, `EXP-B1b-POLE-UNLOCK-DP80`, `EXP-A1-ER-RV25`, `EXP-A5b-DTE-ADAPTIVE-DP80`, `EXP-B2-HYBRID-FLOW`, `REG_SELECTIVE`, and `REG_DYN_STALL` maintain superiority across the next 15 completely unseen days (including December's own pre-expiry gamma decay)?
2. **Sample-Size & Regime Reversal Check on Discarded Prior Experiments**: Replay **ALL `13` Cycle-1 baselines** (`H0`, `E10`, `ER_RAW/GATED`, `TP_RAW/GATED`, `VWAP_ALIGN_RAW/GATED`, `FLAG_EARLY_RAW/GATED`, `AVWAP_FLAG_RAW/GATED`, `DATA_TUNED_GATED`), **ALL `18` Cycle-2 variants** (including `EXP-C1-ORB-COIL` and `EXP-C2-MIDDAY-FADE`), **ALL exit modes** (`FIXED`, `REG_RIDGE`, `REG_HGBR`, `REG_SELECTIVE`, `REG_DYN_STALL`), **ALL Live Greeks modes** (`G0–G4` — critically testing whether `G2/G3/G4` unlock real convexity once low-DTE live Greeks are recorded), and **ALL 5 Budget Tiers (`₹50k–₹250k`)** over `30` days to see if full-month data alters or overturns earlier conclusions.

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
- [ ] **Budget-Conditioned Optimization & Multi-Lot Scaling Frontier (`1`-Lot Optimum $\to$ `k`-Lot Replay)**: Find the true profit-per-rupee optimal per-track capital allocation & track/target/scoring set under the strict `1`-lot mandate across `₹50k–₹250k` (testing if tightening concurrency via capital allocation outperforms unconstrained `₹250k`), then test scaling that exact optimal `1`-lot concurrency basket up via `2–3` lots on larger accounts (auditing live L1/depth slippage impact).
- [ ] **Keep Resource Ceilings Safe**: Evaluate `22` days strictly via 1-day-at-a-time compact bundles (`max_workers <= 4`, `gc.collect()` per worker batch) so host memory remains comfortably under `~7 GiB` / `16 GiB`.
