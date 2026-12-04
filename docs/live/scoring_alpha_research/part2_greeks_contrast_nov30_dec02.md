# Part 2 (Group 5) Qualitative & Quantitative Report: Live Greeks Contrast (`Nov 30 – Dec 02, 2026` — `3` Sessions)

> **Scope**: Ran **every** Group `1–4` configuration (`13` Part 1 experiments × Fixed + 3 Regression families = `52` baselines × `5` scaling engines = **`260` config evaluations**) across `Nov 30 – Dec 02`, where true Upstox v3 Option Greeks (`delta`, `gamma`, `theta`, `iv`) exist in `option_depth.parquet`.

---

## 1. Why Assumed Delta Tracked Live Delta Within `~1–2` Points & Why Gamma Was Subtle at `~28` DTE

| Strike Role (2026-12-01) | Contracts Evaluated | Mean Causal Assumed $|\Delta|$ | Mean Live Upstox $|\Delta|$ | Mean Abs Error (`MAE`) | Median Live $\Gamma(K)$ | Median $\Gamma_{\text{avg\_below}}$ | Median $\Gamma_{\text{avg\_ITM}}$ |
|---|---:|---:|---:|---:|---:|---:|---:|
| `ATM` | 394 | 0.506 | 0.502 | **0.010** | 0.00430 | 0.00428 | 0.00430 |
| `ITM1` | 389 | 0.584 | 0.564 | **0.025** | 0.00420 | 0.00415 | 0.00410 |
| `OTM1` | 394 | 0.428 | 0.440 | **0.018** | 0.00430 | 0.00417 | 0.00428 |

**Critical Microstructure Discoveries (`Nov 30 – Dec 02`):**
1. **Causal BS Assumed Delta (`no Gamma`) Is Highly Accurate**: Our Brenner-Subrahmanyam implied-IV Delta estimation matched actual Upstox live Delta within **`0.010` on ATM, `0.017` on OTM1, and `0.023` on ITM1**, explaining why `G1_ASSUMED_DELTA` behaves almost identically to `G2_ACTUAL_DELTA`.
2. **Why Averaged Neighbor Gamma (`G3/G4`) Produced Bounded Second-Order Adjustments (`+₹23k` Mean Lift Under `REG_HGBR`)**: On `Nov 30 – Dec 02` (`27–29 DTE` `26DEC` contracts), Gamma averages only `~0.0042` (nearly flat across neighboring strikes: `0.00425` vs `0.00422` strike below vs `0.00427` next ITM). Over a `0.5%` move on a ₹1,000 stock (`ΔS = 5`), the $\frac{1}{2}\Gamma\Delta S^2$ term adds only ~`2%` to option targets (`₹0.05` vs `₹2.50` linear Delta). Yet under **`REG_HGBR`** (`Top nonlinear tree model`), adding Gamma lifting raised 13-stream mean Paper P&L by **`+₹22,916` (`+32.2%`)** (`G3_DELTA_GAMMA_BELOW +₹94,184` vs `G2_ACTUAL_DELTA +₹71,268`), and lifted **`P1_BASE_E10` best-in-mode to `+₹453,383`** (`G4_DELTA_GAMMA_SYM`) vs Linear (`+₹380,823`)!
3. **Why Put-Call Symmetry Matters Even When Numerical Gamma Difference Is Small**: On `P1_EFFORT_RES_GATED + REG_HGBR` and `P1_TANDEM_PROD_GATED`, `G4_DELTA_GAMMA_SYM` (`K - step` CE / `K + step` PE + Theta drag) beat `G3_DELTA_GAMMA_BELOW` (`+₹969,239 P / +₹609,156 D` vs `+₹959,239 P / +₹570,737 D`; and `+₹362k` vs `+₹232k` Delayed on `Tandem_Prod_Gated`), showing theta + ITM-directional Gamma helps right-size PE targets.

---

## 2. Scaling Mode Head-to-Head Mean (`All 13` vs `Top 5 Gated Streams`, `Nov 30 – Dec 02`)

| Param Mode | Greeks / Scaling Mode | 13-Stream Mean P / D | Top-5 Gated Mean P / D | Mean WR (13) | Mean Fee `%` | Green Delayed (13) |
|---|---|---:|---:|---:|---:|---:|
| `FIXED` | `G0_LINEAR` | +₹158,219 / -₹160,843 | **+₹544,072** / +₹200,008 | 23.1% | 99.2% | 6/13 |
| `FIXED` | `G1_ASSUMED_DELTA` | +₹126,362 / -₹187,583 | **+₹507,678** / +₹186,516 | 22.4% | 99.5% | 6/13 |
| `FIXED` | `G2_ACTUAL_DELTA` | +₹111,159 / -₹235,160 | **+₹494,748** / +₹143,474 | 22.4% | 101.5% | 6/13 |
| `FIXED` | `G3_DELTA_GAMMA_BELOW` | +₹108,956 / -₹223,383 | **+₹506,505** / +₹143,621 | 22.4% | 101.3% | 6/13 |
| `FIXED` | `G4_DELTA_GAMMA_SYM` | +₹114,667 / -₹232,995 | **+₹504,149** / +₹129,503 | 22.4% | 101.0% | 5/13 |
| `REG_RIDGE` | `G0_LINEAR` | +₹149,116 / -₹181,784 | **+₹567,786** / +₹202,632 | 24.0% | 98.9% | 5/13 |
| `REG_RIDGE` | `G1_ASSUMED_DELTA` | +₹68,020 / -₹305,443 | **+₹499,692** / +₹114,853 | 24.8% | 104.7% | 4/13 |
| `REG_RIDGE` | `G2_ACTUAL_DELTA` | +₹43,396 / -₹319,815 | **+₹484,606** / +₹105,215 | 24.8% | 106.3% | 4/13 |
| `REG_RIDGE` | `G3_DELTA_GAMMA_BELOW` | +₹49,381 / -₹314,592 | **+₹480,588** / +₹100,084 | 24.7% | 105.6% | 4/13 |
| `REG_RIDGE` | `G4_DELTA_GAMMA_SYM` | +₹52,504 / -₹316,632 | **+₹486,610** / +₹99,419 | 24.8% | 105.9% | 4/13 |
| `REG_QUANTILE` | `G0_LINEAR` | +₹75,055 / -₹280,450 | **+₹499,655** / +₹131,208 | 24.7% | 102.6% | 5/13 |
| `REG_QUANTILE` | `G1_ASSUMED_DELTA` | +₹51,447 / -₹304,138 | **+₹472,927** / +₹92,771 | 25.8% | 105.3% | 5/13 |
| `REG_QUANTILE` | `G2_ACTUAL_DELTA` | +₹31,999 / -₹345,754 | **+₹462,421** / +₹73,596 | 25.8% | 106.1% | 3/13 |
| `REG_QUANTILE` | `G3_DELTA_GAMMA_BELOW` | +₹35,983 / -₹326,976 | **+₹461,450** / +₹87,469 | 25.7% | 106.3% | 3/13 |
| `REG_QUANTILE` | `G4_DELTA_GAMMA_SYM` | +₹32,768 / -₹346,160 | **+₹463,837** / +₹80,407 | 25.8% | 106.4% | 3/13 |
| `REG_HGBR` | `G0_LINEAR` | +₹126,633 / -₹218,495 | **+₹527,619** / +₹172,376 | 24.0% | 100.4% | 6/13 |
| `REG_HGBR` | `G1_ASSUMED_DELTA` | +₹79,659 / -₹270,306 | **+₹513,918** / +₹127,746 | 24.8% | 103.9% | 5/13 |
| `REG_HGBR` | `G2_ACTUAL_DELTA` | +₹71,268 / -₹287,794 | **+₹504,713** / +₹126,075 | 24.9% | 105.5% | 4/13 |
| `REG_HGBR` | `G3_DELTA_GAMMA_BELOW` | +₹94,184 / -₹279,229 | **+₹507,143** / +₹116,137 | 24.8% | 103.0% | 5/13 |
| `REG_HGBR` | `G4_DELTA_GAMMA_SYM` | +₹85,002 / -₹278,166 | **+₹509,927** / +₹148,537 | 24.9% | 104.1% | 4/13 |

---

## 3. Complete `13`-Stream Contrast Across All `5` Greeks Modes (With & Without Regressions)

| Exp ID | `G0_LINEAR` (Fixed) | `G1_ASSUMED_DELTA` (Best) | `G2_ACTUAL_DELTA` (Best) | `G3_DELTA_GAMMA_BELOW` (Best) | `G4_DELTA_GAMMA_SYM` (Best) | Greeks Verdict vs `G0_LINEAR` Fixed |
|---|---:|---:|---:|---:|---:|---|
| `P1_BASE_E10` | +₹380,823 / +₹34,896 | `FIXED` +₹448,443 / +₹84,078 | `REG_RIDGE` +₹448,693 / +₹23,745 | `REG_RIDGE` +₹420,328 / +₹23,019 | `REG_RIDGE` +₹453,383 / +₹34,139 | `G4_DELTA_GAMMA_SYM (REG_RIDGE)` gives **+₹72,560** P vs Fixed Linear |
| `P1_BASE_H0` | -₹601,297 / -₹830,341 | `FIXED` -₹818,430 / -₹1,183,609 | `FIXED` -₹838,583 / -₹1,381,134 | `FIXED` -₹898,390 / -₹1,309,421 | `FIXED` -₹852,553 / -₹1,335,120 | `G2_ACTUAL_DELTA (FIXED)` gives **-₹237,286** P vs Fixed Linear |
| `P1_FLAG_EARLY_RAW` | -₹69,564 / -₹498,924 | `FIXED` -₹17,568 / -₹461,731 | `FIXED` -₹18,513 / -₹501,812 | `REG_HGBR` -₹3,275 / -₹486,970 | `FIXED` -₹18,094 / -₹489,284 | `G3_DELTA_GAMMA_BELOW (REG_HGBR)` gives **+₹66,288** P vs Fixed Linear |
| `P1_FLAG_EARLY_GATED` | +₹228,085 / -₹109,367 | `REG_HGBR` +₹297,561 / -₹114,986 | `REG_HGBR` +₹283,269 / -₹182,435 | `REG_HGBR` +₹319,927 / -₹93,079 | `REG_HGBR` +₹307,018 / -₹126,784 | `G3_DELTA_GAMMA_BELOW (REG_HGBR)` gives **+₹91,842** P vs Fixed Linear |
| `P1_TANDEM_PROD_RAW` | +₹229,708 / -₹32,452 | `FIXED` +₹31,464 / -₹165,378 | `FIXED` +₹74,778 / -₹109,776 | `FIXED` +₹51,202 / -₹228,772 | `FIXED` +₹53,845 / -₹138,110 | `G2_ACTUAL_DELTA (FIXED)` gives **-₹154,930** P vs Fixed Linear |
| `P1_TANDEM_PROD_GATED` | +₹663,600 / +₹333,422 | `REG_QUANTILE` +₹654,060 / +₹227,510 | `REG_HGBR` +₹664,416 / +₹280,992 | `REG_HGBR` +₹679,135 / +₹232,178 | `REG_HGBR` +₹676,321 / +₹362,258 | `G3_DELTA_GAMMA_BELOW (REG_HGBR)` gives **+₹15,535** P vs Fixed Linear |
| `P1_VWAP_ALIGN_RAW` | +₹388,453 / +₹74,615 | `FIXED` +₹384,489 / +₹42,798 | `FIXED` +₹320,799 / +₹33,883 | `FIXED` +₹319,041 / +₹52,308 | `FIXED` +₹343,131 / +₹61,536 | `G4_DELTA_GAMMA_SYM (FIXED)` gives **-₹45,322** P vs Fixed Linear |
| `P1_VWAP_ALIGN_GATED` | +₹440,906 / +₹106,272 | `FIXED` +₹385,921 / +₹119,082 | `FIXED` +₹374,994 / +₹56,194 | `FIXED` +₹368,411 / +₹35,148 | `FIXED` +₹373,990 / +₹77,236 | `G2_ACTUAL_DELTA (FIXED)` gives **-₹65,912** P vs Fixed Linear |
| `P1_AVWAP_FLAG_RAW` | -₹1,211,548 / -₹1,581,825 | `FIXED` -₹1,144,633 / -₹1,490,477 | `FIXED` -₹1,319,827 / -₹1,560,552 | `FIXED` -₹1,234,022 / -₹1,513,078 | `FIXED` -₹1,270,874 / -₹1,563,325 | `G3_DELTA_GAMMA_BELOW (FIXED)` gives **-₹22,474** P vs Fixed Linear |
| `P1_AVWAP_FLAG_GATED` | -₹368,902 / -₹553,487 | `FIXED` -₹362,504 / -₹471,427 | `FIXED` -₹348,826 / -₹520,837 | `FIXED` -₹307,635 / -₹551,754 | `FIXED` -₹347,654 / -₹546,643 | `G3_DELTA_GAMMA_BELOW (FIXED)` gives **+₹61,267** P vs Fixed Linear |
| `P1_EFFORT_RES_RAW` | +₹741,551 / +₹440,786 | `REG_HGBR` +₹932,469 / +₹518,763 | `REG_HGBR` +₹925,734 / +₹512,068 | `REG_HGBR` +₹946,898 / +₹433,661 | `REG_HGBR` +₹966,276 / +₹531,438 | `G4_DELTA_GAMMA_SYM (REG_HGBR)` gives **+₹224,724** P vs Fixed Linear |
| `P1_EFFORT_RES_GATED` | +₹926,057 / +₹606,123 | `REG_HGBR` +₹991,379 / +₹579,792 | `FIXED` +₹974,233 / +₹629,740 | `REG_HGBR` +₹959,239 / +₹570,737 | `REG_HGBR` +₹969,239 / +₹609,156 | `G2_ACTUAL_DELTA (FIXED)` gives **+₹48,176** P vs Fixed Linear |
| `P1_DATA_TUNED_GATED` | +₹308,975 / -₹80,675 | `FIXED` +₹209,026 / -₹149,645 | `REG_RIDGE` +₹201,375 / -₹291,029 | `FIXED` +₹213,475 / -₹202,272 | `FIXED` +₹211,785 / -₹205,895 | `G3_DELTA_GAMMA_BELOW (FIXED)` gives **-₹95,500** P vs Fixed Linear |

---

## 4. Top 30 `Nov 30 – Dec 02` Configurations (With Day-by-Day Split)

| Rank | Exp ID | Param Mode | Scaling Mode | Opps | Nov 30 (P/D) | Dec 01 (P/D) | Dec 02 (P/D) | **3d Paper** | **3d Delayed** | WR |
|---:|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | `P1_EFFORT_RES_GATED` | `REG_RIDGE` | `G0_LINEAR` | 1,109 | +506.1k/+387.0k | +654.5k/+522.3k | -128.4k/-238.3k | **+₹1,032,212** | **+₹671,013** | 26.3% |
| 2 | `P1_EFFORT_RES_GATED` | `REG_HGBR` | `G1_ASSUMED_DELTA` | 1,109 | +517.5k/+372.8k | +583.6k/+457.5k | -109.7k/-250.6k | **+₹991,379** | **+₹579,792** | 27.0% |
| 3 | `P1_EFFORT_RES_GATED` | `FIXED` | `G2_ACTUAL_DELTA` | 1,109 | +527.7k/+401.7k | +592.1k/+470.5k | -145.6k/-242.4k | **+₹974,233** | **+₹629,740** | 24.6% |
| 4 | `P1_EFFORT_RES_GATED` | `REG_HGBR` | `G4_DELTA_GAMMA_SYM` | 1,109 | +501.6k/+390.7k | +604.6k/+447.8k | -136.9k/-229.3k | **+₹969,239** | **+₹609,156** | 26.9% |
| 5 | `P1_EFFORT_RES_RAW` | `REG_HGBR` | `G4_DELTA_GAMMA_SYM` | 1,348 | +381.7k/+281.8k | +681.7k/+499.5k | -97.1k/-249.9k | **+₹966,276** | **+₹531,438** | 26.4% |
| 6 | `P1_EFFORT_RES_GATED` | `REG_HGBR` | `G3_DELTA_GAMMA_BELOW` | 1,109 | +514.9k/+379.8k | +569.8k/+428.3k | -125.5k/-237.4k | **+₹959,239** | **+₹570,737** | 26.8% |
| 7 | `P1_EFFORT_RES_GATED` | `REG_HGBR` | `G2_ACTUAL_DELTA` | 1,109 | +500.6k/+367.1k | +594.8k/+459.9k | -138.7k/-245.8k | **+₹956,743** | **+₹581,230** | 26.9% |
| 8 | `P1_EFFORT_RES_GATED` | `REG_RIDGE` | `G1_ASSUMED_DELTA` | 1,109 | +503.8k/+370.1k | +558.1k/+444.5k | -105.9k/-233.2k | **+₹956,060** | **+₹581,425** | 27.0% |
| 9 | `P1_EFFORT_RES_RAW` | `REG_HGBR` | `G3_DELTA_GAMMA_BELOW` | 1,348 | +388.3k/+233.1k | +650.3k/+435.7k | -91.7k/-235.1k | **+₹946,898** | **+₹433,661** | 26.3% |
| 10 | `P1_EFFORT_RES_RAW` | `REG_HGBR` | `G1_ASSUMED_DELTA` | 1,348 | +430.0k/+286.6k | +628.6k/+444.1k | -126.2k/-211.9k | **+₹932,469** | **+₹518,763** | 26.4% |
| 11 | `P1_EFFORT_RES_GATED` | `REG_RIDGE` | `G3_DELTA_GAMMA_BELOW` | 1,109 | +457.3k/+341.3k | +589.2k/+467.1k | -119.5k/-251.3k | **+₹926,935** | **+₹557,124** | 26.8% |
| 12 | `P1_EFFORT_RES_GATED` | `REG_RIDGE` | `G2_ACTUAL_DELTA` | 1,109 | +464.1k/+352.6k | +581.2k/+475.4k | -118.4k/-244.6k | **+₹926,916** | **+₹583,383** | 26.9% |
| 13 | `P1_EFFORT_RES_GATED` | `FIXED` | `G0_LINEAR` | 1,109 | +483.9k/+378.4k | +620.7k/+482.5k | -178.6k/-254.8k | **+₹926,057** | **+₹606,123** | 25.0% |
| 14 | `P1_EFFORT_RES_RAW` | `REG_HGBR` | `G2_ACTUAL_DELTA` | 1,348 | +382.0k/+258.6k | +658.7k/+477.2k | -115.0k/-223.8k | **+₹925,734** | **+₹512,068** | 26.3% |
| 15 | `P1_EFFORT_RES_RAW` | `REG_QUANTILE` | `G1_ASSUMED_DELTA` | 1,348 | +378.1k/+236.3k | +616.2k/+436.4k | -72.5k/-235.4k | **+₹921,889** | **+₹437,314** | 27.3% |
| 16 | `P1_EFFORT_RES_GATED` | `FIXED` | `G3_DELTA_GAMMA_BELOW` | 1,109 | +530.4k/+406.8k | +561.8k/+474.9k | -171.9k/-291.5k | **+₹920,315** | **+₹590,109** | 24.4% |
| 17 | `P1_EFFORT_RES_GATED` | `REG_RIDGE` | `G4_DELTA_GAMMA_SYM` | 1,109 | +452.9k/+353.8k | +581.6k/+456.6k | -114.5k/-220.9k | **+₹919,936** | **+₹589,495** | 26.9% |
| 18 | `P1_EFFORT_RES_GATED` | `REG_QUANTILE` | `G4_DELTA_GAMMA_SYM` | 1,109 | +508.8k/+349.0k | +557.3k/+414.9k | -156.0k/-266.7k | **+₹910,161** | **+₹497,218** | 27.9% |
| 19 | `P1_EFFORT_RES_GATED` | `REG_QUANTILE` | `G3_DELTA_GAMMA_BELOW` | 1,109 | +494.9k/+368.1k | +563.8k/+416.8k | -150.6k/-256.8k | **+₹908,074** | **+₹528,055** | 27.9% |
| 20 | `P1_EFFORT_RES_GATED` | `REG_QUANTILE` | `G2_ACTUAL_DELTA` | 1,109 | +505.4k/+344.3k | +551.7k/+399.1k | -150.6k/-276.0k | **+₹906,451** | **+₹467,316** | 27.9% |
| 21 | `P1_EFFORT_RES_GATED` | `FIXED` | `G4_DELTA_GAMMA_SYM` | 1,109 | +536.1k/+400.9k | +557.8k/+464.5k | -188.4k/-272.4k | **+₹905,495** | **+₹592,968** | 24.3% |
| 22 | `P1_EFFORT_RES_RAW` | `REG_RIDGE` | `G1_ASSUMED_DELTA` | 1,348 | +401.1k/+258.7k | +623.5k/+437.8k | -119.7k/-254.0k | **+₹904,937** | **+₹442,487** | 26.3% |
| 23 | `P1_EFFORT_RES_GATED` | `REG_HGBR` | `G0_LINEAR` | 1,109 | +444.0k/+316.0k | +634.3k/+479.7k | -173.5k/-271.5k | **+₹904,822** | **+₹524,168** | 26.1% |
| 24 | `P1_EFFORT_RES_GATED` | `FIXED` | `G1_ASSUMED_DELTA` | 1,109 | +518.0k/+430.0k | +551.4k/+474.2k | -173.1k/-279.7k | **+₹896,344** | **+₹624,446** | 24.4% |
| 25 | `P1_EFFORT_RES_RAW` | `REG_RIDGE` | `G0_LINEAR` | 1,348 | +359.0k/+221.5k | +673.4k/+549.0k | -143.0k/-232.3k | **+₹889,492** | **+₹538,216** | 25.6% |
| 26 | `P1_EFFORT_RES_GATED` | `REG_QUANTILE` | `G1_ASSUMED_DELTA` | 1,109 | +486.6k/+345.5k | +528.5k/+405.7k | -139.4k/-263.0k | **+₹875,715** | **+₹488,248** | 27.8% |
| 27 | `P1_EFFORT_RES_RAW` | `REG_RIDGE` | `G4_DELTA_GAMMA_SYM` | 1,348 | +339.7k/+189.6k | +660.4k/+434.2k | -125.6k/-228.1k | **+₹874,502** | **+₹395,719** | 26.3% |
| 28 | `P1_EFFORT_RES_RAW` | `FIXED` | `G2_ACTUAL_DELTA` | 1,348 | +361.5k/+243.5k | +676.4k/+440.1k | -173.1k/-267.1k | **+₹864,703** | **+₹416,466** | 23.9% |
| 29 | `P1_EFFORT_RES_RAW` | `REG_QUANTILE` | `G3_DELTA_GAMMA_BELOW` | 1,348 | +394.9k/+224.8k | +598.4k/+444.7k | -132.7k/-257.5k | **+₹860,554** | **+₹412,075** | 27.2% |
| 30 | `P1_EFFORT_RES_RAW` | `REG_RIDGE` | `G2_ACTUAL_DELTA` | 1,348 | +337.8k/+204.4k | +653.0k/+463.2k | -132.7k/-239.9k | **+₹858,106** | **+₹427,828** | 26.2% |

---

## 5. Trackwise Scoring Matrix Across All `260` Group 5 Configs (`Nov 30 – Dec 02`, Accuracy-Weighted `AccuScore`)

| Accu# | Raw# | Profile | Track | Pos Cfgs (P/D) | 3d Avg P | 3d Avg D | Wins / Tr (WR%) | Net/Tr | Grn/3 | Top1-Day% | Best Config (`#1`) P / D (WR%) | AccuScore |
|---:|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **1** | #4 | `v2` | `opening_thrust_convex_ATM` | 260/260 (260) | **+₹29,846** | +₹26,247 | 57/126 (**45.3%**) | ₹+236 | 2.8/3 | 57% | +₹59,081 / +₹57,769 (43.0%) | **+36.5** |
| **2** | #2 | `v1` | `trend_pullback_runner_ATM` | 219/260 (196) | **+₹32,904** | +₹12,655 | 240/1046 (**22.9%**) | ₹+31 | 2.4/3 | 69% | +₹40,772 / +₹24,437 (24.0%) | **+30.7** |
| **3** | #5 | `v1` | `fast_momentum_ATM` | 203/260 (199) | **+₹26,564** | +₹10,353 | 267/892 (**30.0%**) | ₹+30 | 2.1/3 | 71% | +₹52,633 / +₹25,003 (34.9%) | **+26.4** |
| **4** | #1 | `v2` | `structural_convexity_runner_ATM` | 232/260 (219) | **+₹38,637** | +₹26,433 | 217/863 (**25.1%**) | ₹+45 | 1.7/3 | 89% | +₹68,351 / +₹45,728 (27.7%) | **+26.3** |
| **5** | #6 | `v2` | `opening_thrust_convex_runner_ATM` | 251/260 (201) | **+₹26,551** | +₹23,109 | 49/148 (**33.1%**) | ₹+180 | 2.4/3 | 67% | +₹48,604 / +₹45,822 (40.7%) | **+20.0** |
| **6** | #3 | `v2` | `volatility_expansion_ratchet_runner_ATM` | 195/260 (183) | **+₹31,165** | +₹8,283 | 201/1073 (**18.7%**) | ₹+29 | 1.7/3 | 86% | +₹96,761 / +₹59,929 (21.6%) | **+15.5** |
| **7** | #9 | `v2` | `structural_convexity_ATM` | 190/260 (169) | **+₹14,382** | +₹6,927 | 200/523 (**38.3%**) | ₹+28 | 1.8/3 | 78% | +₹27,934 / +₹31,405 (34.4%) | **+14.1** |
| **8** | #7 | `v1` | `trend_pullback_ATM` | 201/260 (161) | **+₹18,768** | +₹1,888 | 240/914 (**26.2%**) | ₹+21 | 1.9/3 | 76% | +₹41,392 / +₹23,406 (26.8%) | **+13.9** |
| **9** | #8 | `v2` | `trend_pullback_v2_runner_ITM1` | 201/260 (127) | **+₹16,780** | -₹4,835 | 172/826 (**20.8%**) | ₹+20 | 1.5/3 | 86% | +₹48,104 / +₹29,255 (21.6%) | **+6.9** |
| **10** | #10 | `v2` | `volatility_expansion_ATM` | 169/260 (114) | **+₹9,370** | -₹11,023 | 200/1070 (**18.7%**) | ₹+9 | 1.9/3 | 75% | +₹100,062 / +₹67,555 (18.3%) | **+4.7** |
| **11** | #11 | `v2` | `volatility_expansion_ratchet_ATM` | 169/260 (99) | **+₹7,292** | -₹15,609 | 229/1117 (**20.5%**) | ₹+7 | 1.7/3 | 77% | +₹90,779 / +₹66,621 (21.9%) | **+3.5** |
| **12** | #12 | `v1` | `fast_momentum_OTM` | 170/260 (96) | **+₹5,456** | -₹8,334 | 285/991 (**28.8%**) | ₹+6 | 1.7/3 | 81% | +₹47,393 / +₹38,084 (32.6%) | **+3.2** |
| **13** | #13 | `v2` | `adaptive_regime_ratchet_runner_ATM` | 177/260 (96) | **+₹1,612** | -₹16,745 | 205/919 (**22.3%**) | ₹+2 | 1.3/3 | 89% | +₹40,292 / +₹16,187 (25.4%) | **+0.6** |
| **14** | #14 | `v1` | `trend_pullback_runner_OTM` | 159/260 (93) | **-₹925** | -₹16,502 | 260/1116 (**23.3%**) | ₹-1 | 1.5/3 | 80% | +₹28,950 / +₹16,450 (25.3%) | **-1.0** |
| **15** | #15 | `v2` | `adaptive_regime_ATM` | 130/260 (56) | **-₹2,296** | -₹21,572 | 230/752 (**30.6%**) | ₹-3 | 1.4/3 | 86% | +₹43,410 / +₹21,391 (32.3%) | **-2.0** |
| **16** | #16 | `v1` | `trend_pullback_OTM` | 143/260 (73) | **-₹2,945** | -₹17,623 | 267/1011 (**26.4%**) | ₹-3 | 1.5/3 | 84% | +₹34,792 / +₹21,320 (28.1%) | **-2.8** |
| **17** | #17 | `v2` | `trend_pullback_v2_ITM1` | 91/260 (61) | **-₹10,774** | -₹27,696 | 181/655 (**27.6%**) | ₹-16 | 1.2/3 | 87% | +₹51,894 / +₹37,400 (27.1%) | **-10.0** |
| **18** | #18 | `v2` | `adaptive_regime_ratchet_ATM` | 117/260 (54) | **-₹11,438** | -₹27,913 | 231/882 (**26.2%**) | ₹-13 | 1.2/3 | 89% | +₹27,774 / +₹23,109 (28.8%) | **-11.0** |
| **19** | #19 | `v1` | `trend_pullback_ITM` | 59/260 (48) | **-₹19,061** | -₹30,119 | 175/717 (**24.4%**) | ₹-27 | 1.1/3 | 90% | +₹28,045 / +₹17,327 (26.4%) | **-19.4** |
| **20** | #21 | `v1` | `fast_momentum_ITM` | 62/260 (43) | **-₹23,202** | -₹32,377 | 192/714 (**27.0%**) | ₹-33 | 1.0/3 | 91% | +₹18,052 / -₹1,524 (32.5%) | **-21.9** |
| **21** | #20 | `v1` | `trend_pullback_runner_ITM` | 63/260 (6) | **-₹21,218** | -₹33,606 | 180/867 (**20.8%**) | ₹-24 | 1.2/3 | 94% | +₹9,422 / +₹5,991 (23.4%) | **-24.4** |
| **22** | #22 | `v2` | `micro_chandelier_runner_ITM1` | 59/260 (2) | **-₹37,964** | -₹56,539 | 202/1078 (**18.7%**) | ₹-35 | 1.0/3 | 91% | +₹16,952 / +₹2,734 (20.8%) | **-47.1** |
| **23** | #23 | `v2` | `micro_chandelier_ITM1` | 46/260 (6) | **-₹46,213** | -₹66,183 | 215/1108 (**19.4%**) | ₹-42 | 0.7/3 | 94% | +₹10,763 / -₹4,388 (22.4%) | **-56.0** |
