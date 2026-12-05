# Executive Summary: Scoring Audit, Volume/VWAP Tandem, Parametric Regressions & Live Greeks

> **Scope**: Complete qualitative + quantitative synthesis across `16` spot sessions (`Nov 09 – Dec 02, 2026`), `12` full option sessions (`6` Pre-Expiry `Nov 16–23` + `6` Post-Expiry `Nov 25–Dec 02`), `13` Part 1 scoring variants, `104` Groups 1–4 parameter/scaling combinations, and `260` Group 5 live-Greeks combinations across all `23` active tracks.
> **Granular Reports**: [`part1_scoring_audit.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/cycle1_scoring_and_greeks/scoring_alpha_research/part1_scoring_audit.md) | [`part1_volume_vwap_ablation.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/cycle1_scoring_and_greeks/scoring_alpha_research/part1_volume_vwap_ablation.md) | [`part2_regression_models.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/cycle1_scoring_and_greeks/scoring_alpha_research/part2_regression_models.md) | [`part2_track_scaling_matrix.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/cycle1_scoring_and_greeks/scoring_alpha_research/part2_track_scaling_matrix.md) | [`part2_greeks_contrast_nov30_dec02.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/cycle1_scoring_and_greeks/scoring_alpha_research/part2_greeks_contrast_nov30_dec02.md)

---

## 1. What We Expected vs. What the Data Actually Showed

| Hypothesis Tested | Expectation Going In | Verified Outcome in Data | Strategic Action |
|---|---|---|---|
| **Standalone Scoring Audit (`1A`)** | Breakout triggers lag spot while option premiums lag spot slightly (`Paper` advantage) | Confirmed: `E10` misses `57.8%` of major 30m movers & fires late on `38.0%`; option Asks rise `+0.13%` by `+500ms`, `+2.38%` by `+60s` (`+4.38%` Pre) | Replace rigid `CLV`/`RoV` walls with tick-flow effort; add `600s` stall-exit awareness carefully |
| **Volume × Price Tandem (`1B`)** | Joint scoring without hard gates might beat gated binary scoring | **`P1_EFFORT_RES_GATED`** won **#1 Post-Expiry** (`+₹1,436,670 P / +₹692,793 D`, **2.92× baseline Delayed!**), **but EVERY `RAW` variant failed without `ATR/Spread` + `Cap3`** | Adopt **Signed Tick Flow (`Effort_Res`)**, KEEP `ATR/Spread 2.0x` + `Cap3` post-gates! Retire `AVWAP_FLAG` |
| **Walk-Forward Regressions (`2.1`)** | Causal features can predict remaining move, winner `q80` MAE, & peak time | Positive OOS correlation (`+0.16 to +0.20`) & exact `79.4%–80.9%` SL survival; **`REG_RIDGE`** (`+₹3.29M` 12d on Effort_Res) & **`REG_HGBR`** (`+56%` Delayed on `E10`) shone | Use `REG_RIDGE` / `REG_HGBR` **only** on clean gated streams; never widen targets on noisy streams |
| **Assumed vs. Live Greeks (`2.2`–`2.3`)** | BS Assumed Delta works pre-Nov 30; Live Delta + Avg Neighbor Gamma improves exits | Assumed Delta achieved **`0.010` MAE on ATM**! On `Nov 30–Dec 02` (`~28 DTE`), low Gamma (`0.0042`) yielded modest gains: lifted `REG_HGBR` mean (`+32%`) & `E10` (`+₹453k` vs `+₹381k`), with `G4_SYM` besting `G3_BELOW` on PE symmetry | Keep BS Assumed Delta for historical Pre-Expiry backtests; use Live Delta + ITM-Symmetric Gamma (`G4`) as DTE tightens (`< 10 DTE`) |

---

## 2. Top 12 Post-Expiry Configurations (`Nov 25 – Dec 02` Ranked, `Nov 16 – Nov 23` Pre-Expiry Verified)

| Post# | Config (`Exp__Params__Scale`) | Post Paper (6d) | Post Delayed (6d) | Pre Paper (6d) | Pre Delayed (6d) | **12d Combined (P / D)** |
|---:|---|---:|---:|---:|---:|---:|
| 1 | `P1_EFFORT_RES_GATED__FIXED__G0_LINEAR` | **+₹1,436,670** | **+₹692,793** | +₹1,769,747 | +₹1,584,052 | **+₹3,206,417** / +₹2,276,845 |
| 2 | `P1_EFFORT_RES_GATED__REG_RIDGE__G0_LINEAR` | **+₹1,415,045** | **+₹643,398** | +₹1,873,628 | +₹1,671,280 | **+₹3,288,673** / +₹2,314,678 |
| 3 | `P1_EFFORT_RES_GATED__REG_HGBR__G1_ASSUMED_DELTA` | **+₹1,407,849** | **+₹604,187** | +₹1,829,001 | +₹1,631,291 | **+₹3,236,850** / +₹2,235,478 |
| 4 | `P1_EFFORT_RES_GATED__FIXED__G1_ASSUMED_DELTA` | **+₹1,337,751** | **+₹691,184** | +₹1,814,776 | +₹1,606,257 | **+₹3,152,527** / +₹2,297,441 |
| 5 | `P1_EFFORT_RES_GATED__REG_HGBR__G0_LINEAR` | **+₹1,298,824** | **+₹549,006** | +₹1,863,346 | +₹1,680,225 | **+₹3,162,170** / +₹2,229,231 |
| 6 | `P1_EFFORT_RES_GATED__REG_RIDGE__G1_ASSUMED_DELTA` | **+₹1,244,135** | **+₹534,917** | +₹1,867,769 | +₹1,627,113 | **+₹3,111,904** / +₹2,162,030 |
| 7 | `P1_EFFORT_RES_GATED__REG_QUANTILE__G1_ASSUMED_DELTA` | **+₹1,174,033** | **+₹420,219** | +₹1,875,350 | +₹1,663,152 | **+₹3,049,384** / +₹2,083,371 |
| 8 | `P1_TANDEM_PROD_GATED__REG_HGBR__G1_ASSUMED_DELTA` | **+₹1,156,966** | **+₹313,042** | +₹2,008,268 | +₹1,690,440 | **+₹3,165,233** / +₹2,003,482 |
| 9 | `P1_TANDEM_PROD_GATED__REG_RIDGE__G1_ASSUMED_DELTA` | **+₹1,149,439** | **+₹304,444** | +₹2,040,074 | +₹1,708,874 | **+₹3,189,514** / +₹2,013,319 |
| 10 | `P1_EFFORT_RES_GATED__REG_QUANTILE__G0_LINEAR` | **+₹1,138,305** | **+₹359,212** | +₹1,826,024 | +₹1,626,240 | **+₹2,964,329** / +₹1,985,452 |
| 11 | `P1_TANDEM_PROD_GATED__REG_QUANTILE__G1_ASSUMED_DELTA` | **+₹1,112,326** | **+₹310,322** | +₹2,041,244 | +₹1,725,429 | **+₹3,153,570** / +₹2,035,751 |
| 12 | `P1_TANDEM_PROD_GATED__REG_QUANTILE__G0_LINEAR` | **+₹1,062,136** | **+₹225,473** | +₹2,022,053 | +₹1,705,013 | **+₹3,084,189** / +₹1,930,486 |
| **#22** | `P1_BASE_E10__FIXED__G0_LINEAR` *(Baseline)* | **+₹870,562** | **+₹236,937** | +₹1,987,056 | +₹1,767,739 | **+₹2,857,618** / +₹2,004,676 |

---

## 3. Master Accuracy-Weighted Track Matrix Across All `104` Experiments (Post-Expiry Ranked)

> **Why Track Ranking Combines P&L + Accuracy (`AccuScore`)**: Raw P&L alone can over-rank volatile low-win-rate strategies (e.g. `11%–17%` WR chasing 1 outlier spike per week) while underrating steady compounders (`26%–41%` WR with hundreds of winning trades and `4–5/6` green days). Below, tracks are ordered by **`AccuScore`**, weighting Net P&L alongside Win Rate, Profitable Trade Count (`Wins`), Green-Day consistency, Delayed retention, and low Top-1-Day spike dependence (`Top1%`).

| Accu# | Raw# | Profile | Track | Pos Cfgs (P/D) | Post Avg P | Post Avg D | Post Wins / Tr (WR%) | Net/Tr | Grn/6 | Top1-Day% | Pre Avg P (WR%) | **Best #1 Overall (P / D, WR%)** | AccuScore |
|---:|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **1** | #1 | `v2` | `opening_thrust_convex_ATM` | 84/104 (82) | **+₹31,744** | +₹27,371 | 91/231 (**39.2%**) | ₹+137 | 4.2/6 | 45% | +₹39,108 (44.8%) | +₹70,926 / +₹59,013 (41.4%) | **+24.6** |
| **2** | #2 | `v2` | `opening_thrust_convex_runner_ATM` | 69/104 (58) | **+₹30,914** | +₹26,693 | 88/288 (**30.7%**) | ₹+107 | 4.2/6 | 46% | +₹26,786 (41.6%) | +₹77,310 / +₹69,808 (36.1%) | **+19.8** |
| **3** | #3 | `v2` | `structural_convexity_runner_ATM` | 77/104 (67) | **+₹29,505** | +₹9,707 | 411/1662 (**24.8%**) | ₹+18 | 2.9/6 | 67% | +₹98,448 (37.4%) | +₹90,680 / +₹85,958 (26.7%) | **+17.4** |
| **4** | #4 | `v1` | `fast_momentum_ATM` | 76/104 (56) | **+₹16,402** | -₹14,135 | 527/1797 (**29.3%**) | ₹+9 | 3.4/6 | 57% | +₹80,119 (34.2%) | +₹99,290 / +₹13,626 (24.7%) | **+11.2** |
| **5** | #5 | `v2` | `structural_convexity_ATM` | 63/104 (53) | **+₹11,613** | +₹3,409 | 330/895 (**36.8%**) | ₹+13 | 3.1/6 | 59% | +₹93,987 (40.5%) | -₹9,040 / +₹57,222 (36.0%) | **+10.3** |
| **6** | #6 | `v2` | `volatility_expansion_ratchet_runner_ATM` | 65/104 (49) | **+₹9,973** | -₹27,112 | 397/2129 (**18.6%**) | ₹+5 | 2.9/6 | 70% | +₹96,162 (34.1%) | +₹141,626 / +₹95,947 (20.9%) | **+3.9** |
| **7** | #7 | `v2` | `volatility_expansion_ATM` | 64/104 (45) | **+₹2,345** | -₹35,007 | 357/2093 (**17.0%**) | ₹+1 | 3.3/6 | 60% | +₹96,251 (28.5%) | +₹153,612 / +₹131,918 (12.1%) | **+1.0** |
| **8** | #8 | `v2` | `volatility_expansion_ratchet_ATM` | 64/104 (47) | **-₹1,227** | -₹38,365 | 429/2207 (**19.4%**) | ₹-1 | 3.3/6 | 61% | +₹94,138 (34.7%) | +₹147,747 / +₹89,202 (19.4%) | **-1.5** |
| **9** | #9 | `v1` | `trend_pullback_ATM` | 65/104 (38) | **-₹3,270** | -₹33,796 | 455/1835 (**24.8%**) | ₹-2 | 2.9/6 | 66% | +₹81,431 (39.6%) | +₹51,831 / +₹4,751 (26.8%) | **-3.3** |
| **10** | #10 | `v1` | `trend_pullback_runner_ATM` | 65/104 (48) | **-₹4,454** | -₹36,386 | 458/2085 (**22.0%**) | ₹-2 | 3.2/6 | 63% | +₹88,272 (38.3%) | +₹60,316 / +₹17,088 (23.6%) | **-4.9** |
| **11** | #11 | `v1` | `fast_momentum_OTM` | 56/104 (34) | **-₹7,290** | -₹31,490 | 579/2004 (**28.9%**) | ₹-4 | 2.9/6 | 63% | +₹50,956 (34.8%) | +₹114,441 / +₹84,483 (26.1%) | **-6.5** |
| **12** | #12 | `v2` | `adaptive_regime_ATM` | 45/104 (11) | **-₹22,613** | -₹57,750 | 453/1478 (**30.7%**) | ₹-15 | 2.6/6 | 65% | +₹79,645 (36.6%) | +₹31,476 / -₹2,200 (35.2%) | **-19.4** |
| **13** | #14 | `v1` | `trend_pullback_OTM` | 41/104 (18) | **-₹24,542** | -₹49,901 | 515/2034 (**25.3%**) | ₹-12 | 2.6/6 | 66% | +₹55,148 (41.3%) | +₹65,630 / +₹27,133 (27.1%) | **-24.3** |
| **14** | #13 | `v2` | `trend_pullback_v2_runner_ITM1` | 52/104 (23) | **-₹24,332** | -₹63,853 | 330/1617 (**20.4%**) | ₹-15 | 2.2/6 | 77% | +₹54,678 (33.1%) | +₹77,976 / +₹21,361 (22.3%) | **-28.3** |
| **15** | #15 | `v1` | `trend_pullback_runner_OTM` | 41/104 (17) | **-₹29,213** | -₹56,099 | 507/2241 (**22.6%**) | ₹-13 | 2.7/6 | 63% | +₹62,453 (40.0%) | +₹58,290 / +₹31,886 (24.3%) | **-31.5** |
| **16** | #16 | `v2` | `trend_pullback_v2_ITM1` | 32/104 (7) | **-₹33,624** | -₹62,053 | 337/1297 (**25.9%**) | ₹-26 | 2.3/6 | 71% | +₹61,390 (35.2%) | +₹94,315 / +₹50,497 (27.2%) | **-32.7** |
| **17** | #18 | `v2` | `adaptive_regime_ratchet_ATM` | 35/104 (7) | **-₹44,179** | -₹77,323 | 453/1740 (**26.0%**) | ₹-25 | 2.2/6 | 69% | +₹82,864 (37.4%) | +₹39,843 / +₹6,979 (30.5%) | **-42.9** |
| **18** | #17 | `v2` | `adaptive_regime_ratchet_runner_ATM` | 38/104 (14) | **-₹43,910** | -₹77,782 | 394/1822 (**21.6%**) | ₹-24 | 2.0/6 | 76% | +₹78,598 (35.9%) | +₹46,986 / +₹13,920 (23.3%) | **-49.0** |
| **19** | #19 | `v1` | `fast_momentum_ITM` | 24/104 (8) | **-₹53,767** | -₹78,285 | 392/1434 (**27.3%**) | ₹-37 | 1.9/6 | 77% | +₹61,603 (32.9%) | +₹12,268 / -₹39,840 (23.0%) | **-50.3** |
| **20** | #20 | `v1` | `trend_pullback_ITM` | 17/104 (6) | **-₹59,845** | -₹87,557 | 339/1445 (**23.5%**) | ₹-41 | 1.6/6 | 80% | +₹57,552 (35.5%) | -₹10,948 / -₹41,539 (23.9%) | **-62.7** |
| **21** | #21 | `v1` | `trend_pullback_runner_ITM` | 18/104 (5) | **-₹72,958** | -₹107,293 | 354/1735 (**20.4%**) | ₹-42 | 2.1/6 | 79% | +₹53,470 (34.0%) | -₹4,714 / -₹40,327 (21.6%) | **-85.0** |
| **22** | #22 | `v2` | `micro_chandelier_runner_ITM1` | 23/104 (0) | **-₹102,597** | -₹141,153 | 393/2154 (**18.2%**) | ₹-48 | 1.8/6 | 76% | +₹53,551 (32.9%) | +₹10,808 / -₹23,223 (19.6%) | **-130.0** |
| **23** | #23 | `v2` | `micro_chandelier_ITM1` | 17/104 (0) | **-₹111,563** | -₹154,114 | 428/2221 (**19.3%**) | ₹-50 | 1.6/6 | 75% | +₹64,672 (34.8%) | +₹16,001 / -₹20,872 (20.7%) | **-135.7** |

---

## 4. Recommended Live Portfolio Construction (P&L + Win-Rate Consistency)

Because single-day outlier tracks (`volatility_expansion_ATM`, `11%–17%` WR, `70%+` top-1-day dependency) reverse sharply on choppy Delayed days, prioritizing **`AccuScore` Champions** (`WR >= 24%`, hundreds of wins, high Delayed retention) creates a far smoother equity curve:
1. **High-Accuracy Morning Anchor**: `opening_thrust_convex_ATM` / `opening_thrust_convex_runner_ATM` (`39.2%` / `30.7%` WR, `+₹31k` AvgP / `+₹27k` AvgD across ALL 104 configs — `86%+` Delayed retention).
2. **Core All-Day Compounders**: `structural_convexity_runner_ATM` (`24.8%` WR, `411` wins, `#1` Post-Expiry Delayed consistency `+₹86k` on Effort_Res) + `fast_momentum_ATM` (`29.3%` WR, `527` wins, `+₹99.3k` Post on Effort_Res).
3. **OTM Convexity Sleeve (Gated Signals Only)**: `fast_momentum_OTM` (`+₹114.4k` P / `+₹84.5k` D, `469` wins, `26.1%` WR under `P1_EFFORT_RES_GATED`; note OTM needs signal gating, dropping `-₹7.3k` avg when fed unfiltered `RAW` spam!).
4. **Pure Runner Upside (Small Cap)**: `volatility_expansion_ratchet_runner_ATM` (`+₹141.6k` P / `+₹95.9k` D, `20.9%` WR on Effort_Res; strong upside once filtered cleanly).
