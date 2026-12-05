# Part 2: Selective Regression Routing, Dynamic Time-Stall & Live Option Greeks

> **Scope**: Walk-forward causal Ridge (`1.5×` MAE) & HistGBR (`q80` MAE) models fit strictly `<= 2026-12-02` (per-stream & per-regime normalization), `REG_SELECTIVE` vs `REG_RIDGE` vs `REG_HGBR` vs `REG_DYN_STALL` across `12` Main Days (`₹250k`), plus `Nov 30 – Dec 02` (3-day) Upstox Live Greeks contrast (`G0–G4`) under the strict **zero double-scaling** invariant.

## 1. Methodology & Architectural Safeguards
Prior regression experiments clipped runners by substituting predicted Spot MAE targets directly onto trailing tracks AND occasionally compounded `option_convexity_scaling` twice when Spot targets were already converted to option space. Cycle 2 enforces three structural rules in [`sim_engine_precision.py`](file:///Users/yorha/Documents/Trading%20Stuff/scripts/research_precision_timing/sim_engine_precision.py):
1. **Zero Double-Scaling Invariant**: Whenever a mode activates Delta/Gamma scaling (`G1–G4`), `option_convexity_scaling.enabled` is forcibly set to `False`, so spot MFE/MAE is mapped cleanly to option space **once**, never twice.
2. **Risk Gate 3 Integrity**: Any regression-predicted Stop-Loss is strictly clamped to native SL bounds (never widens stop loss beyond track risk budget).
3. **`REG_SELECTIVE` Target Routing**: The 14 trailing / runner / ratchet tracks listed in [`SELECTIVE_KEEP_NATIVE_TARGET_TRACKS`](file:///Users/yorha/Documents/Trading%20Stuff/scripts/research_precision_timing/config.py#L62-L77) retain uncapped native trailing exits while letting Ridge/HGBR calibrate SL & time-stop; the remaining fixed-TP / scalp tracks receive HGBR `q80`/Ridge spot target overrides.
4. **`REG_DYN_STALL` (`DYN_STALL_600S`)**: Adds an asymmetric Post-Expiry chop killer on top of `REG_SELECTIVE` — if `DTE > 7.0`, elapsed >= `600s`, peak spot MFE never reached `1.5%` option equivalent (`peak_p < 0.015`), and `ratchet_level == 0`, cut the dead trade early before theta & fee drag compound.
5. **Upstox Live Option Greeks (`G2`, `G3`, `G4`) vs. Assumed Delta (`G1`) & Linear (`G0`)**: Over `Nov 30 – Dec 02` (and Blind `Dec 03–04`), we test exact Upstox live `delta` (`G2`), `delta + 0.5*gamma*(dS)^2` asymmetric upside/downside convexity (`G3`: gamma only below-strike / protective downside shaping), and symmetric delta-gamma (`G4`).

## 2. Walk-Forward Regression Fit Summary (`Fit <= 2026-12-02`)
| Base Stream | Samples | Ridge OOS `r` | Ridge SL Containment | HGBR OOS `r` | HGBR SL Containment |
|---|---:|---:|---:|---:|---:|
| `e10_el15_fb25_p345_clv75` | 4,953 | +0.169 | 76.6% | +0.155 | 80.3% |
| `effort_res_el15_fb25_p340_clv55` | 6,861 | +0.203 | 76.6% | +0.168 | 78.9% |
| `hybrid_tp_er_25_25` | 5,864 | +0.150 | 76.8% | +0.128 | 79.0% |
| `midday_vwap_fade` | 1,831 | +0.309 | 79.1% | +0.258 | 78.4% |
| `orb_coil_open` | 1,492 | +0.238 | 73.2% | +0.184 | 79.9% |
| `pole_unlock_er_25_25` | 5,003 | +0.225 | 75.5% | +0.180 | 78.6% |
| `pole_unlock_er_25_25_dp80` | 2,905 | +0.235 | 76.7% | +0.155 | 79.8% |
| `subbar_ignition_dp88` | 2,488 | +0.236 | 74.2% | +0.187 | 78.0% |
| `tandem_prod_el10_fb25_p325_clv50` | 12,330 | +0.184 | 78.9% | +0.167 | 80.2% |

## 3. Does Regression Alone Help? Selective Routing? Dynamic Stall?
### Expectations vs. Observed Answers
- **Pure `REG_RIDGE` (`G0`) Alone**: **No — Net negative on Paper for most trend streams.** Capping runner targets at `q50`/`q80` linear predictions reduced `EXP-B1-POLE-UNLOCK` from `+₹3.97M` -> `+₹3.64M` (`-₹329k`) and `EXP-B2-HYBRID-FLOW` from `+₹4.22M` -> `+₹3.90M` (`-₹313k`), though it nudged high-noise `EXP-A0-E10` up slightly (`+₹2.84M` -> `+₹2.92M` Paper) by containing runaway losers via `1.5×` MAE SL.
- **`REG_HGBR` (`G1_ASSUMED_DELTA`)**: Beat Linear Ridge consistently by lifting win-rate `+1.0–2.1%` across streams (`EXP-A0-E10`: WR `24.4% -> 26.5%`, 12d Delayed `+₹1.95M -> +₹2.04M`; `EXP-B1`: `12/12` green days, `+₹4.09M P / +₹3.27M D`).
- **`REG_SELECTIVE` (`G1`)**: Keeping runners uncapped **preserved right-tail skew** while tightening SL/timeouts. It lifted **`EXP-B3-IGNITION`** by **`+₹359k` Paper / `+₹325k` Delayed** (`12d +₹3.77M P / +₹3.06M D`), lifted **`EXP-B1-POLE-UNLOCK`** to **`12/12` green days (`+₹4.09M P / +₹3.28M D`)**, and turned **`EXP-A5b-DTE-ADAPTIVE-DP80`** to `11/12` green.
- **`REG_DYN_STALL` (`G1`)**: **Strongest Delayed-Execution Booster in Post-Expiry**: Cutting `600s` Post-Expiry stalls (`peak < 1.5%`) vaulted **`EXP-A5b-DTE-ADAPTIVE-DP80__REG_DYN_STALL`** to **#1 Overall 12-Day Delayed Net (`+₹3,320,707` Delayed, `84.7%` Paper-to-Delayed retention!)** and lifted **`EXP-A3-TP-TRIPLE-85`** by `+₹239k` Paper / `+₹204k` Delayed (`+₹2.79M D`). Note the modest win-rate trade-off (`-0.8% to -1.1%` WR): closing `600s` flat trades early locks in tiny scratches instead of hoping for random rebounds, sharply cutting tail fees and delayed slippage.

### 12-Day Policy Comparison (`FIXED` vs `REG_RIDGE` vs `REG_HGBR` vs `REG_SELECTIVE` vs `REG_DYN_STALL`, `₹250k`)
| Experiment | FIXED (G0) 12d P / D | REG_RIDGE (G0) P / D | REG_HGBR (G1) P / D | REG_SELECTIVE (G1) P / D | REG_DYN_STALL (G1) P / D | Best Mode (Delayed) |
|---|---|---|---|---|---|---|
| `EXP-A0-E10` | +₹2,844,841 / +₹1,952,983 | +₹2,920,014 / +₹2,010,407 | +₹2,938,606 / +₹2,044,299 | +₹2,938,967 / +₹2,023,732 | +₹3,018,331 / +₹2,013,199 | `REG_HGBR` |
| `EXP-A0b-ER-BASE` | +₹3,197,122 / +₹2,225,466 | — | — | +₹3,177,701 / +₹2,209,748 | +₹3,313,127 / +₹2,316,327 | `REG_DYN_STALL` |
| `EXP-A0c-TP-BASE` | +₹3,072,886 / +₹2,078,247 | — | — | +₹3,029,858 / +₹1,892,658 | +₹3,018,107 / +₹1,870,435 | `FIXED` |
| `EXP-A1-ER-RV25` | +₹3,312,271 / +₹2,554,940 | +₹3,096,648 / +₹2,362,240 | +₹3,191,415 / +₹2,380,951 | +₹3,243,229 / +₹2,429,289 | +₹3,250,221 / +₹2,422,198 | `FIXED` |
| `EXP-A2-TP-RV25-ATR25` | +₹3,504,825 / +₹2,683,308 | +₹3,312,036 / +₹2,534,421 | +₹3,393,146 / +₹2,531,767 | +₹3,405,237 / +₹2,593,963 | +₹3,370,088 / +₹2,515,655 | `FIXED` |
| `EXP-A2b-TP-RV25-ATR20` | +₹2,777,523 / +₹1,899,100 | — | — | +₹2,714,083 / +₹1,842,667 | +₹2,622,933 / +₹1,699,084 | `FIXED` |
| `EXP-A3-TP-TRIPLE-85` | +₹3,088,291 / +₹2,589,279 | +₹2,916,805 / +₹2,446,664 | +₹3,144,034 / +₹2,643,484 | +₹3,181,510 / +₹2,650,038 | +₹3,327,383 / +₹2,793,111 | `REG_DYN_STALL` |
| `EXP-A4a-ER-TRIPLE-85` | +₹2,510,497 / +₹2,142,434 | — | — | +₹2,622,869 / +₹2,215,639 | +₹2,646,240 / +₹2,263,514 | `REG_DYN_STALL` |
| `EXP-A4b-ER-TRIPLE-30-85` | +₹2,156,198 / +₹1,906,369 | +₹2,098,145 / +₹1,850,086 | +₹2,172,058 / +₹1,870,300 | +₹2,182,035 / +₹1,890,686 | +₹2,195,574 / +₹1,922,159 | `REG_DYN_STALL` |
| `EXP-A5-DTE-ADAPTIVE` | +₹3,337,998 / +₹2,519,595 | +₹3,228,479 / +₹2,439,674 | +₹3,354,302 / +₹2,552,301 | +₹3,343,217 / +₹2,556,591 | +₹3,311,765 / +₹2,452,608 | `REG_SELECTIVE` |
| `EXP-A5b-DTE-ADAPTIVE-DP80` | +₹3,683,271 / +₹3,078,244 | — | — | +₹3,791,622 / +₹3,166,459 | +₹3,920,320 / +₹3,320,707 | `REG_DYN_STALL` |
| `EXP-A6-TP-NOFLIP-DWELL` | +₹2,528,343 / +₹1,851,025 | — | — | +₹2,525,872 / +₹1,870,138 | +₹2,478,679 / +₹1,845,705 | `REG_SELECTIVE` |
| `EXP-B1-POLE-UNLOCK` | +₹3,971,610 / +₹3,140,198 | +₹3,642,394 / +₹2,945,073 | +₹4,087,118 / +₹3,265,713 | +₹4,088,380 / +₹3,276,275 | +₹4,101,929 / +₹3,235,137 | `REG_SELECTIVE` |
| `EXP-B1b-POLE-UNLOCK-DP80` | +₹3,263,105 / +₹2,608,747 | — | — | +₹3,487,247 / +₹2,770,277 | +₹3,527,199 / +₹2,791,292 | `REG_DYN_STALL` |
| `EXP-B2-HYBRID-FLOW` | +₹4,216,923 / +₹3,231,028 | +₹3,903,904 / +₹2,908,307 | +₹4,123,545 / +₹3,032,007 | +₹4,178,052 / +₹3,159,539 | +₹4,097,281 / +₹2,981,316 | `FIXED` |
| `EXP-B3-IGNITION` | +₹3,412,737 / +₹2,732,847 | — | — | +₹3,772,222 / +₹3,057,913 | +₹3,753,038 / +₹3,018,205 | `REG_SELECTIVE` |
| `EXP-C1-ORB-COIL` | +₹746,614 / +₹488,301 | — | — | +₹901,415 / +₹676,028 | +₹841,646 / +₹608,723 | `REG_SELECTIVE` |
| `EXP-C2-MIDDAY-FADE` | -₹4,244,628 / -₹4,405,698 | — | — | -₹4,235,525 / -₹4,368,510 | -₹4,335,019 / -₹4,489,241 | `REG_SELECTIVE` |

## 4. All-23 Tracks vs. `ACCUSCORE_CORE_8` Portfolio Pruning Contrast (`Post 6d @ ₹250k`)
Testing only the 8 top accuracy-weighted tracks (`ACCUSCORE_CORE_8`, ~35% of total track slots) reveals how remarkably concentrated structural alpha is:

| Top System | ALL 23 Tracks Post Paper / Delayed | Core-8 Tracks Post Paper / Delayed | Core-8 Share of Post Delayed | Core-8 WR% | Core-8 Fee% |
|---|---:|---:|---:|---:|---:|
| `EXP-A5b__REG_DYN_STALL` | +₹2,082,773 / +₹1,658,048 | +₹806,963 / +₹681,870 | 41.1% | 28.7% | 42.5% |
| `EXP-A2__FIXED` | +₹2,096,008 / +₹1,508,516 | +₹808,817 / +₹649,989 | 43.1% | 26.9% | 51.6% |
| `EXP-A2__REG_SELECTIVE` | +₹1,969,076 / +₹1,366,930 | +₹825,106 / +₹656,237 | 48.0% | 28.2% | 53.5% |
| `EXP-A3__REG_DYN_STALL` | +₹1,947,395 / +₹1,554,554 | +₹777,424 / +₹662,554 | 42.6% | 29.2% | 41.5% |
| `EXP-B1__REG_SELECTIVE` | +₹1,521,966 / +₹938,712 | +₹559,631 / +₹446,377 | 47.6% | 28.0% | 61.9% |
| `EXP-B1b__REG_DYN_STALL` | +₹1,666,479 / +₹1,164,232 | +₹588,833 / +₹453,324 | 38.9% | 27.9% | 52.6% |
| `EXP-B2__FIXED` | +₹2,073,280 / +₹1,335,751 | +₹781,955 / +₹624,861 | 46.8% | 26.5% | 54.1% |
| `EXP-B3__REG_SELECTIVE` | +₹2,017,661 / +₹1,491,873 | +₹694,366 / +₹553,264 | 37.1% | 30.1% | 45.1% |
| `EXP-A0-E10__FIXED` (Baseline) | +₹860,509 / +₹177,017 | +₹408,016 / +₹281,496 | 159.0% | 25.8% | 69.1% |

**Key Insight**: On `EXP-A0-E10 FIXED`, `ACCUSCORE_CORE_8` (just 8/23 tracks = **34.8%** of capital!) generated **`+₹281,496` Post Delayed — which is `159%` of the entire 23-track Delayed P&L (`+₹177,017`)** because the bottom ~15 noisy tracks were *net negative* after delay! On stronger signal feeds (`A5b DYN_STALL`), `Core-8` generates `+₹681,870` (`41.1%` of total `+₹1.66M` Delayed) with dramatically less fee churn.

## 5. Live Upstox Greeks Contrast (`Nov 30 – Dec 02`, 3 Days @ `₹250k`)
We expected live exchange `delta` (`G2`) and second-order `delta + gamma` (`G3` / `G4`) option target/SL scaling to systematically outperform fixed linear scaling (`G0`) and assumed fixed delta (`G1`). Here is the unvarnished empirical result over all `7` tested systems on `Nov 30 – Dec 02`:

| Stream | Mode | G0 Linear P / D | G1 Assumed-Δ P / D | G2 Live-Δ P / D | G3 Δ+Γ Below P / D | G4 Δ+Γ Sym P / D |
|---|---|---|---|---|---|---|
| `EXP-A0-E10` | `FIXED` | +₹366,565 / +₹32,400 | — | +₹383,815 / +₹57,243 | +₹378,033 / +₹4,662 | +₹391,852 / +₹23,231 |
| `EXP-A0-E10` | `REG_HGBR` | — | +₹381,508 / +₹47,089 | +₹366,184 / +₹17,546 | +₹376,528 / +₹50,882 | +₹382,807 / +₹13,180 |
| `EXP-A1-ER-RV25` | `FIXED` | +₹763,951 / +₹492,081 | — | +₹805,761 / +₹479,764 | +₹785,833 / +₹458,306 | +₹794,871 / +₹477,270 |
| `EXP-A1-ER-RV25` | `REG_SELECTIVE` | — | +₹814,480 / +₹496,194 | +₹820,192 / +₹493,107 | +₹821,115 / +₹520,518 | +₹829,863 / +₹496,066 |
| `EXP-A2-TP-RV25-ATR25` | `FIXED` | +₹1,345,922 / +₹1,024,989 | — | +₹1,255,556 / +₹959,643 | +₹1,197,623 / +₹975,525 | +₹1,203,501 / +₹998,903 |
| `EXP-A2-TP-RV25-ATR25` | `REG_HGBR` | — | +₹1,215,945 / +₹897,996 | +₹1,241,795 / +₹879,626 | +₹1,246,118 / +₹896,552 | +₹1,238,663 / +₹919,292 |
| `EXP-A5b-DTE-ADAPTIVE-DP80` | `FIXED` | +₹898,316 / +₹683,637 | — | — | — | — |
| `EXP-B1-POLE-UNLOCK` | `FIXED` | +₹891,891 / +₹624,038 | — | +₹943,882 / +₹655,909 | +₹936,507 / +₹625,785 | +₹943,617 / +₹651,695 |
| `EXP-B1-POLE-UNLOCK` | `REG_SELECTIVE` | — | +₹1,017,612 / +₹719,181 | +₹979,823 / +₹686,991 | +₹991,244 / +₹663,705 | +₹975,500 / +₹689,806 |
| `EXP-B1-POLE-UNLOCK` | `REG_HGBR` | — | +₹1,014,142 / +₹720,202 | +₹983,360 / +₹678,662 | +₹998,992 / +₹702,499 | +₹984,063 / +₹704,068 |
| `EXP-B2-HYBRID-FLOW` | `FIXED` | +₹1,210,233 / +₹847,638 | — | — | — | — |

**Honest Verdict on Option Greeks Scaling**:
- **On its own (`FIXED + G2/G3/G4` vs `G0_LINEAR`)**: Helped noisy-to-medium streams even at `26–28 DTE`. Live Actual Delta `G2` beat `G0` on baseline `EXP-A0-E10` (`+₹57.2k vs +₹32.4k` Delayed, `+76.7%`) AND on **`EXP-B1-POLE-UNLOCK FIXED`** (`+₹943.9k P / +₹655.9k D` vs `G0 +₹891.9k P / +₹624.0k D`) as well as Blind `Dec 03–04` (`+₹597.2k vs +₹531.4k` Delayed on `E10`; `+₹1,192.8k vs +₹1,143.0k` on `ER-BASE`). However, on `EXP-A2` (`~27 DTE`), far-expiry near-flat gamma caused `G2/G3/G4` to slightly trail `G0` (`+₹960k vs +₹1.025M` D).
- **Combining Regression + Live Greeks (`G2/G3/G4` vs `G1`)**: Asymmetric SL/TP with `G3_DELTA_GAMMA_BELOW` lifted `EXP-A0-E10 HGBR` Delayed (`+₹50.9k` vs `G1 +₹47.1k`), and `EXP-A1 REG_SELECTIVE G2` lifted `Core-8` (`+₹309.2k` vs `+₹299.2k` `G1`, `0.0%` DD), whereas on `EXP-B1 REG_SELECTIVE`/`HGBR` fixed assumed `delta` (`G1`: `+₹719.2k` / `+₹720.2k` D) remained cleaner than `G2` (`+₹687.0k` / `+₹678.7k` D) at `26–28 DTE` because live far-DTE gamma can nudge `TP` above intraday pullbacks.
- **Actionable Lesson**: Live Greeks scaling shows its true convexity edge near **weekly/monthly expiry (`DTE <= 7`)**, NOT at `27–28 DTE`. Re-running this contrast on full `Nov 16–Dec 16` cycle data (when `Dec 16–29` brings live Greeks across both high-DTE and low-DTE) is a must in Phase 3.

## 6. Complete 23-Track `AccuScore` Matrix — `EXP-A5b-DTE-ADAPTIVE-DP80__REG_DYN_STALL` (`12`d @ `₹250k`)
_#1 Overall 12-Day Delayed Execution Champion (+₹3,320,707 Delayed, 84.7% retention)._

| Accu# | Raw# | Track | Profile | Paper Net | Delayed Net | WR% | Expect/Tr | Grn Days | Top1 Share | Starved% | AccuScore |
|---:|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 2 | `structural_convexity_ATM` ★ | v2 | +₹230,473 | +₹208,933 | 41.1% | +₹185 | 12.0 | 13.7% | 5.0% | +570 |
| 2 | 5 | `trend_pullback_runner_ATM` ★ | v1 | +₹210,055 | +₹180,552 | 31.6% | +₹161 | 12.0 | 18.7% | 0.5% | +373 |
| 3 | 10 | `trend_pullback_ATM` | v1 | +₹193,560 | +₹164,528 | 32.5% | +₹148 | 12.0 | 15.6% | 0.4% | +359 |
| 4 | 6 | `adaptive_regime_ATM` | v2 | +₹208,803 | +₹173,651 | 34.2% | +₹157 | 10.0 | 19.4% | 4.2% | +341 |
| 5 | 1 | `volatility_expansion_ratchet_runner_ATM` ★ | v2 | +₹232,352 | +₹198,611 | 27.7% | +₹168 | 11.0 | 18.4% | 0.6% | +330 |
| 6 | 4 | `volatility_expansion_ATM` | v2 | +₹212,394 | +₹178,652 | 29.4% | +₹153 | 11.0 | 16.2% | 0.2% | +327 |
| 7 | 13 | `trend_pullback_v2_ITM1` | v2 | +₹176,680 | +₹144,444 | 32.1% | +₹132 | 12.0 | 22.1% | 3.7% | +317 |
| 8 | 3 | `fast_momentum_ATM` ★ | v1 | +₹224,093 | +₹192,250 | 27.6% | +₹174 | 11.0 | 14.4% | 1.7% | +311 |
| 9 | 9 | `adaptive_regime_ratchet_ATM` | v2 | +₹197,026 | +₹172,317 | 29.3% | +₹145 | 11.0 | 16.5% | 2.2% | +301 |
| 10 | 8 | `structural_convexity_runner_ATM` ★ | v2 | +₹202,562 | +₹184,378 | 33.8% | +₹162 | 9.0 | 22.2% | 4.5% | +286 |
| 11 | 7 | `volatility_expansion_ratchet_ATM` | v2 | +₹205,932 | +₹173,609 | 26.8% | +₹149 | 11.0 | 13.3% | 0.8% | +285 |
| 12 | 11 | `adaptive_regime_ratchet_runner_ATM` | v2 | +₹187,917 | +₹152,649 | 29.4% | +₹138 | 10.0 | 17.0% | 2.4% | +258 |
| 13 | 12 | `trend_pullback_v2_runner_ITM1` | v2 | +₹182,975 | +₹156,689 | 29.7% | +₹140 | 10.0 | 16.0% | 5.7% | +254 |
| 14 | 15 | `trend_pullback_runner_OTM` | v1 | +₹141,108 | +₹118,958 | 32.9% | +₹116 | 10.0 | 16.9% | 0.0% | +213 |
| 15 | 19 | `trend_pullback_OTM` | v1 | +₹130,584 | +₹101,620 | 33.9% | +₹108 | 10.0 | 16.2% | 0.0% | +201 |
| 16 | 20 | `micro_chandelier_ITM1` | v2 | +₹123,990 | +₹101,092 | 27.1% | +₹90 | 11.0 | 19.7% | 0.4% | +170 |
| 17 | 16 | `trend_pullback_ITM` | v1 | +₹133,900 | +₹112,776 | 29.8% | +₹112 | 9.0 | 22.9% | 0.7% | +156 |
| 18 | 17 | `fast_momentum_OTM` ★ | v1 | +₹131,500 | +₹100,043 | 27.2% | +₹109 | 10.0 | 18.9% | 0.4% | +152 |
| 19 | 21 | `micro_chandelier_runner_ITM1` | v2 | +₹122,799 | +₹91,615 | 27.0% | +₹89 | 10.0 | 15.3% | 0.6% | +152 |
| 20 | 14 | `fast_momentum_ITM` | v1 | +₹155,372 | +₹131,701 | 24.7% | +₹132 | 9.0 | 23.7% | 2.3% | +141 |
| 21 | 18 | `trend_pullback_runner_ITM` | v1 | +₹131,302 | +₹113,444 | 28.9% | +₹110 | 8.0 | 21.7% | 1.0% | +131 |
| 22 | 22 | `opening_thrust_convex_ATM` ★ | v2 | +₹99,607 | +₹95,077 | 52.4% | +₹431 | 9.0 | 20.0% | 0.2% | +106 |
| 23 | 23 | `opening_thrust_convex_runner_ATM` ★ | v2 | +₹85,335 | +₹73,120 | 41.9% | +₹373 | 7.0 | 27.4% | 0.4% | +51 |
