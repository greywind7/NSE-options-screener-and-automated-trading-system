# Part 2 (Phase 2.1): Expanding Walk-Forward Parametric Regression Evaluation

> **Goal**: Replace static arbitrary track targets (`15%`, `25%`), stop-losses (`5%`, `8%`), and timeouts (`300s`, `1800s`) with **causal dynamic predictions** fitted separately for every Part 1 scoring stream over causal setup features (`pole_height_pct`, `atr_pct`, `rvol`, `clv`, `vwap_dist_atr`, `avwap_dist_atr`, `contr_bars`, `contr_retrace_pct`, `time_of_day`, `seq`, `is_flip`).
> **Zero Leakage Validation**: Expanding daily walk-forward CV across `Nov 09 – Dec 02` (`16` sessions) — models predicting day `d` are trained strictly on sessions `< d`.

---

## 1. Model Family Design — Expected vs. Actual Calibration

| Model Family | Formulation & Purpose | Target Design (`y_mfe`, `y_mae`, `y_time`) | Empirical OOS Verdict |
|---|---|---|---|
| **`REG_RIDGE`** | Standardized L2 Linear Regression (`alpha = 15.0`) | Predicts mean expected remaining `MFE_30m`, **`1.5×` predicted winner MAE** for SL, and mean winning peak time | **Highest OOS `R^2` (`+0.019 to +0.041`) & Correlation (`+0.163 to +0.203`)**; clean smooth extrapolation produced best downstream Pre-Expiry & `#2` Post-Expiry PnL |
| **`REG_QUANTILE`** | Huber-Tilted Pinball Linear Quantile (`tau=0.55` MFE, **`tau=0.80` Winner MAE**, `tau=0.50` Time) | Directly estimates 80th-percentile adverse drawdown on winning alerts to prevent premature stop-outs | **Exact OOS SL calibration (`79.4%–80.9%` winner survival vs 80% theoretical!)**, slightly tighter median targets than Ridge |
| **`REG_HGBR`** | Shallow Regularized Boosted Regression Trees (`24` trees, `max_depth=3`) | Captures nonlinear interactions (`ATR% × Time-of-Day × Flag Pole`) + quantile `q80` tree SL | Strongest nonlinear synergy with **Assumed Delta (`G1`) & Live Gamma (`G3/G4`)** on clean gated streams (`E10` +56% Delayed lift, `Tandem` +₹104k lift!) |

---

## 2. Out-of-Sample Walk-Forward Benchmark Across All `8` Unique Scoring Streams

| Stream Key | Regression Family | OOS N | MFE MAE (bps) | MFE RMSE (bps) | `R^2` OOS | Corr(`ŷ, y`) | **Winner `q80` SL Survival** | Time MAE (s) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `avwap_flag_el10_fb35_p335_clv65` | `REG_RIDGE` | 10,819 | 23.7 | 36.3 | +0.0342 | **+0.1912** | 77.2% | 461.4 |
| `avwap_flag_el10_fb35_p335_clv65` | `REG_QUANTILE` | 10,819 | 22.8 | 36.8 | +0.0048 | **+0.1802** | 80.6% | 461.2 |
| `avwap_flag_el10_fb35_p335_clv65` | `REG_HGBR` | 10,819 | 23.7 | 36.4 | +0.0272 | **+0.1680** | 80.2% | 462.0 |
| `data_tuned_el10_fb25_p340_clv65` | `REG_RIDGE` | 6,357 | 25.1 | 40.0 | +0.0258 | **+0.1734** | 76.5% | 476.6 |
| `data_tuned_el10_fb25_p340_clv65` | `REG_QUANTILE` | 6,357 | 24.0 | 40.6 | -0.0026 | **+0.1623** | 80.0% | 479.7 |
| `data_tuned_el10_fb25_p340_clv65` | `REG_HGBR` | 6,357 | 25.3 | 40.3 | +0.0099 | **+0.1216** | 79.9% | 478.8 |
| `e10_el15_fb25_p345_clv75` | `REG_RIDGE` | 4,953 | 26.4 | 41.7 | +0.0233 | **+0.1688** | 76.6% | 483.0 |
| `e10_el15_fb25_p345_clv75` | `REG_QUANTILE` | 4,953 | 25.1 | 42.4 | -0.0124 | **+0.1351** | 80.3% | 491.0 |
| `e10_el15_fb25_p345_clv75` | `REG_HGBR` | 4,953 | 26.2 | 41.7 | +0.0227 | **+0.1549** | 80.3% | 486.0 |
| `effort_res_el15_fb25_p340_clv55` | `REG_RIDGE` | 6,861 | 25.0 | 39.1 | +0.0372 | **+0.2030** | 76.6% | 476.8 |
| `effort_res_el15_fb25_p340_clv55` | `REG_QUANTILE` | 6,861 | 23.7 | 39.5 | +0.0152 | **+0.1960** | 79.4% | 477.7 |
| `effort_res_el15_fb25_p340_clv55` | `REG_HGBR` | 6,861 | 25.0 | 39.3 | +0.0253 | **+0.1682** | 78.9% | 478.2 |
| `flag_early_el5_fb25_p345_clv55` | `REG_RIDGE` | 5,316 | 26.0 | 41.2 | +0.0192 | **+0.1632** | 76.2% | 481.1 |
| `flag_early_el5_fb25_p345_clv55` | `REG_QUANTILE` | 5,316 | 24.8 | 41.9 | -0.0131 | **+0.1359** | 79.7% | 489.2 |
| `flag_early_el5_fb25_p345_clv55` | `REG_HGBR` | 5,316 | 25.9 | 41.1 | +0.0215 | **+0.1544** | 80.2% | 484.3 |
| `h0_el0_fb0_p30_clv75` | `REG_RIDGE` | 7,850 | 23.3 | 36.4 | +0.0405 | **+0.2031** | 77.4% | 462.8 |
| `h0_el0_fb0_p30_clv75` | `REG_QUANTILE` | 7,850 | 22.3 | 36.9 | +0.0111 | **+0.1826** | 80.5% | 464.0 |
| `h0_el0_fb0_p30_clv75` | `REG_HGBR` | 7,850 | 23.4 | 36.6 | +0.0253 | **+0.1659** | 80.6% | 467.3 |
| `tandem_prod_el10_fb25_p325_clv50` | `REG_RIDGE` | 12,330 | 22.2 | 33.9 | +0.0328 | **+0.1845** | 78.9% | 462.5 |
| `tandem_prod_el10_fb25_p325_clv50` | `REG_QUANTILE` | 12,330 | 21.2 | 34.3 | +0.0133 | **+0.1818** | 80.9% | 461.3 |
| `tandem_prod_el10_fb25_p325_clv50` | `REG_HGBR` | 12,330 | 22.2 | 34.0 | +0.0260 | **+0.1670** | 80.2% | 464.6 |
| `vwap_align_el15_fb25_p345_clv65` | `REG_RIDGE` | 4,947 | 25.9 | 38.4 | +0.0238 | **+0.1777** | 75.6% | 480.6 |
| `vwap_align_el15_fb25_p345_clv65` | `REG_QUANTILE` | 4,947 | 24.9 | 38.8 | +0.0021 | **+0.1845** | 80.5% | 487.7 |
| `vwap_align_el15_fb25_p345_clv65` | `REG_HGBR` | 4,947 | 25.8 | 38.5 | +0.0207 | **+0.1538** | 80.8% | 479.6 |

---

## 3. Top Physical Feature Drivers Across Every Stream (`Ridge bps per 1-SD shift`)

- **`avwap_flag_el10_fb35_p335_clv65`**: `atr_pct`: `+4.84`, `open_to_trigger_pct`: `+4.50`, `contr_bars`: `-3.94`, `is_flag`: `+2.70`, `contr_range_atr`: `+2.38`, `rvol`: `+2.18`, `pole_height_pct`: `+1.93`, `avwap_dist_atr`: `-1.44`
- **`data_tuned_el10_fb25_p340_clv65`**: `atr_pct`: `+5.34`, `bar_body_pct`: `+3.79`, `contr_bars`: `-3.10`, `contr_range_atr`: `+2.63`, `pole_height_pct`: `+2.20`, `mins_from_open`: `+1.86`, `rvol`: `+1.55`, `seq`: `+1.20`
- **`e10_el15_fb25_p345_clv75`**: `pole_height_pct`: `+4.31`, `atr_pct`: `+3.74`, `bar_body_pct`: `+3.46`, `contr_range_atr`: `+2.19`, `mins_from_open`: `+2.17`, `contr_retrace_pct`: `-1.84`, `avwap_dist_atr`: `-1.61`, `open_to_trigger_pct`: `+1.50`
- **`effort_res_el15_fb25_p340_clv55`**: `pole_height_pct`: `+5.03`, `atr_pct`: `+3.84`, `is_flag`: `-3.06`, `pole_bars`: `+2.51`, `avwap_dist_atr`: `-2.34`, `bar_body_pct`: `+2.09`, `mins_from_open`: `+1.81`, `contr_bars`: `-1.66`
- **`flag_early_el5_fb25_p345_clv55`**: `atr_pct`: `+4.47`, `bar_body_pct`: `+4.31`, `pole_height_pct`: `+2.83`, `contr_bars`: `-2.67`, `contr_range_atr`: `+2.32`, `mins_from_open`: `+1.84`, `open_to_trigger_pct`: `+1.64`, `pole_bars`: `+1.54`
- **`h0_el0_fb0_p30_clv75`**: `atr_pct`: `+4.20`, `pole_height_pct`: `+3.65`, `bar_body_pct`: `+2.86`, `contr_range_atr`: `+2.72`, `mins_from_open`: `+2.46`, `contr_bars`: `-2.25`, `open_to_trigger_pct`: `+1.62`, `pole_bars`: `+1.41`
- **`tandem_prod_el10_fb25_p325_clv50`**: `pole_height_pct`: `+3.39`, `atr_pct`: `+2.81`, `avwap_dist_atr`: `-2.01`, `is_flag`: `+1.44`, `mins_from_open`: `+1.43`, `bar_body_pct`: `+1.27`, `open_to_trigger_pct`: `+1.27`, `rvol`: `+1.25`
- **`vwap_align_el15_fb25_p345_clv65`**: `atr_pct`: `+4.52`, `contr_range_atr`: `+3.79`, `pole_height_pct`: `+3.20`, `bar_body_pct`: `+3.04`, `contr_bars`: `-3.02`, `is_flag`: `-2.47`, `pole_bars`: `+1.98`, `avwap_dist_atr`: `-1.95`

### Qualitative Interpretation of Regression Weights
- **`atr_pct` (`+2.8 to +5.3 bps`) & `pole_height_pct` (`+1.9 to +5.0 bps`)**: Dominant positive predictors across ALL 8 streams — volatile equities coming off larger institutional poles travel substantially farther post-breakout.
- **`contr_bars` (`-1.7 to -3.9 bps`) & `contr_retrace_pct` (`-1.8 bps`)**: Consistent negative weights — tight, short consolidation flags (`2–3` bars, shallow pullbacks) expand dramatically better than sluggish `4–5` bar flags.
- **`avwap_dist_atr` (`-1.4 to -2.3 bps`)**: Signals triggered *closer* to anchored VWAP still have fuel left; triggers already extended far past AVWAP show smaller remaining MFE.
- **`bar_body_pct` & `open_to_trigger_pct` (`+1.3 to +4.5 bps`)**: Stronger active breakout thrust predicts continuation momentum rather than immediate mean reversion.

---

## 4. Trackwise Scoring Matrix Across Walk-Forward Regressions (Top-5 Gated Streams × 3 Reg Families)

> **Why Track Ranking Combines P&L + Accuracy (`AccuScore`)**: Raw P&L alone can over-rank volatile low-win-rate strategies (e.g. `11%–17%` WR chasing 1 outlier spike per week) while underrating steady compounders (`26%–41%` WR with hundreds of winning trades and `4–5/6` green days). Below, tracks are ordered by **`AccuScore`**, weighting Net P&L alongside Win Rate, Profitable Trade Count (`Wins`), Green-Day consistency, Delayed retention, and low Top-1-Day spike dependence (`Top1%`).

| Accu# | Raw# | Profile | Track | Pos Cfgs (P/D) | Post Avg P | Post Avg D | Post Wins / Tr (WR%) | Net/Tr | Grn/6 | Top1-Day% | Pre Avg P (WR%) | **Effort_Res+Ridge+Lin (P / D, WR%)** | AccuScore |
|---:|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **1** | #2 | `v2` | `volatility_expansion_ATM` | 30/30 (27) | **+₹80,208** | +₹39,232 | 383/1901 (**20.2%**) | ₹+42 | 5.1/6 | 40% | +₹102,022 (30.2%) | +₹157,269 / +₹98,007 (17.0%) | **+82.5** |
| **2** | #5 | `v1` | `fast_momentum_ATM` | 30/30 (25) | **+₹64,294** | +₹27,778 | 545/1712 (**31.9%**) | ₹+38 | 4.3/6 | 39% | +₹84,224 (35.5%) | +₹74,440 / +₹13,203 (33.8%) | **+78.5** |
| **3** | #3 | `v2` | `volatility_expansion_ratchet_ATM` | 30/30 (29) | **+₹73,728** | +₹36,987 | 411/1918 (**21.4%**) | ₹+38 | 4.5/6 | 42% | +₹99,520 (36.5%) | +₹123,890 / +₹87,218 (20.1%) | **+70.1** |
| **4** | #1 | `v2` | `volatility_expansion_ratchet_runner_ATM` | 30/30 (29) | **+₹80,477** | +₹44,451 | 365/1839 (**19.8%**) | ₹+44 | 4.2/6 | 52% | +₹101,419 (35.5%) | +₹131,641 / +₹81,216 (20.7%) | **+64.8** |
| **5** | #4 | `v2` | `structural_convexity_runner_ATM` | 30/30 (28) | **+₹68,498** | +₹45,228 | 388/1512 (**25.6%**) | ₹+45 | 3.9/6 | 54% | +₹94,025 (38.5%) | +₹90,297 / +₹91,337 (26.3%) | **+63.1** |
| **6** | #6 | `v1` | `trend_pullback_runner_ATM` | 30/30 (27) | **+₹56,235** | +₹24,925 | 421/1825 (**23.1%**) | ₹+31 | 4.2/6 | 45% | +₹89,189 (39.9%) | +₹55,045 / +₹23,121 (23.1%) | **+51.8** |
| **7** | #7 | `v1` | `trend_pullback_ATM` | 30/30 (24) | **+₹52,722** | +₹18,853 | 441/1740 (**25.4%**) | ₹+30 | 4.0/6 | 50% | +₹82,516 (40.8%) | +₹49,794 / +₹18,660 (25.6%) | **+47.8** |
| **8** | #11 | `v2` | `structural_convexity_ATM` | 23/30 (19) | **+₹31,551** | +₹13,733 | 373/1007 (**37.1%**) | ₹+31 | 3.9/6 | 48% | +₹85,534 (42.1%) | +₹61,660 / +₹41,784 (35.6%) | **+38.0** |
| **9** | #10 | `v2` | `opening_thrust_convex_ATM` | 28/30 (26) | **+₹40,179** | +₹35,095 | 97/239 (**40.4%**) | ₹+168 | 4.4/6 | 45% | +₹38,596 (49.0%) | +₹70,730 / +₹70,725 (39.8%) | **+34.9** |
| **10** | #13 | `v1` | `fast_momentum_OTM` | 27/30 (19) | **+₹30,102** | +₹6,506 | 576/1861 (**31.0%**) | ₹+16 | 4.0/6 | 50% | +₹54,454 (36.4%) | +₹64,611 / +₹33,945 (32.4%) | **+30.6** |
| **11** | #8 | `v2` | `opening_thrust_convex_runner_ATM` | 24/30 (22) | **+₹41,218** | +₹36,122 | 84/268 (**31.5%**) | ₹+154 | 4.5/6 | 48% | +₹26,520 (43.7%) | +₹71,769 / +₹62,059 (36.4%) | **+28.0** |
| **12** | #12 | `v2` | `adaptive_regime_ATM` | 24/30 (7) | **+₹30,181** | -₹17,887 | 492/1523 (**32.3%**) | ₹+20 | 3.8/6 | 47% | +₹91,484 (38.0%) | +₹68,513 / +₹8,452 (31.6%) | **+25.8** |
| **13** | #9 | `v2` | `trend_pullback_v2_runner_ITM1` | 29/30 (16) | **+₹40,281** | -₹4,711 | 328/1523 (**21.5%**) | ₹+26 | 3.3/6 | 64% | +₹66,468 (34.1%) | +₹64,590 / +₹21,861 (22.1%) | **+22.1** |
| **14** | #14 | `v2` | `adaptive_regime_ratchet_runner_ATM` | 24/30 (10) | **+₹25,631** | -₹14,209 | 380/1688 (**22.5%**) | ₹+15 | 2.9/6 | 56% | +₹90,820 (37.3%) | +₹48,398 / -₹5,534 (23.1%) | **+12.5** |
| **15** | #15 | `v2` | `trend_pullback_v2_ITM1` | 22/30 (4) | **+₹18,900** | -₹20,202 | 373/1395 (**26.7%**) | ₹+14 | 3.5/6 | 55% | +₹79,645 (36.1%) | +₹68,878 / +₹40,469 (26.1%) | **+12.3** |
| **16** | #16 | `v1` | `trend_pullback_OTM` | 22/30 (10) | **+₹18,131** | -₹7,336 | 486/1883 (**25.8%**) | ₹+10 | 3.5/6 | 47% | +₹56,801 (42.6%) | +₹61,578 / +₹35,421 (27.0%) | **+12.2** |
| **17** | #17 | `v1` | `trend_pullback_runner_OTM` | 24/30 (12) | **+₹16,461** | -₹7,573 | 456/1942 (**23.5%**) | ₹+8 | 3.6/6 | 47% | +₹61,698 (41.4%) | +₹43,923 / +₹22,871 (24.2%) | **+10.6** |
| **18** | #18 | `v2` | `adaptive_regime_ratchet_ATM` | 22/30 (2) | **+₹10,421** | -₹27,044 | 457/1706 (**26.8%**) | ₹+6 | 3.2/6 | 53% | +₹99,999 (38.5%) | +₹24,621 / -₹6,277 (26.9%) | **+6.4** |
| **19** | #19 | `v1` | `fast_momentum_ITM` | 18/30 (6) | **+₹6,701** | -₹21,653 | 413/1373 (**30.1%**) | ₹+5 | 3.2/6 | 59% | +₹75,454 (35.3%) | +₹25,773 / -₹19,464 (32.7%) | **+4.4** |
| **20** | #20 | `v1` | `trend_pullback_runner_ITM` | 14/30 (3) | **+₹3,480** | -₹31,607 | 325/1495 (**21.7%**) | ₹+2 | 3.4/6 | 58% | +₹66,392 (35.8%) | +₹6,760 / -₹18,794 (22.0%) | **+1.9** |
| **21** | #21 | `v1` | `trend_pullback_ITM` | 12/30 (4) | **-₹3,475** | -₹33,555 | 337/1393 (**24.2%**) | ₹-2 | 2.7/6 | 59% | +₹74,662 (36.8%) | +₹10,113 / -₹15,607 (24.4%) | **-3.6** |
| **22** | #22 | `v2` | `micro_chandelier_runner_ITM1` | 17/30 (0) | **-₹3,502** | -₹42,542 | 374/1873 (**19.9%**) | ₹-2 | 3.4/6 | 41% | +₹68,073 (34.6%) | +₹18,072 / -₹21,174 (20.2%) | **-4.2** |
| **23** | #23 | `v2` | `micro_chandelier_ITM1` | 13/30 (0) | **-₹3,842** | -₹47,827 | 406/1918 (**21.2%**) | ₹-2 | 3.2/6 | 47% | +₹82,720 (37.1%) | +₹22,680 / -₹20,102 (22.5%) | **-4.3** |

### Regression Family Sensitivity Per Track (`Top-5 Clean Gated Streams` Post-Expiry Mean)

| Accu# | Track | `FIXED` AvgP (WR%) | `REG_RIDGE` AvgP (WR%) | `REG_QUANTILE` AvgP (WR%) | `REG_HGBR` AvgP (WR%) | Best Family |
|---:|---|---:|---:|---:|---:|---|
| 1 | `volatility_expansion_ATM` | +₹66,822 (11.5%) | +₹78,762 (19.2%) | +₹73,389 (21.9%) | +₹88,472 (19.4%) | **`REG_HGBR`** |
| 2 | `fast_momentum_ATM` | +₹85,027 (24.8%) | +₹61,068 (31.1%) | +₹59,782 (33.2%) | +₹72,031 (31.2%) | **`FIXED`** |
| 3 | `volatility_expansion_ratchet_ATM` | +₹79,639 (18.6%) | +₹75,745 (21.0%) | +₹67,734 (22.4%) | +₹77,704 (20.9%) | **`FIXED`** |
| 4 | `volatility_expansion_ratchet_runner_ATM` | +₹87,620 (20.0%) | +₹82,446 (19.8%) | +₹79,070 (19.9%) | +₹79,916 (19.8%) | **`FIXED`** |
| 5 | `structural_convexity_runner_ATM` | +₹73,420 (26.2%) | +₹66,948 (25.6%) | +₹67,725 (25.6%) | +₹70,820 (25.7%) | **`FIXED`** |
| 6 | `trend_pullback_runner_ATM` | +₹56,781 (23.2%) | +₹55,965 (23.0%) | +₹56,375 (23.1%) | +₹56,364 (23.1%) | **`FIXED`** |
| 7 | `trend_pullback_ATM` | +₹47,588 (25.2%) | +₹55,188 (25.3%) | +₹48,619 (25.5%) | +₹54,360 (25.3%) | **`REG_RIDGE`** |
| 8 | `structural_convexity_ATM` | +₹3,666 (32.3%) | +₹33,228 (36.7%) | +₹25,864 (37.8%) | +₹35,561 (36.7%) | **`REG_HGBR`** |
| 9 | `opening_thrust_convex_ATM` | +₹41,585 (35.6%) | +₹39,639 (39.4%) | +₹38,274 (41.1%) | +₹42,624 (40.8%) | **`REG_HGBR`** |
| 10 | `fast_momentum_OTM` | +₹52,319 (25.0%) | +₹33,917 (30.2%) | +₹23,857 (32.6%) | +₹32,534 (30.2%) | **`FIXED`** |
| 11 | `opening_thrust_convex_runner_ATM` | +₹44,178 (31.9%) | +₹39,754 (31.5%) | +₹43,488 (31.8%) | +₹40,411 (31.4%) | **`FIXED`** |
| 12 | `adaptive_regime_ATM` | +₹24,187 (29.1%) | +₹30,329 (31.2%) | +₹21,824 (34.2%) | +₹38,390 (31.6%) | **`REG_HGBR`** |
| 13 | `trend_pullback_v2_runner_ITM1` | +₹45,608 (21.6%) | +₹41,609 (21.6%) | +₹38,161 (21.5%) | +₹41,073 (21.5%) | **`FIXED`** |
| 14 | `adaptive_regime_ratchet_runner_ATM` | +₹30,216 (22.7%) | +₹24,695 (22.5%) | +₹26,614 (22.6%) | +₹25,584 (22.5%) | **`FIXED`** |
| 15 | `trend_pullback_v2_ITM1` | +₹22,264 (24.0%) | +₹21,540 (26.3%) | +₹21,767 (27.6%) | +₹13,393 (26.2%) | **`FIXED`** |
| 16 | `trend_pullback_OTM` | +₹26,922 (25.7%) | +₹19,752 (25.7%) | +₹14,563 (26.0%) | +₹20,077 (25.6%) | **`FIXED`** |
| 17 | `trend_pullback_runner_OTM` | +₹19,449 (23.6%) | +₹17,012 (23.5%) | +₹15,784 (23.5%) | +₹16,585 (23.5%) | **`FIXED`** |
| 18 | `adaptive_regime_ratchet_ATM` | +₹24,203 (26.5%) | +₹8,013 (26.2%) | +₹9,095 (28.0%) | +₹14,155 (26.2%) | **`FIXED`** |
| 19 | `fast_momentum_ITM` | +₹3,629 (22.8%) | +₹6,425 (29.4%) | +₹4,255 (31.3%) | +₹9,424 (29.5%) | **`REG_HGBR`** |
| 20 | `trend_pullback_runner_ITM` | +₹3,235 (21.7%) | +₹3,670 (21.7%) | +₹2,517 (21.7%) | +₹4,252 (21.8%) | **`REG_HGBR`** |
| 21 | `trend_pullback_ITM` | +₹5,546 (23.8%) | -₹1,062 (24.2%) | -₹7,505 (24.3%) | -₹1,858 (24.2%) | **`FIXED`** |
| 22 | `micro_chandelier_runner_ITM1` | -₹4,347 (19.8%) | -₹3,539 (20.0%) | -₹4,641 (19.9%) | -₹2,326 (19.9%) | **`REG_HGBR`** |
| 23 | `micro_chandelier_ITM1` | -₹6,002 (20.7%) | -₹5,043 (21.1%) | -₹5,634 (21.3%) | -₹848 (21.2%) | **`REG_HGBR`** |
