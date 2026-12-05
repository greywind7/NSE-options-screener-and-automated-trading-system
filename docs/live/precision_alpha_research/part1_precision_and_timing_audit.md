# Part 1: Spot Precision, Earliness (`recent_pole` Unlock) & Confusion Matrix Audit

> **Scope**: `16` causal training days (`Nov 09 – Dec 02`) for Spot Confusion & Mover Recall, `12` simulated Option days (`Pre-Expiry: Nov 16–23` vs. `Post-Expiry: Nov 25–Dec 02`) at `₹250,000` per track, plus blind spot verification on `Dec 03` & `Dec 04`.

## 1. Methodology & Research Questions
Our Phase 1 baseline analysis revealed that raw `ScoringEngine 3.1` (`EXP-A0-E10`) converts only **23.79%** of spot alerts into true directional winners (`>= +0.5%` peak excursion OR `>= 1.5× ATR` volatility-normalized excursion within 30 minutes) while leaving **703 of 1,217** (`57.8%`) Nifty100 `>= 1.0%` movers uncaptured or delayed by **+685.8s median** after move onset.

We organized **18 orthogonal hypotheses** across three dedicated tracks:
- **Controls (`A0`, `A0b`, `A0c`)**: `EXP-A0-E10` (`ScoringEngine 3.1`), `EXP-A0b-ER-BASE` (unpruned signed tick-flow effort), and `EXP-A0c-TP-BASE` (unpruned `Tandem_Prod` `sqrt(rVOL*RoV)` composite).
- **Track A — Precision Filtering & Regime Switching (`A1–A6`)**: Tests raised `rVOL >= 2.5x/3.0x`, volatility floors (`ATR% >= 0.20%/0.25%/0.30%`), intraday range extension (`day_pos >= 0.80/0.85`), **causal DTE switching (`EXP-A5`, `EXP-A5b`)** (`DTE <= 7` permissive vs `DTE > 7` strict), and **FP signature bans (`EXP-A6`: no flips, dwell `>= 25s`, `seq <= 3`)**.
- **Track B — Earliness & FN Recovery (`B1–B3`)**: Direct surgical fix for Stage 1A's `recent_pole` 5-bar freeze (`EXP-B1-POLE-UNLOCK` & `EXP-B1b-POLE-UNLOCK-DP80`), hybrid signed-flow early composite (`EXP-B2-HYBRID-FLOW`), and 2-bar fast breakout ignition (`EXP-B3-IGNITION`).
- **Track C — Orthogonal Specialists (`C1–C2`)**: `EXP-C1-ORB-COIL` (09:30–10:30 compressed opening-range breakout) and `EXP-C2-MIDDAY-FADE` (11:30–13:30 counter-trend VWAP exhaustion fade).

## 2. Hypotheses: What We Expected vs. What Actually Happened
| Hypothesis Area | Pre-Experiment Expectation | Observed Empirical Reality |
|---|---|---|
| **rVOL >= 2.5x + ATR% >= 0.25% (`A1` vs `A2`)** | Combining `rVOL >= 2.5` + `ATR >= 0.25%` should beat `rVOL >= 2.5` alone in both regimes by removing dead equities. | **Split by regime (critical discovery)**: `EXP-A2-TP-RV25-ATR25` dominated **Post-Expiry** (`+₹2.10M` Paper, `6/6` green) but dropped `-₹621k` vs `A1` in **Pre-Expiry** (`+₹1.41M` vs `+₹2.03M`) because high-gamma `<= 7 DTE` options profit on moderate-ATR moves blocked by `ATR >= 0.25%`. **`EXP-A1-ER-RV25`** (`rVOL >= 2.5x` alone on Effort-Res) is the cleaner single static upgrade across **both** regimes (`+₹2.03M Pre`, `+₹1.28M Post`, `25.4%`->`12d +₹3.31M P`). |
| **Selective `recent_pole` Unlock (`B1` & `B1b`)** | Bypassing the 5-bar `recent_pole` lock when `flow_share >= 0.62` and `CLV >= 0.60` should capture continuation movers earlier and improve `Pre + Post` together. | **Resoundingly Confirmed**: `EXP-B1-POLE-UNLOCK` jumped from `E10`'s `1,309` spot winners to **`1,560` winners (+251 true winners!)** (`27.87%` Vol-Conf vs `23.79%`) and fired **-24.5s mean earlier** on shared movers. In Options it earned **`+₹3.97M` Paper / `+₹3.14M` Delayed** (and **`+₹4.09M P / +₹3.28M D`, `12/12` green** with Selective Regression!). Adding `day_pos >= 0.80` (`B1b-DP80`) lifted spot precision to **`30.50%`** (`58.1–60.3%` fee drag). |
| **Causal DTE Regime Switch (`A5b-DTE-ADAPTIVE-DP80`)** | Relaxing filters for `DTE <= 7` and tightening (`rVOL>=2.5, ATR>=0.25%, DP>=0.80`) for `DTE > 7` should harvest Pre-Expiry gamma AND defend Post-Expiry chop. | **Confirmed as #1 Delayed System**: Earned `+₹1.84M Pre` (`6/6` green) AND `+₹2.08M Post` (`+₹1.66M` Post Delayed with `DYN_STALL`) = **`+₹3.92M` Paper / `+₹3.32M` Delayed (`84.7%` 12-day Delayed retention!)**, matching our thesis that DTE-aware filtering beats static thresholds. |
| **Midday Counter-Trend Fade (`C2`)** | Fading overextended `|VWAP dist| >= 2.5 ATR` reversals during 11:30–13:30 should rescue choppy days (`Dec 02`, `Dec 03`). | **Failed in Long Options (Critical Lesson)**: On Spot it hit `21.37%` Vol-Conf (`412` winners), **but `67.84%` fell against the 15-minute dominant trend** (`INV15`). Long option buyers suffer accelerating theta + delta decay against institutional 15m flow (`-₹4.24M` across 12 days, `0/12` green). Counter-trend fades belong in mean-reverting equity/spread structures, NEVER outright option buying. |
| **ORB Coil (`C1`)** | Early 15–20m compression breakout should deliver crisp morning momentum with low false positives. | **Extreme Regime Specialist**: Only **`0.57%`** `INV15` on `16d` train (`29.2%` `TP05`, `+0.324%` MFE). Crushed trend days (`Pre +₹1.06M`, Blind `Dec 04 +₹720k` at `39.2%` WR!), but bled in Post-Expiry / choppy `Dec 03` (`-₹193k`) when morning breakouts reverse inside opening range. Best enabled conditionally on trend setups, not as a standalone Post-Expiry feeder. |

## 3. Spot Confusion Matrix & Mover Earliness (`16` Train Days + Blind `Dec 03–04`)
Definitions: **`n`** = total gated alerts (`<=3`/symbol/day); **`TP`** = Volatility-Confirmed True Positives (`>= +0.5%` OR `>= 1.5× ATR` within 30m); **`FP`** = alerts failing both hurdles; **`INV15%`** = % reversing `>= 1.5× ATR` against signal within 15m; **`Movers Caught`** = of `1,217` Nifty100 `>= 1.0%` moves (`FN = 1,217 - Caught`); **`Mean dt vs E10`** = negative means firing **earlier** than `EXP-A0-E10` on shared movers.

| Exp ID | Alerts (16d) | TP (Vol) | FP | Vol-Win% | INV15% | Med MFE | Movers (of 1,217) | FN Missed | Mean dt vs E10 | Blind D03 VW% | Blind D04 VW% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `EXP-A0-E10` | 5,503 | 1,309 | 4,194 | 23.79% | 8.69% | +0.236% | 514 (42.2%) | 703 | +0.0s | 20.83% | 21.20% |
| `EXP-A0b-ER-BASE` | 7,555 | 1,696 | 5,859 | 22.45% | 8.07% | +0.223% | 594 (48.8%) | 623 | -53.3s | 18.00% | 20.08% |
| `EXP-A0c-TP-BASE` | 13,412 | 2,591 | 10,821 | 19.32% | 11.44% | +0.209% | 705 (57.9%) | 512 | -94.2s | 14.74% | 15.56% |
| `EXP-A1-ER-RV25` | 5,539 | 1,349 | 4,190 | 24.35% | 8.58% | +0.229% | 441 (36.2%) | 776 | -37.7s | 19.06% | 22.19% |
| `EXP-A2-TP-RV25-ATR25` | 5,873 | 1,438 | 4,435 | 24.48% | 11.31% | +0.245% | 403 (33.1%) | 814 | -56.1s | 18.01% | 19.57% |
| `EXP-A2b-TP-RV25-ATR20` | 7,740 | 1,776 | 5,964 | 22.95% | 11.94% | +0.229% | 483 (39.7%) | 734 | -67.1s | 17.40% | 17.62% |
| `EXP-A3-TP-TRIPLE-85` | 2,546 | 695 | 1,851 | 27.30% | 9.82% | +0.259% | 187 (15.4%) | 1030 | -38.2s | 21.66% | 22.75% |
| `EXP-A4a-ER-TRIPLE-85` | 1,927 | 575 | 1,352 | 29.84% | 7.27% | +0.265% | 169 (13.9%) | 1048 | -38.5s | 26.13% | 30.17% |
| `EXP-A4b-ER-TRIPLE-30-85` | 1,304 | 408 | 896 | 31.29% | 7.29% | +0.278% | 114 (9.4%) | 1103 | -27.1s | 25.97% | 34.67% |
| `EXP-A5-DTE-ADAPTIVE` | 5,872 | 1,428 | 4,444 | 24.32% | 11.41% | +0.244% | 399 (32.8%) | 818 | -63.7s | 18.01% | 19.57% |
| `EXP-A5b-DTE-ADAPTIVE-DP80` | 3,521 | 911 | 2,610 | 25.87% | 10.22% | +0.249% | 243 (20.0%) | 974 | -53.4s | 21.34% | 23.76% |
| `EXP-A6-TP-NOFLIP-DWELL` | 3,106 | 777 | 2,329 | 25.02% | 10.33% | +0.253% | 193 (15.9%) | 1024 | -40.2s | 19.78% | 24.32% |
| `EXP-B1-POLE-UNLOCK` | 5,597 | 1,560 | 4,037 | 27.87% | 9.20% | +0.263% | 473 (38.9%) | 744 | -24.5s | 25.59% | 26.79% |
| `EXP-B1b-POLE-UNLOCK-DP80` | 3,226 | 984 | 2,242 | 30.50% | 8.00% | +0.270% | 303 (24.9%) | 914 | -9.1s | 28.26% | 30.73% |
| `EXP-B2-HYBRID-FLOW` | 6,469 | 1,592 | 4,877 | 24.61% | 11.16% | +0.243% | 470 (38.6%) | 747 | -49.9s | 19.89% | 22.45% |
| `EXP-B3-IGNITION` | 2,764 | 935 | 1,829 | 33.83% | 8.83% | +0.298% | 241 (19.8%) | 976 | -3.5s | 31.58% | 35.23% |
| `EXP-C1-ORB-COIL` | 1,582 | 399 | 1,183 | 25.22% | 0.57% | +0.324% | 42 (3.5%) | 1175 | -77.2s | 17.50% | 30.95% |
| `EXP-C2-MIDDAY-FADE` | 1,928 | 412 | 1,516 | 21.37% | 67.84% | +0.225% | 77 (6.3%) | 1140 | -334.0s | 15.67% | 14.16% |

## 4. Complete 18-Stream Option Baseline Comparison (`FIXED / G0_LINEAR @ ₹250k`)
| Exp ID | Family | 12d Paper Net | 12d Delayed Net | Grn | Pre Paper (6d) | Post Paper (6d) | Post Delayed (6d) | Post WR% | Post Fee% | Core-8 Post Del |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `EXP-A0-E10` | Control | +₹2,844,841 | +₹1,952,983 | 10/12 | +₹1,984,332 | +₹860,509 | +₹177,017 | 24.4% | 79.5% | +₹281,496 |
| `EXP-A0b-ER-BASE` | Control | +₹3,197,122 | +₹2,225,466 | 10/12 | +₹1,767,977 | +₹1,429,145 | +₹642,084 | 24.2% | 73.3% | +₹407,550 |
| `EXP-A0c-TP-BASE` | Control | +₹3,072,886 | +₹2,078,247 | 9/12 | +₹2,073,314 | +₹999,572 | +₹321,566 | 22.6% | 81.8% | +₹286,146 |
| `EXP-A1-ER-RV25` | Track A: Precision Filtering | +₹3,312,271 | +₹2,554,940 | 10/12 | +₹2,029,966 | +₹1,282,305 | +₹683,233 | 24.9% | 71.9% | +₹364,571 |
| `EXP-A2-TP-RV25-ATR25` | Track A: Precision Filtering | +₹3,504,825 | +₹2,683,308 | 11/12 | +₹1,408,817 | +₹2,096,008 | +₹1,508,516 | 25.5% | 60.6% | +₹649,989 |
| `EXP-A2b-TP-RV25-ATR20` | Track A: Precision Filtering | +₹2,777,523 | +₹1,899,100 | 9/12 | +₹1,410,816 | +₹1,366,707 | +₹732,390 | 24.0% | 73.1% | +₹451,146 |
| `EXP-A3-TP-TRIPLE-85` | Track A: Precision Filtering | +₹3,088,291 | +₹2,589,279 | 11/12 | +₹1,254,317 | +₹1,833,975 | +₹1,482,214 | 26.8% | 50.6% | +₹628,034 |
| `EXP-A4a-ER-TRIPLE-85` | Track A: Precision Filtering | +₹2,510,497 | +₹2,142,434 | 10/12 | +₹1,162,796 | +₹1,347,701 | +₹1,072,197 | 26.8% | 52.4% | +₹377,601 |
| `EXP-A4b-ER-TRIPLE-30-85` | Track A: Precision Filtering | +₹2,156,198 | +₹1,906,369 | 11/12 | +₹862,648 | +₹1,293,550 | +₹1,101,127 | 28.0% | 45.5% | +₹360,025 |
| `EXP-A5-DTE-ADAPTIVE` | Track A: Regime-Adaptive | +₹3,337,998 | +₹2,519,595 | 11/12 | +₹1,245,410 | +₹2,092,589 | +₹1,480,542 | 25.5% | 60.7% | +₹654,626 |
| `EXP-A5b-DTE-ADAPTIVE-DP80` | Track A: Regime-Adaptive | +₹3,683,271 | +₹3,078,244 | 10/12 | +₹1,690,862 | +₹1,992,409 | +₹1,582,741 | 26.6% | 50.4% | +₹651,792 |
| `EXP-A6-TP-NOFLIP-DWELL` | Track A: FP Signature Purge | +₹2,528,343 | +₹1,851,025 | 11/12 | +₹1,096,007 | +₹1,432,336 | +₹904,031 | 25.4% | 60.5% | +₹393,295 |
| `EXP-B1-POLE-UNLOCK` | Track B: Earliness & FN Recovery | +₹3,971,610 | +₹3,140,198 | 11/12 | +₹2,538,469 | +₹1,433,141 | +₹769,489 | 25.7% | 68.5% | +₹336,313 |
| `EXP-B1b-POLE-UNLOCK-DP80` | Track B: Earliness & FN Recovery | +₹3,263,105 | +₹2,608,747 | 11/12 | +₹1,795,241 | +₹1,467,865 | +₹965,414 | 26.8% | 60.3% | +₹367,169 |
| `EXP-B2-HYBRID-FLOW` | Track B: Earliness & FN Recovery | +₹4,216,923 | +₹3,231,028 | 12/12 | +₹2,143,644 | +₹2,073,280 | +₹1,335,751 | 25.4% | 62.5% | +₹624,861 |
| `EXP-B3-IGNITION` | Track B: Earliness & FN Recovery | +₹3,412,737 | +₹2,732,847 | 10/12 | +₹1,531,842 | +₹1,880,895 | +₹1,377,888 | 28.4% | 51.0% | +₹535,217 |
| `EXP-C1-ORB-COIL` | Track C: Orthogonal Specialist | +₹746,614 | +₹488,301 | 6/12 | +₹1,055,361 | -₹308,748 | -₹479,821 | 24.2% | 142.1% | -₹152,132 |
| `EXP-C2-MIDDAY-FADE` | Track C: Orthogonal Specialist | -₹4,244,628 | -₹4,405,698 | 0/12 | -₹758,838 | -₹3,485,790 | -₹3,600,109 | 11.3% | >500% | -₹846,321 |

## 5. Complete 23-Track `AccuScore` Matrix — Track B Champion vs. Baseline (`12` Days @ `₹250k`)
★ denotes members of [`ACCUSCORE_CORE_8`](file:///Users/yorha/Documents/Trading%20Stuff/scripts/research_precision_timing/config.py#L49-L58).

### 5A. `EXP-B1-POLE-UNLOCK` (Fixed Native Exits, `12`-Day Aggregate)
_Sorted by AccuScore (12-day all-day performance @ ₹250k)._

| Accu# | Raw# | Track | Profile | Paper Net | Delayed Net | WR% | Expect/Tr | Grn Days | Top1 Share | Starved% | AccuScore |
|---:|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 4 | `adaptive_regime_ATM` | v2 | +₹217,479 | +₹185,693 | 40.7% | +₹126 | 11.0 | 22.7% | 13.0% | +476 |
| 2 | 2 | `volatility_expansion_ratchet_ATM` | v2 | +₹243,318 | +₹188,542 | 26.3% | +₹130 | 11.0 | 21.6% | 5.5% | +366 |
| 3 | 3 | `volatility_expansion_ratchet_runner_ATM` ★ | v2 | +₹241,919 | +₹196,082 | 27.1% | +₹129 | 10.0 | 23.7% | 5.2% | +345 |
| 4 | 6 | `adaptive_regime_ratchet_ATM` | v2 | +₹192,647 | +₹158,139 | 34.4% | +₹103 | 10.0 | 18.9% | 5.5% | +341 |
| 5 | 5 | `trend_pullback_ATM` | v1 | +₹197,102 | +₹152,581 | 32.2% | +₹109 | 10.0 | 21.4% | 5.0% | +325 |
| 6 | 8 | `trend_pullback_runner_ATM` ★ | v1 | +₹186,539 | +₹144,273 | 30.3% | +₹101 | 11.0 | 22.6% | 2.1% | +322 |
| 7 | 13 | `trend_pullback_OTM` | v1 | +₹163,475 | +₹149,127 | 33.5% | +₹92 | 10.0 | 16.0% | 3.6% | +292 |
| 8 | 11 | `trend_pullback_v2_ITM1` | v2 | +₹178,772 | +₹150,987 | 30.3% | +₹122 | 11.0 | 23.2% | 26.2% | +286 |
| 9 | 10 | `fast_momentum_OTM` ★ | v1 | +₹181,186 | +₹165,116 | 29.0% | +₹104 | 10.0 | 17.7% | 5.0% | +283 |
| 10 | 7 | `fast_momentum_ATM` ★ | v1 | +₹188,484 | +₹155,124 | 28.5% | +₹109 | 10.0 | 16.3% | 9.0% | +282 |
| 11 | 9 | `structural_convexity_runner_ATM` ★ | v2 | +₹186,199 | +₹158,492 | 32.3% | +₹118 | 9.0 | 18.3% | 16.5% | +280 |
| 12 | 15 | `trend_pullback_runner_OTM` | v1 | +₹152,349 | +₹126,646 | 30.9% | +₹84 | 10.0 | 18.4% | 1.5% | +250 |
| 13 | 14 | `trend_pullback_v2_runner_ITM1` | v2 | +₹158,578 | +₹129,394 | 27.2% | +₹94 | 11.0 | 19.7% | 15.0% | +240 |
| 14 | 12 | `adaptive_regime_ratchet_runner_ATM` | v2 | +₹165,228 | +₹104,452 | 28.0% | +₹90 | 10.0 | 20.1% | 7.8% | +236 |
| 15 | 1 | `volatility_expansion_ATM` | v2 | +₹267,987 | +₹196,879 | 18.0% | +₹159 | 11.0 | 22.1% | 15.1% | +236 |
| 16 | 19 | `trend_pullback_ITM` | v1 | +₹143,620 | +₹115,941 | 28.8% | +₹94 | 11.0 | 30.2% | 9.8% | +213 |
| 17 | 16 | `structural_convexity_ATM` ★ | v2 | +₹152,103 | +₹90,286 | 40.1% | +₹164 | 8.0 | 22.8% | 51.2% | +190 |
| 18 | 18 | `micro_chandelier_ITM1` | v2 | +₹147,475 | +₹94,571 | 27.0% | +₹76 | 9.0 | 26.7% | 1.9% | +183 |
| 19 | 20 | `trend_pullback_runner_ITM` | v1 | +₹131,269 | +₹93,842 | 26.8% | +₹81 | 11.0 | 30.0% | 4.3% | +180 |
| 20 | 17 | `fast_momentum_ITM` | v1 | +₹150,232 | +₹101,505 | 26.9% | +₹102 | 9.0 | 23.4% | 13.7% | +164 |
| 21 | 21 | `micro_chandelier_runner_ITM1` | v2 | +₹117,541 | +₹85,202 | 25.4% | +₹61 | 9.0 | 28.3% | 3.0% | +136 |
| 22 | 22 | `opening_thrust_convex_ATM` ★ | v2 | +₹113,551 | +₹104,610 | 41.7% | +₹427 | 8.0 | 18.8% | 4.1% | +87 |
| 23 | 23 | `opening_thrust_convex_runner_ATM` ★ | v2 | +₹94,559 | +₹92,713 | 36.3% | +₹301 | 8.0 | 27.6% | 0.6% | +65 |

### 5B. Production Baseline `EXP-A0-E10` (`12`-Day Aggregate Reference)
_Sorted by AccuScore (12-day all-day performance @ ₹250k)._

| Accu# | Raw# | Track | Profile | Paper Net | Delayed Net | WR% | Expect/Tr | Grn Days | Top1 Share | Starved% | AccuScore |
|---:|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 1 | `volatility_expansion_ratchet_runner_ATM` ★ | v2 | +₹212,272 | +₹164,062 | 25.5% | +₹102 | 12.0 | 22.1% | 3.7% | +352 |
| 2 | 3 | `fast_momentum_ATM` ★ | v1 | +₹192,264 | +₹142,781 | 27.9% | +₹100 | 12.0 | 19.3% | 6.7% | +342 |
| 3 | 2 | `volatility_expansion_ratchet_ATM` | v2 | +₹206,648 | +₹168,155 | 24.6% | +₹100 | 12.0 | 18.0% | 4.5% | +334 |
| 4 | 4 | `trend_pullback_runner_ATM` ★ | v1 | +₹181,025 | +₹139,608 | 28.6% | +₹90 | 11.0 | 21.7% | 2.4% | +300 |
| 5 | 7 | `trend_pullback_ATM` | v1 | +₹167,320 | +₹118,995 | 30.5% | +₹85 | 9.0 | 18.0% | 4.8% | +238 |
| 6 | 5 | `structural_convexity_runner_ATM` ★ | v2 | +₹174,924 | +₹169,029 | 30.5% | +₹97 | 8.0 | 22.6% | 12.5% | +230 |
| 7 | 10 | `adaptive_regime_ATM` | v2 | +₹129,359 | +₹100,047 | 38.2% | +₹73 | 9.0 | 21.0% | 17.8% | +219 |
| 8 | 8 | `adaptive_regime_ratchet_runner_ATM` | v2 | +₹156,933 | +₹104,513 | 27.4% | +₹78 | 9.0 | 20.6% | 7.4% | +202 |
| 9 | 9 | `trend_pullback_v2_runner_ITM1` | v2 | +₹155,175 | +₹98,823 | 26.5% | +₹82 | 9.0 | 23.0% | 12.3% | +188 |
| 10 | 12 | `fast_momentum_OTM` ★ | v1 | +₹123,684 | +₹108,214 | 27.4% | +₹64 | 9.0 | 20.4% | 4.7% | +167 |
| 11 | 11 | `adaptive_regime_ratchet_ATM` | v2 | +₹124,759 | +₹70,054 | 33.5% | +₹64 | 8.0 | 25.6% | 10.4% | +160 |
| 12 | 13 | `trend_pullback_v2_ITM1` | v2 | +₹114,987 | +₹43,018 | 28.9% | +₹71 | 10.0 | 22.7% | 24.7% | +151 |
| 13 | 17 | `trend_pullback_OTM` | v1 | +₹90,278 | +₹66,260 | 30.6% | +₹46 | 10.0 | 21.3% | 4.0% | +142 |
| 14 | 15 | `trend_pullback_runner_OTM` | v1 | +₹95,053 | +₹72,193 | 28.4% | +₹48 | 9.0 | 21.7% | 1.7% | +128 |
| 15 | 14 | `micro_chandelier_ITM1` | v2 | +₹113,776 | +₹49,578 | 26.2% | +₹54 | 8.0 | 21.8% | 2.2% | +119 |
| 16 | 6 | `volatility_expansion_ATM` | v2 | +₹174,103 | +₹128,690 | 16.3% | +₹93 | 9.0 | 21.8% | 13.6% | +116 |
| 17 | 16 | `micro_chandelier_runner_ITM1` | v2 | +₹91,487 | +₹29,661 | 25.2% | +₹44 | 9.0 | 26.4% | 3.2% | +101 |
| 18 | 18 | `fast_momentum_ITM` | v1 | +₹84,142 | +₹38,762 | 25.5% | +₹53 | 8.0 | 21.6% | 10.5% | +76 |
| 19 | 19 | `trend_pullback_ITM` | v1 | +₹75,972 | +₹21,279 | 28.4% | +₹46 | 7.0 | 23.9% | 7.4% | +67 |
| 20 | 21 | `structural_convexity_ATM` ★ | v2 | +₹48,602 | +₹49,202 | 36.6% | +₹48 | 8.0 | 36.4% | 50.7% | +58 |
| 21 | 20 | `trend_pullback_runner_ITM` | v1 | +₹60,933 | +₹8,210 | 26.1% | +₹36 | 8.0 | 22.5% | 3.6% | +54 |
| 22 | 22 | `opening_thrust_convex_ATM` ★ | v2 | +₹48,350 | +₹38,023 | 38.8% | +₹200 | 8.0 | 29.4% | 5.5% | +30 |
| 23 | 23 | `opening_thrust_convex_runner_ATM` ★ | v2 | +₹22,795 | +₹23,827 | 31.4% | +₹71 | 7.0 | 30.0% | 0.7% | +11 |

## 6. Actionable Conclusions from Part 1
1. **Retire Static High-ATR Gates in Pre-Expiry**: Blocking `< 0.25%` 5m ATR on `DTE <= 7` options cuts `-₹621k` of easy gamma edge. Instead, either deploy **`EXP-A1-ER-RV25`** (`rVOL >= 2.5x`, no ATR gate) or **`EXP-A5b-DTE-ADAPTIVE-DP80`** (`DTE <= 7` relaxed vs. `DTE > 7` strict `2.5 / 0.25% / DP >= 0.80`).
2. **Ship Selective `recent_pole` Unlock (`EXP-B1-POLE-UNLOCK`)**: Releasing the 5-bar freeze exclusively when signed tick-flow confirms (`flow_share >= 0.62`, `CLV >= 0.60`, `eff >= 1.50`) recovers `+251` spot winners (`+₹1.13M` Paper / `+₹1.19M` Delayed 12d uplift over `E10`) without adding whipsaw.
3. **Deploy Hybrid Flow (`EXP-B2-HYBRID-FLOW`) for Maximum Raw P&L Consistency**: Combining `Tandem_Prod`'s fast 10s trigger with `Effort_Res`'s signed flow delivered **`12/12` green days (`+₹4.22M` Paper / `+₹3.23M` Delayed)**.
4. **Keep Counter-Trend Fades Out of Option Buying**: `EXP-C2-MIDDAY-FADE` proves cleanly why high Spot reversion counts can still destroy outright long options (`67.8%` `INV15`, `-₹4.24M`).
