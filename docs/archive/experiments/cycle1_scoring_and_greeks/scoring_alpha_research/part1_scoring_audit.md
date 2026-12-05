# Part 1A Qualitative & Empirical Report: Standalone Scoring Engine 3.1 Audit (`Nov 09 – Dec 02, 2026`)

> **Scope**: Independent tick-by-tick evaluation of `ScoringEngine 3.1` (`E10_W3_CAP3`) vs. `H0_BASELINE` on **16 spot equity sessions** (`Nov 09 – Dec 02, 2026`) and **12 complete option depth sessions** (`Nov 16 – Dec 02, 2026`), isolating true signal quality before execution tracks or option scaling act on it.
> **Raw Data**: [`part1a_alerts.parquet`](file:///Users/yorha/Documents/Trading%20Stuff/data/experiments/scoring_alpha_research/part1a_alerts.parquet) | [`part1a_near_misses.parquet`](file:///Users/yorha/Documents/Trading%20Stuff/data/experiments/scoring_alpha_research/part1a_near_misses.parquet) | [`part1a_movers_fnb.parquet`](file:///Users/yorha/Documents/Trading%20Stuff/data/experiments/scoring_alpha_research/part1a_movers_fnb.parquet) | [`part1a_lead_lag.parquet`](file:///Users/yorha/Documents/Trading%20Stuff/data/experiments/scoring_alpha_research/part1a_lead_lag.parquet)

---

## 1. Executive Synthesis — Why We Audited Scoring Independently

Earlier experiments judged `ScoringEngine` purely by downstream option PnL. That hid four critical truths now proven directly on forward spot and option tick paths:

1. **Moderate Directional Precision, Severe Non-Volume Stall Problem (`23.8%` True Volume-Confirmed Wins)**: Across `5,503` `E10` alerts (`343.9/day`), `37.8%` hit symmetric `+0.3%` before `-0.3%` and `21.3%` hit strict `+0.5%` before `-0.3%`. However, factoring in volume expansion reveals that **`39.2%` fail directionally without forward volume (`fwd rVOL < 1.5x`)** and another **`11.6%` drift `+0.3%` on dead volume** (which kills long option trades via theta and spread). Only **`23.8%` produce both price continuation and real post-alert volume follow-through**.
2. **Breakout Detection Fires Late (`95.8%` of Big Movers Either Missed or Caught Late)**: Out of **`1,217` unconditioned strong 30m trend movers**, `E10` caught only **`4.3%` (`52` moves)** early or on time (`[-60s, +300s]`). **`38.0%` (`462`) triggered late (`+5m to +15m`)** and **`57.8%` (`703`) were rejected completely**. Near-miss gate telemetry proves `FAIL_RECENT_POLE_LOCK + FAIL_THRUST_2X` blocked `3,013` setups carrying a **`36.4%` volume-confirmed win rate** (`1,097` missed winners!) — higher accuracy than `E10` itself (`23.8%`).
3. **Wait-Survival Proves Stalled Signals Die Fast (`600s` Early Invalidation)**: Legitimate `E10` winners start moving in **`270.3s` median** (`4.5 min`, `p80 = 738.8s`) with tiny pre-breakout drawdown (`-0.083%` median, `p80` pre-peak drawdown `0.170%`). When a setup stalls for **`600s` (`10 min`)** without moving `+0.20%/0.5ATR`, its probability of ever becoming a volume-confirmed winner collapses from `23.8%` down to **`7.0%`** (and `4.0%` by `900s`).
4. **Option Premium Delay Hypothesis Is Empirically True (`Paper` vs `Delayed` Gap Explained)**: On `2,454` liquid ATM contracts (`Nov 16 – Dec 02`), ATM Asks drift **`+0.130%` by `+500ms`** (`+0.255%` Pre-Expiry vs `+0.097%` Post-Expiry), **`+0.616%` by `+5s`**, and surge **`+2.384%` (`+4.384%` Pre-Expiry) over `+15s to +60s`**. Paper fills capture the earliest fraction of that repricing curve (`+0.25%`–`+0.9%`), whereas Delayed fills chase an already widening Ask while previously paying higher fill-anchored targets.

---

## 2. Standalone Signal Accuracy & False-Positive Decomposition (`Nov 09 – Dec 02`)

| Stream / Archetype | Alerts (`16`d) | Alerts/Day | `TP +0.5/-0.3` | `TP +0.3/-0.3` | `TP +1ATR/-0.75ATR` | **Vol-Conf Win** | Low-Vol Fail FP | Price Stall / Dead Vol | `INV_15m` | `Med MFE30` | `Med MAE30` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `E10` Overall (`3.1`) | 5,503 | 343.9 | 21.3% | 37.8% | 30.9% | **23.8%** | 39.2% | 11.6% | 8.7% | +0.24% | -0.28% |
| `E10` Flag Breakouts | 996 | 62.2 | 22.1% | 39.6% | 21.2% | **21.3%** | 41.9% | 15.5% | 21.4% | +0.25% | -0.26% |
| `E10` Pure Breakouts | 4,507 | 281.7 | 21.2% | 37.4% | 33.0% | **24.3%** | 38.7% | 10.7% | 5.9% | +0.23% | -0.28% |
| `H0` Unfiltered | 8,594 | 537.1 | 17.8% | 34.9% | 31.7% | **20.4%** | 43.5% | 12.2% | 13.5% | +0.21% | -0.24% |

**Qualitative Findings — Archetype & Structural Regimes:**
- **`E10` vs `H0`**: Filtering out `< 15s` RoV spikes, mid-pole OLS triggers (`Flag25`), and weak 3-bar moves (`3Bar045`) reduced raw alerts by **36.0%** (`8,594 -> 5,503`) while raising strict continuation `+3.5 pp` (`17.8% -> 21.3%`) and cutting 15m structural invalidation by **36%** (`13.5% -> 8.7%`).
- **Flag vs. Pure Paradox**: Flag alerts show slightly better raw directional follow-through (`22.1%` vs `21.2%` `TP +0.5/-0.3`) and median MFE (`+0.25%` vs `+0.23%`), **but carry 3.6× higher 15-minute invalidation (`21.4%` vs `5.9%`) and slower move start (`429.7s` vs `240.2s` median)**. Why? Pure 3-bar breakouts already expand `>= 0.45%` immediately on trigger, whereas Flags trigger closer to a consolidation boundary (`flag_low`) that gets tested frequently.

---

## 3. Contextual Breakdown: Volatility (`ATR%`), Time of Day, Churn (`Seq`) & Direction Flips

### 3.1 Volatility (`5m ATR / Price`) Regimes (`E10`)

| 5m `ATR / Price` Bucket | Alerts | Share | `TP +0.5/-0.3` | `TP +0.3/-0.3` | **Vol-Conf Win** | `INV_15m` | Med MFE30 | Interpretation |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| `< 0.20%` | 580 | 10.5% | 15.0% | 29.7% | **19.1%** | 6.0% | +0.18% | Quiet grind; too small to cover `0.23%` sell tax + spread |
| `0.20% – 0.35%` | 2,719 | 49.4% | 19.6% | 36.4% | **23.4%** | 7.5% | +0.22% | Bulk (`49.4%`) of alerts; moderate expansion |
| `0.35% – 0.50%` | 1,161 | 21.1% | 22.5% | 40.4% | **25.5%** | 10.6% | +0.25% | Sweet spot: strong `25.5%` vol-confirmed continuation |
| `>= 0.50%` | 1,043 | 19.0% | 28.1% | 42.9% | **25.5%** | 11.0% | +0.30% | Highest strict breakout velocity (`28.1%` TP05, `+0.30%` MFE) |

### 3.2 Intraday Time-of-Day & Symbol Churn Breakdown (`E10`)

| Bucket | Alerts | `TP +0.5/-0.3` | **Vol-Conf Win** | `INV_15m` | Data Insight |
|---|---:|---:|---:|---:|---|
| `09:30–10:30` | 662 | 28.7% | **23.3%** | 11.8% | Highest strict spot breakout rate (`28.7%`), explains why `opening_thrust_convex` excels |
| `10:30–11:30` | 1,006 | 22.3% | **24.3%** | 9.7% | Balanced continuation (`24.3%` vol-conf win) |
| `11:30–13:30` | 2,277 | 19.8% | **22.6%** | 7.9% | Slowest spot drift (`19.8%` TP05) yet **41.4% of alerts**, so blocking it starves afternoon compounders |
| `13:30–15:00` | 1,558 | 19.9% | **25.5%** | 7.8% | Highest post-alert volume follow-through (`25.5%` vol-conf win; closing bell institutional flows) |
| `Seq = 1` (1st signal/sym) | 2,607 | 21.9% | **22.3%** | 8.2% | Highest strict TP (`21.9%`), lowest invalidation (`8.2%`) |
| `Seq >= 3` (Repeat churn) | 1,305 | 20.2% | **26.4%** | 10.2% | Lower `TP05` (`20.2%`) & higher `INV_15m` (`10.2%`); note `vol_conf_win` reflects late-day active movers |
| `Flipped` Direction | 1,226 | 19.8% | **22.1%** | 7.3% | Underperforms same-direction (`19.8%` vs `21.8%` TP05, `22.1%` vs `24.3%` vol-conf win) |

---

## 4. True Positive vs. False Positive Signature Comparison & Survival Timeline

| Feature | TP Mean | FP Mean | TP Med | FP Med | Diagnostic Takeaway |
|---|---:|---:|---:|---:|---|
| `rvol` | 8.6820 | 7.3084 | 4.3274 | 3.9213 | Winners carry higher relative volume (`4.33x` vs `3.92x` med; `+19%` mean) |
| `rov_ratio` | 118201285.4671 | 135576200.1128 | 3.9733 | 4.4626 | Medians misleadingly tight/inverted (`3.97` vs `4.46`) — tiny `elapsed_sec` spikes inflate `RoV` on noise! Volume flow beats raw RoV. |
| `clv` | 0.9906 | 0.9899 | 1.0000 | 1.0000 | Saturated at `1.00` in both (because binary `CLV >= 0.75` truncates distribution) |
| `atr_pct` | 0.0042 | 0.0039 | 0.0032 | 0.0031 | Higher volatility fuels winners (`0.422%` vs `0.390%` mean) |
| `bar_body_pct` | 0.0034 | 0.0032 | 0.0033 | 0.0031 | Larger active candle displacement (`+8%` mean body) predicts follow-through |
| `open_to_trigger_pct` | 0.0034 | 0.0032 | 0.0033 | 0.0031 | Same as body on triggers; positive continuation impulse |
| `vwap_dist_atr` | 1.7477 | 1.5238 | 1.5031 | 1.3428 | Winners break cleanly `+1.50 ATR` past VWAP vs `+1.34 ATR` for FPs |
| `seq` | 1.9580 | 1.8660 | 2.0000 | 2.0000 | Minimal separation alone; Cap3 mainly curbs Post-Expiry overtrading fee bleed |
| `is_flip` | 0.2070 | 0.2277 | 0.0000 | 0.0000 | Direction flips occur more frequently in False Positives (`22.8%` vs `20.7%`) |
| `elapsed_sec` | 144.4680 | 131.2365 | 139.5633 | 125.1406 | Winners trigger deeper into bars (`139.6s` vs `125.1s` med); early bar ticks still contain excess false triggers |

### Conditional Survival Curve (Stall Duration Before Breakout Start)

| Elapsed Without `+0.20%/0.5ATR` Move | Stalled `E10` Alerts | Share | Eventual `TP +0.5/-0.3` | Eventual `TP +0.3/-0.3` | Eventual **Vol-Conf Win** | Operational Action |
|---:|---:|---:|---:|---:|---:|---|
| `60s` (1.0m) | 5,034 | 91.5% | 18.7% | 33.7% | **21.1%** | Hold (early drift window) |
| `120s` (2.0m) | 4,777 | 86.8% | 16.8% | 31.2% | **19.3%** | Hold (early drift window) |
| `180s` (3.0m) | 4,559 | 82.8% | 15.3% | 28.8% | **17.4%** | Hold (early drift window) |
| `300s` (5.0m) | 4,207 | 76.4% | 12.2% | 24.2% | **13.5%** | Hold (early drift window) |
| `450s` (7.5m) | 3,878 | 70.5% | 9.2% | 19.4% | **9.6%** | Edge marginal (<10%) |
| `600s` (10.0m) | 3,636 | 66.1% | 7.0% | 16.0% | **7.0%** | **Hard Stall Cutoff (`<= 7%` win odds)** |
| `900s` (15.0m) | 3,296 | 59.9% | 4.0% | 10.8% | **4.0%** | **Hard Stall Cutoff (`<= 7%` win odds)** |

---

## 5. False Negative Audit (`FN-A` Gate Rejections & `FN-B` Missed Movers)

| Rejected Gate Rule | Rejected Candidates | `TP +0.5/-0.3` | **Vol-Conf Win Rate** | Missed Vol-Conf Winners | Structural Diagnosis |
|---|---:|---:|---:|---:|---|
| `FAIL_3BAR_EXP045+FAIL_THRUST_2X` | 10,108 | 13.7% | **15.9%** | 1,607 | Mostly micro-candle noise (`15.9%` vol-conf win) — right to block most of this. |
| `FAIL_THRUST_2X` | 4,212 | 21.6% | **20.5%** | 862 | Mixed quality gate |
| `FAIL_THRUST_2X+FAIL_ROV_2X` | 3,807 | 21.5% | **25.1%** | 956 | Mixed quality gate |
| `FAIL_RECENT_POLE_LOCK+FAIL_THRUST_2X` | 3,013 | 28.7% | **36.4%** | 1,097 | **Biggest missed-alpha leak**: `_has_recent_pole()` suppresses `PURE` continuation breakouts right after strong Flag poles. |
| `FAIL_RVOL_2X+FAIL_THRUST_2X` | 2,197 | 19.3% | **13.2%** | 290 | Mixed quality gate |
| `FAIL_RVOL_2X+FAIL_ROV_2X` | 2,169 | 21.7% | **21.8%** | 472 | Mixed quality gate |
| `FAIL_3BAR_EXP045` | 1,948 | 14.4% | **16.5%** | 322 | Mixed quality gate |
| `FAIL_3BAR_EXP045+FAIL_RVOL_2X` | 1,533 | 10.8% | **11.3%** | 174 | Mixed quality gate |
| `FAIL_3BAR_EXP045+FAIL_ROV_2X` | 1,067 | 14.1% | **20.0%** | 213 | Mixed quality gate |
| `FAIL_ROV_2X` | 1,009 | 25.8% | **30.4%** | 307 | Hard `RoV >= 2.0x` rejects quiet-bar absorption breakouts with **30.4%** win rate (`+6.6 pp` higher than `E10`!). |
| `FAIL_RVOL_2X` | 991 | 18.8% | **13.3%** | 132 | Low volume (`13.3%` vol-conf win) — valid filter to keep. |
| `FAIL_RECENT_POLE_LOCK+FAIL_ROV_2X` | 714 | 26.8% | **34.2%** | 244 | Mixed quality gate |
| `FAIL_THRUST_2X+FAIL_CLV_75` | 609 | 19.2% | **16.9%** | 103 | Mixed quality gate |
| `FAIL_CAP3` | 460 | 18.7% | **24.6%** | 113 | Mixed quality gate |
| `FAIL_3BAR_EXP045+FAIL_CAP3` | 431 | 16.7% | **21.8%** | 94 | Mixed quality gate |
| `FAIL_THRUST_2X+FAIL_CAP3` | 400 | 18.8% | **24.2%** | 97 | Mixed quality gate |
| `FAIL_CLV_75` | 382 | 26.2% | **27.5%** | 105 | Rejecting `CLV 0.55–0.74` drops strong **`27.5%`** win-rate breakouts when upper wicks are minor. |
| `FAIL_ROV_2X+FAIL_CAP3` | 248 | 20.2% | **34.7%** | 86 | Mixed quality gate |
| `FAIL_RECENT_POLE_LOCK` | 215 | 26.5% | **34.0%** | 73 | Direct `34.0%` winner suppression from the 5-bar recent-pole lock. |
| `FAIL_RECENT_POLE_LOCK+FAIL_CAP3` | 144 | 25.0% | **29.9%** | 43 | Mixed quality gate |

- **`FN-B` Unconditioned Movers (`n = 1,217` across `16` days)**: **`MISSED` = 703 (57.8%)**, **`LATE` = 462 (38.0%)**, `EARLY` = 34 (2.8%), `ON_TIME` = 18 (1.5%).

---

## 6. Spot-to-Option Lead-Lag Study (`Nov 16 – Dec 02`, `2,454` ATM Contracts)

### Near-Expiry (`Nov 16–23`) — `n = 515` | Med Spread `1.65%` | Paper `+15/-5`: `32.6%` vs Delayed350: `31.5%`

| Post-Trigger Horizon | Ask $\Delta\%$ | Bid $\Delta\%$ | Mid $\Delta\%$ | Spread | Microstructure Reading |
|---|---:|---:|---:|---:|---|
| `+250ms` | +0.074% | +0.052% | +0.063% | 1.73% | Delayed window (`200–500ms`) front-run slip |
| `+500ms` | +0.255% | +0.207% | +0.231% | 1.75% | Delayed window (`200–500ms`) front-run slip |
| `+1s` | +0.430% | +0.361% | +0.396% | 1.77% | Peak initial impulse saturation |
| `+2s` | +0.558% | +0.504% | +0.531% | 1.76% | Peak initial impulse saturation |
| `+5s` | +0.903% | +0.861% | +0.882% | 1.75% | Core option repricing surge |
| `+15s` | +2.004% | +1.900% | +1.953% | 1.80% | Core option repricing surge |
| `+30s` | +3.862% | +3.772% | +3.817% | 1.79% | Core option repricing surge |
| `+60s` | +4.384% | +4.282% | +4.333% | 1.80% | Peak initial impulse saturation |

### Post-Expiry (`Nov 25–Dec 02`) — `n = 1,939` | Med Spread `1.17%` | Paper `+15/-5`: `6.6%` vs Delayed350: `6.5%`

| Post-Trigger Horizon | Ask $\Delta\%$ | Bid $\Delta\%$ | Mid $\Delta\%$ | Spread | Microstructure Reading |
|---|---:|---:|---:|---:|---|
| `+250ms` | +0.046% | +0.037% | +0.042% | 1.27% | Delayed window (`200–500ms`) front-run slip |
| `+500ms` | +0.097% | +0.078% | +0.088% | 1.28% | Delayed window (`200–500ms`) front-run slip |
| `+1s` | +0.177% | +0.154% | +0.166% | 1.28% | Peak initial impulse saturation |
| `+2s` | +0.274% | +0.259% | +0.266% | 1.27% | Peak initial impulse saturation |
| `+5s` | +0.540% | +0.525% | +0.533% | 1.27% | Core option repricing surge |
| `+15s` | +1.256% | +1.225% | +1.240% | 1.29% | Core option repricing surge |
| `+30s` | +1.726% | +1.700% | +1.713% | 1.29% | Core option repricing surge |
| `+60s` | +1.853% | +1.838% | +1.846% | 1.27% | Peak initial impulse saturation |

### Combined (`12`d) — `n = 2,454` | Med Spread `1.26%` | Paper `+15/-5`: `12.1%` vs Delayed350: `11.7%`

| Post-Trigger Horizon | Ask $\Delta\%$ | Bid $\Delta\%$ | Mid $\Delta\%$ | Spread | Microstructure Reading |
|---|---:|---:|---:|---:|---|
| `+250ms` | +0.052% | +0.040% | +0.046% | 1.37% | Delayed window (`200–500ms`) front-run slip |
| `+500ms` | +0.130% | +0.105% | +0.118% | 1.38% | Delayed window (`200–500ms`) front-run slip |
| `+1s` | +0.230% | +0.197% | +0.214% | 1.39% | Peak initial impulse saturation |
| `+2s` | +0.333% | +0.310% | +0.322% | 1.38% | Peak initial impulse saturation |
| `+5s` | +0.616% | +0.596% | +0.606% | 1.37% | Core option repricing surge |
| `+15s` | +1.413% | +1.367% | +1.390% | 1.40% | Core option repricing surge |
| `+30s` | +2.174% | +2.135% | +2.154% | 1.39% | Core option repricing surge |
| `+60s` | +2.384% | +2.351% | +2.368% | 1.39% | Peak initial impulse saturation |

---

## 7. Baseline `E10` Trackwise Scoring Matrix (Contrasted vs. `P1_EFFORT_RES_GATED`)

> **Why Track Ranking Combines P&L + Accuracy (`AccuScore`)**: Raw P&L alone can over-rank volatile low-win-rate strategies (e.g. `11%–17%` WR chasing 1 outlier spike per week) while underrating steady compounders (`26%–41%` WR with hundreds of winning trades and `4–5/6` green days). Below, tracks are ordered by **`AccuScore`**, weighting Net P&L alongside Win Rate, Profitable Trade Count (`Wins`), Green-Day consistency, Delayed retention, and low Top-1-Day spike dependence (`Top1%`).

| Accu# | Raw# | Profile | Track | Pos Cfgs (P/D) | Post Avg P | Post Avg D | Post Wins / Tr (WR%) | Net/Tr | Grn/6 | Top1-Day% | Pre Avg P (WR%) | **Effort_Res_Gated (P / D, WR%)** | AccuScore |
|---:|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **1** | #1 | `v1` | `fast_momentum_ATM` | 1/1 (1) | **+₹111,330** | +₹82,093 | 362/1429 (**25.3%**) | ₹+78 | 6.0/6 | 33% | +₹80,934 (35.2%) | +₹99,290 / +₹13,626 (24.7%) | **+174.5** |
| **2** | #2 | `v2` | `volatility_expansion_ratchet_runner_ATM` | 1/1 (1) | **+₹97,540** | +₹66,897 | 332/1543 (**21.5%**) | ₹+63 | 6.0/6 | 48% | +₹114,732 (37.0%) | +₹141,626 / +₹95,947 (20.9%) | **+125.9** |
| **3** | #3 | `v2` | `volatility_expansion_ratchet_ATM` | 1/1 (1) | **+₹96,268** | +₹61,826 | 311/1526 (**20.4%**) | ₹+63 | 6.0/6 | 39% | +₹110,380 (36.4%) | +₹147,747 / +₹89,202 (19.4%) | **+119.4** |
| **4** | #5 | `v1` | `trend_pullback_runner_ATM` | 1/1 (1) | **+₹80,676** | +₹56,836 | 371/1516 (**24.5%**) | ₹+53 | 5.0/6 | 48% | +₹100,348 (41.5%) | +₹60,316 / +₹17,088 (23.6%) | **+96.2** |
| **5** | #7 | `v1` | `fast_momentum_OTM` | 1/1 (1) | **+₹70,338** | +₹62,583 | 384/1494 (**25.7%**) | ₹+47 | 5.0/6 | 36% | +₹53,346 (33.4%) | +₹114,441 / +₹84,483 (26.1%) | **+94.9** |
| **6** | #4 | `v2` | `structural_convexity_runner_ATM` | 1/1 (1) | **+₹85,651** | +₹82,756 | 360/1312 (**27.4%**) | ₹+65 | 3.0/6 | 44% | +₹97,773 (38.4%) | +₹90,680 / +₹85,958 (26.7%) | **+71.4** |
| **7** | #8 | `v1` | `trend_pullback_ATM` | 1/1 (1) | **+₹70,151** | +₹38,211 | 388/1467 (**26.4%**) | ₹+48 | 3.0/6 | 41% | +₹97,169 (42.5%) | +₹51,831 / +₹4,751 (26.8%) | **+52.9** |
| **8** | #12 | `v1` | `trend_pullback_OTM` | 1/1 (1) | **+₹31,647** | +₹13,147 | 409/1510 (**27.1%**) | ₹+21 | 5.0/6 | 31% | +₹58,631 (42.6%) | +₹65,630 / +₹27,133 (27.1%) | **+40.8** |
| **9** | #9 | `v2` | `trend_pullback_v2_runner_ITM1` | 1/1 (1) | **+₹66,470** | +₹13,725 | 309/1358 (**22.8%**) | ₹+49 | 3.0/6 | 50% | +₹88,705 (36.1%) | +₹77,976 / +₹21,361 (22.3%) | **+38.5** |
| **10** | #10 | `v2` | `adaptive_regime_ratchet_runner_ATM` | 1/1 (1) | **+₹53,817** | +₹12,815 | 341/1465 (**23.3%**) | ₹+37 | 3.0/6 | 49% | +₹103,116 (38.7%) | +₹46,986 / +₹13,920 (23.3%) | **+33.2** |
| **11** | #11 | `v1` | `trend_pullback_runner_OTM` | 1/1 (1) | **+₹32,514** | +₹15,453 | 381/1555 (**24.5%**) | ₹+21 | 4.0/6 | 36% | +₹62,539 (42.2%) | +₹58,290 / +₹31,886 (24.3%) | **+31.0** |
| **12** | #6 | `v2` | `volatility_expansion_ATM` | 1/1 (1) | **+₹74,439** | +₹53,630 | 163/1331 (**12.2%**) | ₹+56 | 4.0/6 | 51% | +₹99,664 (26.2%) | +₹153,612 / +₹131,918 (12.1%) | **+29.4** |
| **13** | #13 | `v2` | `trend_pullback_v2_ITM1` | 1/1 (0) | **+₹23,815** | -₹33,885 | 271/1089 (**24.9%**) | ₹+22 | 4.0/6 | 36% | +₹91,172 (37.2%) | +₹94,315 / +₹50,497 (27.2%) | **+16.7** |
| **14** | #15 | `v2` | `adaptive_regime_ATM` | 1/1 (0) | **+₹11,739** | -₹6,234 | 441/1240 (**35.6%**) | ₹+9 | 3.0/6 | 49% | +₹117,621 (44.4%) | +₹31,476 / -₹2,200 (35.2%) | **+8.5** |
| **15** | #14 | `v2` | `micro_chandelier_ITM1` | 1/1 (0) | **+₹13,014** | -₹23,719 | 350/1576 (**22.2%**) | ₹+8 | 3.0/6 | 41% | +₹100,762 (37.9%) | +₹16,001 / -₹20,872 (20.7%) | **+6.8** |
| **16** | #16 | `v2` | `adaptive_regime_ratchet_ATM` | 1/1 (0) | **+₹9,967** | -₹31,786 | 423/1399 (**30.2%**) | ₹+7 | 2.0/6 | 58% | +₹114,791 (42.0%) | +₹39,843 / +₹6,979 (30.5%) | **+4.1** |
| **17** | #17 | `v2` | `micro_chandelier_runner_ITM1` | 1/1 (0) | **+₹3,404** | -₹38,136 | 330/1555 (**21.2%**) | ₹+2 | 4.0/6 | 50% | +₹88,083 (36.8%) | +₹10,808 / -₹23,223 (19.6%) | **+2.2** |
| **18** | #18 | `v2` | `opening_thrust_convex_ATM` | 1/1 (0) | **+₹2,495** | -₹6,246 | 63/175 (**36.0%**) | ₹+14 | 3.0/6 | 68% | +₹45,855 (46.3%) | +₹70,926 / +₹59,013 (41.4%) | **+0.7** |
| **19** | #19 | `v2` | `opening_thrust_convex_runner_ATM` | 1/1 (1) | **+₹1,304** | +₹3,184 | 73/255 (**28.6%**) | ₹+5 | 3.0/6 | 65% | +₹21,492 (41.8%) | +₹77,310 / +₹69,808 (36.1%) | **+0.5** |
| **20** | #20 | `v1` | `fast_momentum_ITM` | 0/1 (0) | **-₹10,582** | -₹49,655 | 251/1136 (**22.1%**) | ₹-9 | 2.0/6 | 71% | +₹94,724 (34.2%) | +₹12,268 / -₹39,840 (23.0%) | **-11.6** |
| **21** | #22 | `v1` | `trend_pullback_ITM` | 0/1 (0) | **-₹12,464** | -₹49,920 | 290/1190 (**24.4%**) | ₹-10 | 2.0/6 | 60% | +₹88,436 (39.1%) | -₹10,948 / -₹41,539 (23.9%) | **-12.7** |
| **22** | #21 | `v1` | `trend_pullback_runner_ITM` | 0/1 (0) | **-₹11,705** | -₹51,557 | 278/1259 (**22.1%**) | ₹-9 | 3.0/6 | 55% | +₹72,638 (37.3%) | -₹4,714 / -₹40,327 (21.6%) | **-12.8** |
| **23** | #23 | `v2` | `structural_convexity_ATM` | 0/1 (0) | **-₹31,266** | -₹35,078 | 185/533 (**34.7%**) | ₹-59 | 2.0/6 | 51% | +₹84,146 (38.9%) | -₹9,040 / +₹57,222 (36.0%) | **-24.4** |
