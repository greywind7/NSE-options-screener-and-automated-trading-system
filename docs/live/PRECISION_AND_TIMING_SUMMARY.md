# Executive Summary: Precision Filtering, Selective Regression, Capital Tiers & Blind `Dec 03–04` Validation

> **Master Synthesis** covering `18` signal hypotheses × `5` exit policies × `5` Live/Assumed Greeks modes × `5` capital budgets (`₹50k–₹250k`), evaluated over `16` causal spot days (`Nov 09–Dec 02`), `12` option simulation days (`6 Pre + 6 Post`), and **`2` untouched Blind Stress Control days (`Dec 03` Chop + `Dec 04` Mega-Trend)**. Full methodology & per-experiment breakdowns live in [`docs/live/precision_alpha_research/`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/precision_alpha_research/README.md).

## 1. Direct Answers to Your Core Research Questions
1. **Did raising `rVOL >= 2.5x`, `ATR% >= 0.25%`, and `day_pos >= 0.80/0.85` improve signal precision?**
   - **Yes — massively on spot & Post-Expiry options, with a clear regime split**: `EXP-A1-ER-RV25` (`rVOL >= 2.5x`) improved **both** `Pre` (`+₹2.03M` vs `E10 +₹1.98M`) and `Post` (`+₹1.28M P / +₹683k D` vs `E10 +₹861k P / +₹177k D`, **`+286%` Post Delayed**!). Adding `ATR% >= 0.25%` (`EXP-A2`) surged Post-Expiry to **`+₹2.10M P / +₹1.51M D`** (`6/6` green, fees `79.5% -> 60.6%`), while triple-filtering (`A4b`: `3.0x / 0.30% / DP>=0.85`) pushed spot Vol-Conf precision from `23.79% -> 31.29%` (`45.5%` fees).
2. **Did fixing the `recent_pole` lock & adding earliness capture more TPs without exploding FPs?**
   - **Yes — decisively.** [`EXP-B1-POLE-UNLOCK`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/precision_alpha_research/part1_precision_and_timing_audit.md) captured **`1,560` true spot winners vs. `1,309` in `E10` (+251 winners!)**, fired **`-24.5s` mean earlier**, pushed **`Pre` to `+₹2.54M`**, and (`+ REG_SELECTIVE`) hit **`12/12` green days (`+₹4.09M` Paper / `+₹3.28M` Delayed)**! Meanwhile `EXP-B1b-POLE-UNLOCK-DP80` (`+ REG_DYN_STALL`) won on **Delayed Blind Consistency (`89%` retention on `Dec 03–04`!)**, and **`EXP-B2-HYBRID-FLOW FIXED`** posted **`12/12` green days (`+₹4.22M` Paper / `+₹3.23M` Delayed)**.
3. **Did regressions help on their own vs. Selective routing vs. Dynamic Stall?**
   - **Pure Ridge (`G0`) alone hurts trend runners** (`-₹313k to -₹329k` Paper on `B1`/`B2`), though `HGBR` lifted WR `+1–2%`. **`REG_SELECTIVE`** (fixing only non-runner tracks while letting the 14 runner tracks trail uncapped under ML SL/timeout) fixed runner clipping (`B3`: `+₹3.41M -> +₹3.77M P`; `B1`: `12/12` green, `+₹4.09M P`). Adding **`REG_DYN_STALL`** (`DYN_STALL_600S`) produced our **#1 12-Day Delayed Engine (`EXP-A5b__REG_DYN_STALL`: `+₹3.32M` Delayed, `84.7%` retention)** AND flipped `EXP-A0-E10` green on choppy `Dec 03` (`-₹63.2k -> +₹58.9k` Paper, `-72.5%` Delayed loss).
4. **Did Live Option Greeks (`G2–G4`) help on their own or combined?**
   - **Neutral-to-modestly helpful on noisy streams, NOT a universal upgrade at `26–28 DTE`**: With zero double-scaling verified, `G2` Actual Delta improved `EXP-A0-E10` (`+76.7%` Delayed over `G0` on `Nov 30–Dec 02`; `+12.4%` Delayed on Blind `Dec 03–04`) and paired well with `REG_SELECTIVE` on `ER-BASE`/`ER-RV25` (`Dec 03` boost). However, adding far-expiry gamma (`G3`/`G4`) tended to stretch profit targets above pullback depth at `~27 DTE`, slightly hurting trend streams. Real gamma value will show near `DTE <= 7` in Dec 16 full-cycle testing.
5. **What happens across `₹50k – ₹250k` capital tiers?**
   - **`₹200k` ≈ `₹250k` Pre (`0%` starved), often BEATS `₹250k` Post Delayed** by throttling late chop! **`₹150k`** is the capital-efficiency sweet spot (`EXP-A1`: `+₹2.70M` 12d D, `+38%–59%` ROIC, `1.9%` DD). Below `₹100k`, **`EXP-A0-E10 FIXED` turns negative on Post Delayed (`-₹29.2k` at `₹50k`, `16.4%` DD)** while **`EXP-A1-ER-RV25 REG_SELECTIVE`** posts **`+₹609k` Post Delayed (`+77.2%` ROIC)** and cheap **`OTM` pullback tracks invert to `AccuScore #1–#2`**!
6. **How did everything perform on untouched Blind Stress Control (`Dec 03` Chop & `Dec 04` Mega-Trend)?**
   - **Signature Separation Between Real Edge & Overfitting**: While `E10 FIXED` bled `-₹168.0k` Delayed on `Dec 03`, **`EXP-A1-ER-RV25 REG_DYN_STALL`** printed **`+₹458.7k P / +₹330.7k D` on `Dec 03` AND `+₹915.7k P / +₹840.1k D` on `Dec 04` (`+₹1.37M P / +₹1.17M D`, `85.2%` retention)**, and **`EXP-B1b-POLE-UNLOCK-DP80 REG_DYN_STALL`** printed **`+₹1.31M P / +₹1.17M D` (`89.0%` retention, `Dec 04` `34.0%` WR / `28.6%` fees)**! Conversely, `Tandem_Prod` (`A2`) under-captured `Dec 04` (`+₹405k P`) because its `10s` dwell lacks `Effort_Res`'s signed tick-flow confirmation.

## 2. Master Leaderboard Across Regimes & Untouched Blind Stress Control (`₹250k`)
| Rank Concept | System + Policy | 12d Paper (Grn) | 12d Delayed | Pre P / Post P | Blind D03 D (Chop) | Blind D04 D (Trend) | Blind 2d D (Ret%) |
|---|---|---:|---:|---|---:|---:|---:|
| 12d Delayed #1 / DTE Switch | `EXP-A5b-DTE-ADAPTIVE-DP80__REG_DYN_STALL__G1_ASSUMED_DELTA` | +₹3,920,320 (11/12) | +₹3,320,707 | +₹1,837,546 / +₹2,082,773 | +₹203,536 | +₹307,852 | +₹511,389 (75.6%) |
| 12d Paper #1 / 12/12 Grn | `EXP-B2-HYBRID-FLOW__FIXED__G0_LINEAR` | +₹4,216,923 (12/12) | +₹3,231,028 | +₹2,143,644 / +₹2,073,280 | +₹28,357 | +₹528,326 | +₹556,683 (69.9%) |
| All-Weather 12/12 Grn | `EXP-B1-POLE-UNLOCK__REG_SELECTIVE__G1_ASSUMED_DELTA` | +₹4,088,380 (12/12) | +₹3,276,275 | +₹2,566,415 / +₹1,521,966 | +₹123,510 | +₹865,604 | +₹989,114 (78.5%) |
| Blind Stress #1 (D03+D04) | `EXP-A1-ER-RV25__REG_DYN_STALL__G1_ASSUMED_DELTA` | +₹3,250,221 (11/12) | +₹2,422,198 | +₹1,964,689 / +₹1,285,532 | +₹330,719 | +₹840,063 | +₹1,170,782 (85.2%) |
| Blind Retention #1 (89%) | `EXP-B1b-POLE-UNLOCK-DP80__REG_DYN_STALL__G1_ASSUMED_DELTA` | +₹3,527,199 (11/12) | +₹2,791,292 | +₹1,860,720 / +₹1,666,479 | +₹253,749 | +₹915,326 | +₹1,169,075 (89.0%) |
| Ignitions / High WR (28.3%) | `EXP-B3-IGNITION__REG_SELECTIVE__G1_ASSUMED_DELTA` | +₹3,772,222 (10/12) | +₹3,057,913 | +₹1,754,561 / +₹2,017,661 | +₹46,706 | +₹656,841 | +₹703,547 (79.7%) |
| Low-Fee Triple Precision | `EXP-A3-TP-TRIPLE-85__REG_DYN_STALL__G1_ASSUMED_DELTA` | +₹3,327,383 (11/12) | +₹2,793,111 | +₹1,379,988 / +₹1,947,395 | +₹226,742 | +₹340,775 | +₹567,517 (79.5%) |
| Post-Paper #1 (Chop Spec.) | `EXP-A2-TP-RV25-ATR25__FIXED__G0_LINEAR` | +₹3,504,825 (11/12) | +₹2,683,308 | +₹1,408,817 / +₹2,096,008 | +₹293,159 | +₹353,408 | +₹646,568 (78.2%) |
| Baseline + DynStall Only | `EXP-A0-E10__REG_DYN_STALL__G1_ASSUMED_DELTA` | +₹3,018,331 (10/12) | +₹2,013,199 | +₹1,977,530 / +₹1,040,801 | -₹46,221 | +₹735,145 | +₹688,924 (74.0%) |
| Production Baseline (E10) | `EXP-A0-E10__FIXED__G0_LINEAR` | +₹2,844,841 (10/12) | +₹1,952,983 | +₹1,984,332 / +₹860,509 | -₹167,966 | +₹699,356 | +₹531,390 (70.1%) |

## 3. Actionable Deployment Blueprint by Capital Bracket
| Per-Track Capital | Recommended Signal Engine | Recommended Policy / Strikes | Why (Backed by Observed Tiers & Blind Control) |
|---|---|---|---|
| **`₹50k` (Micro)** | `EXP-A1-ER-RV25` or `EXP-A4b-ER-TRIPLE-30-85` | `REG_SELECTIVE` (`DYN_STALL` Post) + **`OTM` / Pullback (`Core-8` OTM slice)** | `E10` loses money (`-₹29.2k` Post D, `16.4%` DD); `A1 SELECTIVE` earns `+₹609k` Post D (`+77.2%` ROIC) while OTM pullback tracks avoid margin starvation. |
| **`₹100k` (Small)** | `EXP-A1-ER-RV25` or `EXP-A3-TP-TRIPLE-85` | `REG_DYN_STALL` + Mix of `Pullback OTM/ITM` & `FastMom OTM` | Avoids `50%` ATM starvation; `A3 SELECTIVE` hits `+₹1.25M` Post D (`2.4%` DD) & `+₹2.49M` 12d D. |
| **`₹150k – ₹200k` (Sweet Spot)** | **`EXP-B1-POLE-UNLOCK`** or **`EXP-A1-ER-RV25`** | `REG_SELECTIVE` + `DYN_STALL_600S` (`ACCUSCORE_CORE_8`) | Peak ROIC/DD frontier: `A1 ₹150k` hits `+₹2.70M` 12d D (`1.9%` DD); `B1 ₹200k` hits `+₹3.20M` 12d D (`1.4%` Post DD). Naturally blocks marginal Post chop! |
| **`₹250k+` (Full Scale)** | Primary **`EXP-B1b-POLE-UNLOCK-DP80`** / **`EXP-B1`** + Companion **`EXP-A5b-DTE-ADAPTIVE-DP80`** | `REG_DYN_STALL` (`G1`/`G2` once full-cycle Greeks verified) | Captures both **Pre-Expiry gamma (`+₹2.57M` `B1`)**, **Post-Expiry resilience (`+₹1.66M` D `A5b`)**, AND **both Blind Stress extremes (`+₹1.17M` `D` on `Dec 03+04`)**. |

## 4. Full 23-Track `AccuScore` Matrix — All-Weather Champion `EXP-B1-POLE-UNLOCK REG_SELECTIVE` (`12`d @ `₹250k`)
_12/12 green days (+₹4,088,380 Paper / +₹3,276,275 Delayed @ ₹250k)._

| Accu# | Raw# | Track | Profile | Paper Net | Delayed Net | WR% | Expect/Tr | Grn Days | Top1 Share | Starved% | AccuScore |
|---:|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 4 | `adaptive_regime_ATM` | v2 | +₹220,025 | +₹176,039 | 33.9% | +₹127 | 12.0 | 18.1% | 12.6% | +461 |
| 2 | 3 | `volatility_expansion_ATM` | v2 | +₹232,033 | +₹180,075 | 27.5% | +₹120 | 12.0 | 16.1% | 2.5% | +417 |
| 3 | 2 | `volatility_expansion_ratchet_runner_ATM` ★ | v2 | +₹232,329 | +₹176,898 | 26.7% | +₹123 | 11.0 | 20.7% | 4.5% | +359 |
| 4 | 6 | `trend_pullback_v2_ITM1` | v2 | +₹198,625 | +₹140,712 | 32.8% | +₹121 | 10.0 | 23.4% | 17.0% | +325 |
| 5 | 1 | `volatility_expansion_ratchet_ATM` | v2 | +₹238,808 | +₹189,830 | 25.7% | +₹127 | 10.0 | 16.7% | 5.1% | +325 |
| 6 | 5 | `adaptive_regime_ratchet_ATM` | v2 | +₹204,692 | +₹173,435 | 28.5% | +₹112 | 10.0 | 19.4% | 7.6% | +313 |
| 7 | 19 | `structural_convexity_ATM` ★ | v2 | +₹163,461 | +₹177,053 | 41.3% | +₹113 | 9.0 | 21.4% | 23.8% | +307 |
| 8 | 11 | `trend_pullback_runner_ATM` ★ | v1 | +₹176,755 | +₹145,149 | 30.0% | +₹95 | 11.0 | 23.0% | 2.1% | +305 |
| 9 | 7 | `adaptive_regime_ratchet_runner_ATM` | v2 | +₹195,424 | +₹140,250 | 28.0% | +₹107 | 10.0 | 18.0% | 8.2% | +285 |
| 10 | 8 | `fast_momentum_ATM` ★ | v1 | +₹195,218 | +₹136,183 | 28.3% | +₹113 | 10.0 | 17.1% | 8.9% | +282 |
| 11 | 10 | `trend_pullback_v2_runner_ITM1` | v2 | +₹177,101 | +₹132,326 | 27.6% | +₹105 | 11.0 | 18.2% | 14.6% | +271 |
| 12 | 18 | `trend_pullback_OTM` | v1 | +₹164,697 | +₹140,731 | 34.3% | +₹90 | 9.0 | 17.7% | 1.1% | +264 |
| 13 | 9 | `structural_convexity_runner_ATM` ★ | v2 | +₹186,053 | +₹162,009 | 30.3% | +₹114 | 9.0 | 18.5% | 14.1% | +264 |
| 14 | 12 | `trend_pullback_ATM` | v1 | +₹174,834 | +₹132,184 | 32.2% | +₹95 | 9.0 | 18.0% | 3.2% | +262 |
| 15 | 15 | `trend_pullback_ITM` | v1 | +₹166,765 | +₹124,378 | 29.6% | +₹107 | 11.0 | 28.3% | 8.1% | +257 |
| 16 | 16 | `fast_momentum_OTM` ★ | v1 | +₹166,144 | +₹142,005 | 28.8% | +₹94 | 10.0 | 19.3% | 3.7% | +255 |
| 17 | 17 | `trend_pullback_runner_ITM` | v1 | +₹165,486 | +₹120,364 | 26.8% | +₹102 | 12.0 | 25.6% | 4.4% | +252 |
| 18 | 14 | `micro_chandelier_ITM1` | v2 | +₹168,621 | +₹120,692 | 26.4% | +₹87 | 10.0 | 24.4% | 2.4% | +230 |
| 19 | 13 | `fast_momentum_ITM` | v1 | +₹172,171 | +₹143,437 | 27.8% | +₹117 | 10.0 | 21.3% | 13.1% | +227 |
| 20 | 20 | `micro_chandelier_runner_ITM1` | v2 | +₹153,216 | +₹117,147 | 26.3% | +₹80 | 9.0 | 23.7% | 3.4% | +189 |
| 21 | 21 | `trend_pullback_runner_OTM` | v1 | +₹136,012 | +₹111,725 | 31.2% | +₹75 | 8.0 | 19.0% | 1.1% | +178 |
| 22 | 22 | `opening_thrust_convex_ATM` ★ | v2 | +₹109,949 | +₹106,086 | 48.4% | +₹348 | 10.0 | 22.0% | 0.6% | +138 |
| 23 | 23 | `opening_thrust_convex_runner_ATM` ★ | v2 | +₹89,963 | +₹87,566 | 36.1% | +₹287 | 7.0 | 27.5% | 0.7% | +53 |

## 5. Report Directory & Next Phase Roadmap (`Dec 16`)
- [Part 1: Spot Precision, Earliness & Confusion Matrix Audit](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/precision_alpha_research/part1_precision_and_timing_audit.md)
- [Part 2: Selective Regression Routing, Dynamic Stall & Live Greeks](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/precision_alpha_research/part2_regime_selective_and_greeks.md)
- [Part 3: Capital Compartmentalization (`₹50k–₹250k`) & Track Rank Inversion](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/precision_alpha_research/part3_budget_tiers_50k_250k.md)
- [Part 4: Untouched Blind Control Stress Pair (`Dec 03` & `Dec 04`)](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/precision_alpha_research/part4_blind_stress_dec03_dec04.md)
- [Dec 16 Full-Cycle Dynamic Scoring & Weekly-vs-Monthly Rolling Retrain Plan](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/FUTURE_PLAN_DYNAMIC_SCORING_DEC16.md)
