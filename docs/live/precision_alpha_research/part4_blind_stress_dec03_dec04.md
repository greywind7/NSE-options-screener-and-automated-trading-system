# Part 4: Untouched Blind Control Stress Pair (`Dec 03` Chop & `Dec 04` Mega-Trend)

> **Strict Out-of-Sample Protocol**: `2026-12-03` (high-chop delay whipsaw where baseline lost money) and `2026-12-04` (best overall trend day of the entire study) were **100% excluded** from all feature discovery, filter design, Ridge/HGBR fitting, and budget tuning. All models ran frozen with live Upstox Option Greeks.

## 1. Why This 2-Day Pair Is the Ultimate Acid Test
Overfitting usually hides behind averaged multi-day metrics: a system tuned for sideways chop dies on breakouts, while a breakout cannon blows up on whipsaws. `Dec 03` and `Dec 04` put **both extremes back-to-back** on zero prior leakage:
- **`Dec 03` (High Chop + Delay Punishment)**: Production baseline `EXP-A0-E10 FIXED` went negative on Paper (`-₹63,241`) and bled **`-₹167,966` Delayed (`114.2%` fee drag)**.
- **`Dec 04` (Best Overall Trend Day)**: Production baseline `EXP-A0-E10 FIXED` earned `+₹821,284` Paper / `+₹699,356` Delayed (`29.1%` WR, `42.1%` fees).

## 2. Complete Blind Control Comparison Across Key Streams & Policies (`₹250k`)
| Stream & Policy | Dec 03 P / D (Chop) | Dec 04 P / D (Trend) | 2d Combined P / D | 2d WR% (P) | 2d Fee% | Core-8 2d Del |
|---|---:|---:|---:|---:|---:|---:|
| `EXP-A0-E10 FIXED (G0)` | -₹63,241 / -₹167,966 | +₹821,284 / +₹699,356 | +₹758,043 / +₹531,390 | 26.4% | 59.3% | +₹124,685 |
| `EXP-A0-E10 REG_SELECTIVE (G1)` | +₹33,463 / -₹66,808 | +₹863,703 / +₹734,172 | +₹897,166 / +₹667,364 | 27.2% | 56.3% | +₹202,379 |
| `EXP-A0-E10 REG_DYN_STALL (G1)` | +₹58,871 / -₹46,221 | +₹872,444 / +₹735,145 | +₹931,315 / +₹688,924 | 26.5% | 55.6% | +₹210,534 |
| `EXP-A0-E10 REG_HGBR (G1)` | +₹22,667 / -₹72,629 | +₹874,691 / +₹743,508 | +₹897,358 / +₹670,879 | 28.3% | 56.4% | +₹205,101 |
| `EXP-A0b-ER-BASE FIXED (G0)` | +₹427,234 / +₹281,342 | +₹900,126 / +₹861,651 | +₹1,327,359 / +₹1,142,992 | 27.4% | 48.9% | +₹288,801 |
| `EXP-A0b-ER-BASE REG_SELECTIVE (G1)` | +₹498,580 / +₹358,354 | +₹914,620 / +₹842,526 | +₹1,413,200 / +₹1,200,880 | 27.9% | 48.4% | +₹338,427 |
| `EXP-A0b-ER-BASE REG_SELECTIVE (G2)` | +₹558,677 / +₹392,213 | +₹884,252 / +₹825,752 | +₹1,442,928 / +₹1,217,965 | 28.1% | 48.0% | +₹353,691 |
| `EXP-A1-ER-RV25 FIXED (G0)` | +₹413,533 / +₹247,989 | +₹896,575 / +₹835,479 | +₹1,310,108 / +₹1,083,469 | 28.3% | 43.4% | +₹336,462 |
| `EXP-A1-ER-RV25 REG_SELECTIVE (G1)` | +₹437,427 / +₹319,388 | +₹881,891 / +₹802,085 | +₹1,319,319 / +₹1,121,473 | 28.5% | 44.3% | +₹365,797 |
| `EXP-A1-ER-RV25 REG_DYN_STALL (G1)` | +₹458,744 / +₹330,719 | +₹915,680 / +₹840,063 | +₹1,374,424 / +₹1,170,782 | 27.6% | 43.6% | +₹405,565 |
| `EXP-A2-TP-RV25-ATR25 FIXED (G0)` | +₹421,900 / +₹293,159 | +₹404,952 / +₹353,408 | +₹826,852 / +₹646,568 | 27.1% | 55.8% | +₹204,271 |
| `EXP-A2-TP-RV25-ATR25 REG_RIDGE (G0)` | +₹442,890 / +₹320,481 | +₹450,834 / +₹387,579 | +₹893,723 / +₹708,061 | 28.0% | 55.0% | +₹223,835 |
| `EXP-A2b-TP-RV25-ATR20 REG_DYN_STALL (G1)` | +₹508,744 / +₹399,483 | +₹375,531 / +₹281,093 | +₹884,275 / +₹680,576 | 25.7% | 59.6% | +₹228,235 |
| `EXP-A3-TP-TRIPLE-85 FIXED (G0)` | +₹308,178 / +₹218,410 | +₹387,428 / +₹323,485 | +₹695,607 / +₹541,895 | 28.3% | 46.4% | +₹171,752 |
| `EXP-A5b-DTE-ADAPTIVE-DP80 REG_DYN_STALL (G1)` | +₹290,297 / +₹203,536 | +₹386,420 / +₹307,852 | +₹676,717 / +₹511,389 | 27.2% | 49.4% | +₹158,117 |
| `EXP-B1-POLE-UNLOCK FIXED (G0)` | +₹286,789 / +₹124,973 | +₹974,210 / +₹828,000 | +₹1,260,999 / +₹952,973 | 29.5% | 45.0% | +₹311,853 |
| `EXP-B1-POLE-UNLOCK REG_RIDGE (G0)` | +₹264,208 / +₹106,899 | +₹1,046,312 / +₹913,376 | +₹1,310,520 / +₹1,020,275 | 29.7% | 44.8% | +₹317,546 |
| `EXP-B1-POLE-UNLOCK REG_SELECTIVE (G1)` | +₹282,570 / +₹123,510 | +₹977,359 / +₹865,604 | +₹1,259,929 / +₹989,114 | 29.6% | 46.0% | +₹337,391 |
| `EXP-B1-POLE-UNLOCK REG_DYN_STALL (G1)` | +₹272,483 / +₹121,949 | +₹994,654 / +₹889,423 | +₹1,267,137 / +₹1,011,372 | 28.5% | 46.2% | +₹358,447 |
| `EXP-B1b-POLE-UNLOCK-DP80 FIXED (G0)` | +₹273,602 / +₹198,162 | +₹976,229 / +₹863,174 | +₹1,249,831 / +₹1,061,335 | 30.6% | 36.9% | +₹349,696 |
| `EXP-B1b-POLE-UNLOCK-DP80 REG_DYN_STALL (G1)` | +₹329,514 / +₹253,749 | +₹983,932 / +₹915,326 | +₹1,313,447 / +₹1,169,075 | 29.7% | 36.4% | +₹391,837 |
| `EXP-B2-HYBRID-FLOW REG_DYN_STALL (G1)` | +₹197,304 / +₹45,465 | +₹620,030 / +₹555,496 | +₹817,335 / +₹600,961 | 26.1% | 59.1% | +₹196,831 |
| `EXP-B3-IGNITION REG_SELECTIVE (G1)` | +₹131,695 / +₹46,706 | +₹751,006 / +₹656,841 | +₹882,702 / +₹703,547 | 30.7% | 42.0% | +₹253,388 |
| `EXP-C1-ORB-COIL FIXED (G0)` | -₹192,907 / -₹202,403 | +₹719,807 / +₹633,582 | +₹526,900 / +₹431,178 | 31.5% | 41.2% | +₹131,423 |
| `EXP-C1-ORB-COIL REG_DYN_STALL (G1)` | -₹186,430 / -₹198,699 | +₹760,583 / +₹700,305 | +₹574,153 / +₹501,606 | 31.9% | 41.5% | +₹212,352 |
| `EXP-C2-MIDDAY-FADE FIXED (G0)` | -₹431,923 / -₹435,281 | -₹323,766 / -₹330,414 | -₹755,689 / -₹765,695 | 13.1% | >500% | -₹173,062 |

## 3. Three Huge Blind-Test Revelations (Why Models Diverged on `Dec 03` vs `Dec 04`)
1. **`Tandem_Prod` (`A2`, `A5b`) vs. `Effort_Res` (`A1`, `B1`, `B1b`) Regime Inversion**:
   - On **`Dec 03` Chop**, `EXP-A2-TP-RV25-ATR25` shone (`+₹421.9k P / +₹293.2k D`), even beating `EXP-B1` (`+₹286.8k P`), because strict ATR filtering pruned dead chop.
   - Yet on **`Dec 04` Mega-Trend**, **`EXP-A2-TP-RV25-ATR25` stalled at `+₹405.0k P / +₹353.4k D`** (`19.57%` Spot VolWin, `14.21%` `INV15`), earning **less than HALF** of `EXP-A1-ER-RV25` (`+₹896.6k P / +₹835.5k D`), `EXP-B1-POLE-UNLOCK REG_RIDGE` (`+₹1,046.3k P / +₹913.4k D`!), or `EXP-B1b-POLE-UNLOCK-DP80 REG_DYN_STALL` (`+₹983.9k P / +₹915.3k D`, `34.0%` WR / `28.6%` fees)!
   - **Why? (Verified from Signal Specs & Spot Audit)**: `Tandem_Prod` uses a `10s` dwell and *lacks* an uptick/downtick `flow_share` confirmation gate. On an explosive trend-opening day (`Dec 04`), early 10-second `RoV` bursts fired *before* directional tick-flow settled, exhausting `MaxPerSymbol=3` caps on noisier initial bars (`14.21%` `INV15`). Meanwhile, `Effort_Res` + `POLE-UNLOCK` required signed tick-flow (`flow_share >= 0.58–0.62`, `15s` dwell) AND released the 5-bar pole lock on clean continuation — achieving **`30.73%–35.23%` Spot VolWin (`B1b-DP80` / `B3`) and `89%` Delayed retention**.
2. **`REG_DYN_STALL` Saved `E10` on `Dec 03` AND Elevated `A1` & `B1b` to `#1` Overall Blind Performers**:
   - On `EXP-A0-E10`, `REG_DYN_STALL` flipped `Dec 03` Paper from **`-₹63,241` to `+₹58,871`** and slashed Delayed chop losses by **`72.5%` (`-₹167,966 -> -₹46,221`)** while *improving* `Dec 04` Trend Delayed (`+₹699k -> +₹735k`)!
   - Combining **`EXP-A1-ER-RV25 + REG_DYN_STALL`** hit **`+₹458.7k P / +₹330.7k D` on `Dec 03`** + **`+₹915.7k P / +₹840.1k D` on `Dec 04`** = **`+₹1,374,424 P / +₹1,170,782 D` (`85.2%` Delayed retention; `Core-8 +₹405,565 D`)**.
   - Combining **`EXP-B1b-POLE-UNLOCK-DP80 + REG_DYN_STALL`** hit **`+₹329.5k / +₹253.7k` (`Dec 03`)** + **`+₹983.9k / +₹915.3k` (`Dec 04`)** = **`+₹1,313,447 P / +₹1,169,075 D` (`89.0%` Delayed retention; `Core-8 +₹391,837 D`)**!
3. **Budget & Live Greeks Consistency Holds Out-of-Sample (`Dec 03–04`)**:
   - On `EXP-B1-POLE-UNLOCK REG_SELECTIVE`, 2-day Blind Delayed stepped smoothly down (`250k +₹989.1k` -> `200k +₹982.3k` -> `150k +₹854.4k` -> `100k +₹755.9k` (`+38.8%` ROIC) -> `50k +₹491.9k` (`+45.0%` ROIC)), staying solidly green even on `Dec 03` (`+₹140.5k D` at `₹50k`)!
   - On baseline `EXP-A0-E10 FIXED`, Live Delta `G2` (`+₹597.2k D`) beat `G0_LINEAR` (`+₹531.4k D`) by **`+12.4%`** on `Dec 03–04` by shrinking `Dec 03` Delayed chop losses (`-₹168.0k -> -₹126.3k`).

## 4. Complete 23-Track `AccuScore` Matrix — Blind Control Champions (`Dec 03–04` @ `₹250k`)
### 4A. `EXP-A1-ER-RV25__REG_DYN_STALL` (`2`-Day Untouched Blind Control #1: `+₹1.37M P / +₹1.17M D`)
_Untouched Dec 03–04 (2 days) @ ₹250k._

| Accu# | Raw# | Track | Profile | Paper Net | Delayed Net | WR% | Expect/Tr | Grn Days | Top1 Share | Starved% | AccuScore |
|---:|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 7 | `structural_convexity_ATM` ★ | v2 | +₹73,098 | +₹70,745 | 40.9% | +₹169 | 2.0 | 75.4% | 8.5% | +143 |
| 2 | 1 | `trend_pullback_runner_ATM` ★ | v1 | +₹85,790 | +₹74,019 | 30.2% | +₹184 | 2.0 | 68.3% | 1.3% | +136 |
| 3 | 9 | `adaptive_regime_ATM` | v2 | +₹70,815 | +₹51,522 | 35.0% | +₹154 | 2.0 | 65.5% | 6.5% | +123 |
| 4 | 5 | `trend_pullback_ATM` | v1 | +₹75,935 | +₹64,347 | 30.3% | +₹162 | 2.0 | 65.1% | 0.8% | +122 |
| 5 | 2 | `volatility_expansion_ratchet_runner_ATM` ★ | v2 | +₹81,321 | +₹69,960 | 24.1% | +₹172 | 2.0 | 61.5% | 3.9% | +112 |
| 6 | 4 | `fast_momentum_ATM` ★ | v1 | +₹76,340 | +₹70,437 | 25.2% | +₹166 | 2.0 | 66.0% | 2.7% | +108 |
| 7 | 3 | `volatility_expansion_ratchet_ATM` | v2 | +₹80,792 | +₹67,532 | 22.5% | +₹170 | 2.0 | 57.8% | 3.3% | +107 |
| 8 | 6 | `adaptive_regime_ratchet_runner_ATM` | v2 | +₹74,406 | +₹66,952 | 25.9% | +₹162 | 2.0 | 67.7% | 6.5% | +106 |
| 9 | 8 | `adaptive_regime_ratchet_ATM` | v2 | +₹71,915 | +₹48,396 | 25.4% | +₹152 | 2.0 | 60.8% | 4.1% | +99 |
| 10 | 16 | `structural_convexity_runner_ATM` ★ | v2 | +₹55,292 | +₹55,979 | 31.1% | +₹129 | 2.0 | 51.9% | 9.7% | +99 |
| 11 | 13 | `trend_pullback_v2_ITM1` | v2 | +₹61,521 | +₹57,171 | 29.2% | +₹131 | 2.0 | 66.6% | 4.7% | +97 |
| 12 | 10 | `micro_chandelier_ITM1` | v2 | +₹70,288 | +₹55,386 | 24.3% | +₹145 | 2.0 | 64.6% | 1.2% | +94 |
| 13 | 11 | `volatility_expansion_ATM` | v2 | +₹65,689 | +₹51,198 | 26.4% | +₹136 | 2.0 | 64.6% | 1.6% | +94 |
| 14 | 12 | `trend_pullback_runner_ITM` | v1 | +₹63,624 | +₹55,810 | 25.0% | +₹166 | 2.0 | 72.4% | 2.0% | +86 |
| 15 | 15 | `trend_pullback_ITM` | v1 | +₹58,283 | +₹48,944 | 26.4% | +₹149 | 2.0 | 60.8% | 0.5% | +86 |
| 16 | 17 | `fast_momentum_ITM` | v1 | +₹53,823 | +₹44,951 | 25.9% | +₹147 | 2.0 | 56.8% | 6.4% | +79 |
| 17 | 14 | `micro_chandelier_runner_ITM1` | v2 | +₹61,317 | +₹49,590 | 23.7% | +₹129 | 2.0 | 77.4% | 3.3% | +77 |
| 18 | 18 | `trend_pullback_runner_OTM` | v1 | +₹45,044 | +₹36,504 | 26.9% | +₹95 | 2.0 | 59.4% | 0.6% | +67 |
| 19 | 21 | `trend_pullback_OTM` | v1 | +₹38,508 | +₹32,644 | 27.7% | +₹81 | 2.0 | 50.4% | 0.4% | +62 |
| 20 | 19 | `fast_momentum_OTM` ★ | v1 | +₹40,910 | +₹35,190 | 24.7% | +₹87 | 2.0 | 64.6% | 1.1% | +56 |
| 21 | 20 | `trend_pullback_v2_runner_ITM1` | v2 | +₹39,746 | +₹34,271 | 25.6% | +₹92 | 2.0 | 92.2% | 11.8% | +49 |
| 22 | 23 | `opening_thrust_convex_ATM` ★ | v2 | +₹12,253 | +₹13,319 | 48.5% | +₹180 | 1.0 | 100.0% | 0.0% | +7 |
| 23 | 22 | `opening_thrust_convex_runner_ATM` ★ | v2 | +₹17,712 | +₹15,918 | 38.6% | +₹311 | 1.0 | 100.0% | 2.3% | +7 |

### 4B. `EXP-B1b-POLE-UNLOCK-DP80__REG_DYN_STALL` (`2`-Day Untouched Blind Control: `89.0%` Delayed Retention)
_Untouched Dec 03–04 (2 days) @ ₹250k._

| Accu# | Raw# | Track | Profile | Paper Net | Delayed Net | WR% | Expect/Tr | Grn Days | Top1 Share | Starved% | AccuScore |
|---:|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 1 | `trend_pullback_runner_ATM` ★ | v1 | +₹90,982 | +₹81,822 | 34.2% | +₹291 | 2.0 | 68.1% | 2.2% | +159 |
| 2 | 2 | `trend_pullback_ATM` | v1 | +₹85,302 | +₹80,217 | 34.4% | +₹267 | 2.0 | 67.6% | 0.0% | +151 |
| 3 | 4 | `volatility_expansion_ratchet_runner_ATM` ★ | v2 | +₹81,884 | +₹76,712 | 27.6% | +₹251 | 2.0 | 61.0% | 3.6% | +127 |
| 4 | 3 | `volatility_expansion_ratchet_ATM` | v2 | +₹84,113 | +₹73,510 | 26.1% | +₹255 | 2.0 | 61.0% | 2.4% | +122 |
| 5 | 5 | `adaptive_regime_ratchet_ATM` | v2 | +₹78,459 | +₹70,392 | 29.1% | +₹236 | 2.0 | 74.5% | 1.5% | +118 |
| 6 | 6 | `adaptive_regime_ratchet_runner_ATM` | v2 | +₹77,591 | +₹76,183 | 28.1% | +₹239 | 2.0 | 77.9% | 4.1% | +114 |
| 7 | 7 | `fast_momentum_ATM` ★ | v1 | +₹72,260 | +₹62,640 | 26.6% | +₹226 | 2.0 | 65.9% | 0.0% | +103 |
| 8 | 9 | `trend_pullback_runner_OTM` | v1 | +₹58,997 | +₹54,154 | 33.2% | +₹196 | 2.0 | 76.8% | 0.0% | +97 |
| 9 | 10 | `trend_pullback_OTM` | v1 | +₹55,439 | +₹52,656 | 34.6% | +₹184 | 2.0 | 71.3% | 0.0% | +97 |
| 10 | 8 | `volatility_expansion_ATM` | v2 | +₹59,622 | +₹51,522 | 25.9% | +₹177 | 2.0 | 61.6% | 0.6% | +86 |
| 11 | 12 | `fast_momentum_OTM` ★ | v1 | +₹53,849 | +₹48,648 | 29.9% | +₹179 | 2.0 | 68.7% | 0.0% | +85 |
| 12 | 19 | `structural_convexity_ATM` ★ | v2 | +₹43,385 | +₹50,630 | 36.7% | +₹141 | 2.0 | 70.8% | 3.8% | +81 |
| 13 | 13 | `trend_pullback_v2_ITM1` | v2 | +₹52,652 | +₹47,410 | 28.8% | +₹162 | 2.0 | 82.4% | 3.6% | +76 |
| 14 | 11 | `trend_pullback_runner_ITM` | v1 | +₹54,431 | +₹48,349 | 29.1% | +₹188 | 2.0 | 91.7% | 2.4% | +73 |
| 15 | 14 | `micro_chandelier_ITM1` | v2 | +₹51,763 | +₹37,598 | 26.4% | +₹155 | 2.0 | 81.3% | 1.5% | +68 |
| 16 | 17 | `trend_pullback_ITM` | v1 | +₹46,730 | +₹35,651 | 30.1% | +₹158 | 2.0 | 85.6% | 0.0% | +66 |
| 17 | 21 | `structural_convexity_runner_ATM` ★ | v2 | +₹39,514 | +₹34,666 | 30.6% | +₹137 | 2.0 | 63.2% | 10.0% | +65 |
| 18 | 18 | `adaptive_regime_ATM` | v2 | +₹43,435 | +₹38,142 | 31.2% | +₹135 | 2.0 | 90.1% | 5.0% | +63 |
| 19 | 15 | `micro_chandelier_runner_ITM1` | v2 | +₹51,239 | +₹42,055 | 25.5% | +₹159 | 2.0 | 89.1% | 4.7% | +62 |
| 20 | 16 | `trend_pullback_v2_runner_ITM1` | v2 | +₹50,940 | +₹37,376 | 26.1% | +₹168 | 2.0 | 84.2% | 10.4% | +62 |
| 21 | 20 | `fast_momentum_ITM` | v1 | +₹39,641 | +₹32,021 | 25.5% | +₹139 | 2.0 | 87.8% | 3.4% | +45 |
| 22 | 23 | `opening_thrust_convex_ATM` ★ | v2 | +₹18,845 | +₹16,438 | 44.4% | +₹233 | 1.0 | 100.0% | 0.6% | +11 |
| 23 | 22 | `opening_thrust_convex_runner_ATM` ★ | v2 | +₹22,372 | +₹20,281 | 33.8% | +₹344 | 1.0 | 100.0% | 5.6% | +8 |
