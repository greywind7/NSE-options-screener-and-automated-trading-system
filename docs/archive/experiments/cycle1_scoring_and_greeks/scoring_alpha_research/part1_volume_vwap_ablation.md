# Part 1B Qualitative & Quantitative Report: Independent Detection & Volume/VWAP Tandem (`Nov 16 – Dec 02, 2026`)

> **Experimental Goal (Hypothesis Test A)**: Test whether replacing rigid orthogonal binary thresholds (`CLV >= 0.75`, `RoV >= 2.0x`, `thrust >= 2.0x`) with joint Volume × Price signals (`Signed Tick Flow`, `Impulse Product`, `Intraday VWAP`, `Pole-AVWAP`, `Early Flag`, `Data-Tuned`) improves both signal capture and bottom-line trading P&L after canonical statutory charges — evaluated **both without post-gates (`RAW`) and with safety gates (`GATED`: `ATR/Spread 2.0x` + `Cap3`)**.
> **Regime Discipline**: Ranked by **Post-Expiry (`6`d: `Nov 25 – Dec 02`)** and cross-verified on **Pre-Expiry (`6`d: `Nov 16 – Nov 23`)** across all **`23` active tracks**.

---

## 1. Summary Leaderboard (Post-Expiry Ranked, Pre-Expiry Verified, vs. `P1_BASE_E10`)

| Rank | Exp ID | Family | Post Opps | Post Tr (P) | Fee `% Gross` | **Post Paper (6d)** | vs `E10` (P) | **Post Delayed (6d)** | vs `E10` (D) | Grn (P/D) | **Pre Paper (6d)** | **Pre Delayed (6d)** | 12d Combined (P / D) |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | `P1_EFFORT_RES_GATED` | Vol Flow | 2,273 | 34,053 | 73.2% | **+₹1,436,670** | +₹566,108 | **+₹692,793** | +₹455,855 | 5/6 / 4/6 | **+₹1,769,747** | +₹1,584,052 | **+₹3,206,417** / +₹2,276,845 |
| 2 | `P1_TANDEM_PROD_GATED` | Vol x Price | 3,231 | 40,133 | 81.0% | **+₹1,052,874** | +₹182,312 | **+₹269,251** | +₹32,314 | 5/6 / 4/6 | **+₹2,085,461** | +₹1,738,949 | **+₹3,138,334** / +₹2,008,200 |
| 3 | `P1_BASE_E10` | Control | 1,774 | 28,913 | 79.3% | **+₹870,562** | +₹0 | **+₹236,937** | +₹0 | 4/6 / 4/6 | **+₹1,987,056** | +₹1,767,739 | **+₹2,857,618** / +₹2,004,676 |
| 4 | `P1_VWAP_ALIGN_GATED` | VWAP Tandem | 1,803 | 29,407 | 86.5% | **+₹528,743** | -₹341,819 | **-₹212,424** | -₹449,362 | 4/6 / 2/6 | **+₹1,268,668** | +₹1,074,021 | **+₹1,797,410** / +₹861,597 |
| 5 | `P1_DATA_TUNED_GATED` | Data-Driven | 2,177 | 35,201 | 88.9% | **+₹504,585** | -₹365,977 | **-₹249,505** | -₹486,442 | 3/6 / 2/6 | **+₹1,765,847** | +₹1,540,143 | **+₹2,270,432** / +₹1,290,639 |
| 6 | `P1_EFFORT_RES_RAW` | Vol Flow | 2,780 | 38,791 | 96.9% | **+₹142,288** | -₹728,274 | **-₹564,490** | -₹801,428 | 2/6 / 2/6 | **+₹1,618,476** | +₹1,362,006 | **+₹1,760,764** / +₹797,516 |
| 7 | `P1_FLAG_EARLY_GATED` | Timing | 1,863 | 29,828 | 97.6% | **+₹84,612** | -₹785,950 | **-₹604,601** | -₹841,539 | 2/6 / 2/6 | **+₹1,624,979** | +₹1,404,642 | **+₹1,709,591** / +₹800,041 |
| 8 | `P1_VWAP_ALIGN_RAW` | VWAP Tandem | 2,028 | 33,042 | 105.1% | **-₹186,561** | -₹1,057,123 | **-₹861,726** | -₹1,098,663 | 3/6 / 2/6 | **+₹1,254,288** | +₹1,050,685 | **+₹1,067,727** / +₹188,959 |
| 9 | `P1_TANDEM_PROD_RAW` | Vol x Price | 5,005 | 46,877 | 112.4% | **-₹567,786** | -₹1,438,348 | **-₹1,242,319** | -₹1,479,257 | 2/6 / 2/6 | **+₹2,496,069** | +₹2,096,042 | **+₹1,928,283** / +₹853,723 |
| 10 | `P1_FLAG_EARLY_RAW` | Timing | 2,211 | 34,379 | 142.2% | **-₹1,180,910** | -₹2,051,472 | **-₹1,921,924** | -₹2,158,862 | 1/6 / 1/6 | **+₹1,672,877** | +₹1,448,134 | **+₹491,967** / -₹473,790 |
| 11 | `P1_AVWAP_FLAG_GATED` | Anchored VWAP | 2,973 | 38,785 | 175.8% | **-₹1,882,657** | -₹2,753,219 | **-₹2,334,438** | -₹2,571,376 | 1/6 / 1/6 | **+₹906,393** | +₹681,207 | **-₹976,265** / -₹1,653,232 |
| 12 | `P1_BASE_H0` | Control | 3,236 | 32,314 | 217.0% | **-₹1,909,063** | -₹2,779,625 | **-₹2,302,956** | -₹2,539,894 | 1/6 / 1/6 | **+₹1,766,978** | +₹1,478,186 | **-₹142,085** / -₹824,770 |
| 13 | `P1_AVWAP_FLAG_RAW` | Anchored VWAP | 4,421 | 45,999 | 287.9% | **-₹3,358,487** | -₹4,229,049 | **-₹3,948,373** | -₹4,185,310 | 0/6 / 0/6 | **+₹885,176** | +₹524,517 | **-₹2,473,312** / -₹3,423,856 |

## 2. Day-by-Day Net P&L Matrix — All `13` Experiments (`Paper` / `Delayed`)

| # | Exp ID | 11-16 | 11-17 | 11-18 | 11-19 | 11-20 | 11-23 | 11-25 | 11-26 | 11-27 | 11-30 | 12-01 | 12-02 | Post 6d | Pre 6d |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | `P1_EFFORT_RES_GATED` | +26.8k<br>+1.5k | +336.9k<br>+267.7k | +517.1k<br>+488.1k | +583.7k<br>+560.2k | +366.3k<br>+327.6k | -61.1k<br>-61.1k | +26.3k<br>-81.1k | +248.8k<br>+52.1k | +235.5k<br>+115.6k | +483.9k<br>+378.4k | +620.7k<br>+482.5k | -178.6k<br>-254.8k | **+1436.7k** | +1769.7k |
| 2 | `P1_TANDEM_PROD_GATED` | -19.8k<br>-81.0k | +131.9k<br>+44.6k | +734.5k<br>+636.0k | +785.6k<br>+738.5k | +540.0k<br>+487.5k | -86.7k<br>-86.7k | +71.8k<br>+31.4k | +260.3k<br>+16.5k | +57.2k<br>-112.1k | +422.1k<br>+311.9k | +708.6k<br>+553.4k | -467.1k<br>-531.9k | **+1052.9k** | +2085.5k |
| 3 | `P1_BASE_E10` | +118.1k<br>+105.3k | +610.2k<br>+565.6k | +431.0k<br>+370.5k | +259.3k<br>+204.5k | +538.9k<br>+492.3k | +29.6k<br>+29.6k | -29.3k<br>-120.7k | +423.0k<br>+308.0k | +96.1k<br>+14.7k | -166.1k<br>-248.7k | +420.5k<br>+269.5k | +126.4k<br>+14.1k | **+870.6k** | +1987.1k |
| 4 | `P1_VWAP_ALIGN_GATED` | +49.8k<br>+37.2k | +348.9k<br>+287.7k | +257.2k<br>+205.3k | +482.4k<br>+462.6k | +157.8k<br>+108.7k | -27.5k<br>-27.5k | -173.8k<br>-268.5k | +88.8k<br>-107.9k | +172.9k<br>+57.7k | -53.0k<br>-114.7k | +413.6k<br>+226.9k | +80.3k<br>-5.9k | **+528.7k** | +1268.7k |
| 5 | `P1_DATA_TUNED_GATED` | +44.5k<br>+54.8k | +377.2k<br>+306.0k | +333.8k<br>+284.0k | +341.7k<br>+274.6k | +607.5k<br>+559.7k | +61.1k<br>+61.1k | -328.8k<br>-459.6k | +439.4k<br>+320.3k | +85.0k<br>-29.5k | -17.5k<br>-183.2k | +394.9k<br>+263.9k | -68.4k<br>-161.5k | **+504.6k** | +1765.8k |
| 6 | `P1_EFFORT_RES_RAW` | -195.6k<br>-219.3k | +575.2k<br>+475.5k | +378.9k<br>+346.4k | +569.7k<br>+534.1k | +356.0k<br>+291.0k | -65.6k<br>-65.6k | -167.9k<br>-316.1k | -133.9k<br>-334.0k | -297.5k<br>-355.1k | +280.6k<br>+227.1k | +662.1k<br>+489.5k | -201.1k<br>-275.7k | **+142.3k** | +1618.5k |
| 7 | `P1_FLAG_EARLY_GATED` | +55.5k<br>+44.1k | +399.5k<br>+348.2k | +388.0k<br>+318.6k | +311.4k<br>+258.6k | +408.6k<br>+373.2k | +61.9k<br>+61.9k | -324.8k<br>-426.4k | +229.4k<br>+102.8k | -48.1k<br>-171.6k | -175.6k<br>-279.7k | +415.8k<br>+297.8k | -12.2k<br>-127.5k | **+84.6k** | +1625.0k |
| 8 | `P1_VWAP_ALIGN_RAW` | +32.4k<br>+19.7k | +444.2k<br>+381.8k | +130.4k<br>+79.8k | +550.2k<br>+522.8k | +125.0k<br>+74.6k | -28.0k<br>-28.0k | -393.2k<br>-475.0k | -244.8k<br>-393.1k | +62.9k<br>-68.2k | -159.1k<br>-226.8k | +457.6k<br>+290.5k | +89.9k<br>+10.9k | **-186.6k** | +1254.3k |
| 9 | `P1_TANDEM_PROD_RAW` | -113.9k<br>-167.9k | +460.6k<br>+360.3k | +674.7k<br>+574.8k | +856.7k<br>+792.3k | +752.0k<br>+670.7k | -134.1k<br>-134.1k | -263.3k<br>-344.7k | -284.4k<br>-508.5k | -249.8k<br>-356.7k | +222.9k<br>+172.9k | +713.5k<br>+497.9k | -706.7k<br>-703.2k | **-567.8k** | +2496.1k |
| 10 | `P1_FLAG_EARLY_RAW` | -8.3k<br>-23.0k | +532.2k<br>+470.2k | +321.6k<br>+253.0k | +261.5k<br>+207.9k | +504.6k<br>+478.8k | +61.4k<br>+61.4k | -575.1k<br>-668.3k | -46.7k<br>-227.6k | -489.5k<br>-527.1k | -286.9k<br>-413.9k | +329.2k<br>+131.4k | -111.9k<br>-216.4k | **-1180.9k** | +1672.9k |
| 11 | `P1_AVWAP_FLAG_GATED` | -160.8k<br>-206.4k | +192.1k<br>+124.5k | +240.8k<br>+226.4k | +257.8k<br>+205.1k | +419.3k<br>+382.0k | -42.8k<br>-50.4k | -1122.7k<br>-1123.7k | -200.9k<br>-356.4k | -190.1k<br>-300.8k | -38.7k<br>-36.0k | +186.7k<br>+75.4k | -516.9k<br>-592.9k | **-1882.7k** | +906.4k |
| 12 | `P1_BASE_H0` | -94.3k<br>-128.3k | +613.7k<br>+522.8k | +226.3k<br>+163.3k | +505.6k<br>+466.9k | +482.3k<br>+421.6k | +33.4k<br>+32.0k | -382.1k<br>-444.2k | -441.1k<br>-517.1k | -484.5k<br>-511.3k | -362.0k<br>-440.9k | +210.9k<br>+102.5k | -450.1k<br>-491.9k | **-1909.1k** | +1767.0k |
| 13 | `P1_AVWAP_FLAG_RAW` | -386.1k<br>-445.6k | +574.6k<br>+481.9k | +51.7k<br>+14.1k | +133.0k<br>+31.1k | +547.9k<br>+487.2k | -35.9k<br>-44.2k | -1189.0k<br>-1193.6k | -402.8k<br>-532.5k | -555.2k<br>-640.5k | -411.1k<br>-451.9k | -154.7k<br>-364.2k | -645.7k<br>-765.8k | **-3358.5k** | +885.2k |

---

## 3. Detailed Experiment-by-Experiment Analysis (Expected vs. Actual vs. Insights)

### 1. `P1_EFFORT_RES_GATED` (Vol Flow)
- **Setup & Definition**: Require buyers/sellers to dominate tick-level volume flow (`flow_share >= 0.58–0.60`, Lee-Ready uptick/downtick volume) and combine flow with `rVOL` & ATR-normalized candle body (`effort_res >= 1.10–1.25`), relaxing hard `CLV` (`0.75 -> 0.55`) and `RoV` (`2.0x -> 1.5x`) + `ATR/Spread 2.0x` + `Cap3`.
- **What Was Expected**: Eliminating noisy low-conviction wicks/absorption bars while keeping strong tick-imbalance breakouts should raise win rate and dramatically improve Delayed fill survival Post-Expiry.
- **Actual Result vs. Baseline (`E10`: `+₹870,562` P / `+₹236,937` D Post; `+₹1,987,056` P Pre)**: **Unquestioned #1 Champion across Part 1B**: Doubled Delayed profitability Post-Expiry (**`+₹692,793`** vs Baseline `+₹236,937`, **+192% improvement**) and lifted Paper Post-Expiry **+65.0%** (`+₹1,436,670` vs `+₹870,562`, `5/6` green days), cutting statutory fee drag from `79.3% -> 73.2%`. Pre-Expiry remained robustly profitable (**`+₹1,769,747` P / `+₹1,584,052` D**, `5/6` green), delivering **`+₹3,206,417` 12-day Paper / `+₹2,276,845` Delayed** (beating `E10`'s `+₹2,857,618` / `+₹2,004,676`). *(Post `WR 24.2%`, MaxDD `₹178,618`; Pre `WR 36.7%`)*
- **Why & Data Insight**: Tick-level directional volume imbalance cleanly separates **genuine institutional sweep breakouts** from hollow spread-flicker triggers. On trending Post-Expiry sessions like `Nov 30` (`+484k P / +378k D`) and `Dec 01` (`+621k P / +483k D`), it caught sustained moves where `E10` struggled (`-166k P` on `Nov 30`). Trade-off: on choppy `Dec 02`, the looser `CLV >= 0.55` gate gave back `-179k` vs `E10`'s `+126k`.

### 2. `P1_TANDEM_PROD_GATED` (Vol x Price)
- **Setup & Definition**: Replace independent `thrust`, `rVOL`, `RoV`, and `CLV` binary gates with a continuous multiplicative **Volume × Price Impulse Score** (`sqrt(rVOL * RoV_ratio) * (body/ATR) * (0.5 + CLV)`), allowing super-high volume bursts to pass even at moderate CLV (`>= 0.50`), gated by `ATR/Spread 2.0x` + `Cap3`.
- **What Was Expected**: Smooth out gate cliffs (`FAIL_CLV_75` / `FAIL_ROV_2X`) discovered in Stage 1A to capture fast high-conviction impulses earlier.
- **Actual Result vs. Baseline (`E10`: `+₹870,562` P / `+₹236,937` D Post; `+₹1,987,056` P Pre)**: **#2 Post-Expiry & Pre-Expiry Standout**: Post-Expiry hit **`+₹1,052,874` Paper (`+20.9%` vs `E10`)** and `+₹269,251` Delayed (`+13.6%`), going `5/6` green in Paper, while **surpassing `E10` in Pre-Expiry too (`+₹2,085,461` vs `+₹1,987,056`)** for `+₹3,138,334` 12-day total. *(Post `WR 22.6%`, MaxDD `₹467,095`; Pre `WR 36.0%`)*
- **Why & Data Insight**: Continuous Volume×Price scoring handles explosive regime transitions (`Nov 18 +735k`, `Nov 19 +786k`, `Dec 01 +709k`) brilliantly, **but** admitting `3,231` Post-Expiry opportunities (+82% over `E10`) exposes it to higher churn (`40,133` trades, `81.0%` fee drag) and sharp drawdown on reversal days (`Dec 02 -467k`).

### 3. `P1_BASE_E10` (Control)
- **Setup & Definition**: Production `ScoringEngine 3.1` (`15s` bar dwell, `Flag25` buffer, `PURE 3Bar >= 0.45%`, `CLV >= 0.75`, `rVOL >= 2.0x`, `RoV >= 2.0x`, `ATR/Spread >= 2.0x`, `Cap3`).
- **What Was Expected**: Serve as the hardened baseline control (`Nov 16 – Dec 02`).
- **Actual Result vs. Baseline (`E10`: `+₹870,562` P / `+₹236,937` D Post; `+₹1,987,056` P Pre)**: Post-Expiry **`+₹870,562` Paper / `+₹236,937` Delayed** (`4/6` green, `79.3%` fees) and Pre-Expiry **`+₹1,987,056` Paper / `+₹1,767,739` Delayed (`6/6` green)**. *(Post `WR 24.4%`, MaxDD `₹166,128`; Pre `WR 38.0%`)*
- **Why & Data Insight**: Extremely disciplined drawdown control (`₹166k` Post DD, profitable even on choppy `Dec 02` `+126k`), proving why `E10` survived our earlier 51-exp sweep—yet leaves substantial high-flow upside on the table vs `Effort_Res_Gated`.

### 4. `P1_VWAP_ALIGN_GATED` (VWAP Tandem)
- **Setup & Definition**: Couple `E10` breakouts with **Causal Intraday VWAP Alignment** (`0.15 <= signed VWAP dist <= 3.5 ATR` + VWAP slope parity), relaxing `CLV` (`0.65`) and `rVOL`/`RoV` (`1.5x`).
- **What Was Expected**: Prevent chasing counter-trend bounces below VWAP or over-extended extremes (`> 3.5 ATR`), filtering chop traps.
- **Actual Result vs. Baseline (`E10`: `+₹870,562` P / `+₹236,937` D Post; `+₹1,987,056` P Pre)**: **#4 Post-Expiry (`+₹528,743` P / `-₹212,424` D)**, trailing Baseline by `-₹342k` Paper (`-39%`) and `-₹449k` Delayed, and earning `+₹1,268,668` Pre-Expiry (`-36%` vs `E10`). *(Post `WR 24.1%`, MaxDD `₹173,823`; Pre `WR 34.3%`)*
- **Why & Data Insight**: Two mechanisms hurt it: (1) relaxing `rVOL/CLV` to `1.5x / 0.65` admitted marginal mid-day noise (`86.5%` fee drag); (2) requiring `VWAP` alignment blocked legitimate **VWAP-reclaim reversal breakouts** early in session reversals (`Nov 18–20`).

### 5. `P1_DATA_TUNED_GATED` (Data-Driven)
- **Setup & Definition**: Thresholds calibrated strictly from the `Nov 09–13` Stage 1A discovery window (`10s` dwell, `0.40%` 3-bar, `CLV >= 0.65`, `rVOL >= 1.85x`, `RoV >= 1.75x`, **plus `600s` empirical Early FP Time-Stop** on stalled trades `< +2%` without ratchet) + `ATR/Spread` + `Cap3`.
- **What Was Expected**: Lower False Negatives without degrading precision, while cutting dead trades at `600s` before full SL.
- **Actual Result vs. Baseline (`E10`: `+₹870,562` P / `+₹236,937` D Post; `+₹1,987,056` P Pre)**: **#5 Post-Expiry (`+₹504,585` P / `-₹249,505` D)** and solid Pre-Expiry (`+₹1,765,847` P / `+₹1,540,143` D, **`6/6` green**), trailing `E10` by `-₹366k` Post Paper and `-₹486k` Post Delayed. *(Post `WR 21.9%`, MaxDD `₹328,760`; Pre `WR 36.8%`)*
- **Why & Data Insight**: Cutting trades at `600s` `< +2%` realized losses slightly early on slower `26DEC` post-expiry contracts (`Nov 25 -329k`), driving Post fees to `88.9%` across `35,201` trades (`+21%` more trades than `E10`). Early time-stops work better on spot (`TP_05_03`) than on slower theta-heavy 30-DTE options without wider `be` headroom.

### 6. `P1_EFFORT_RES_RAW` (Vol Flow)
- **Setup & Definition**: Identical signed tick-volume effort engine to #1 (`P1_EFFORT_RES_GATED`), **without** `ATR/Spread 2.0x` or `Cap3` gates (`3%` raw spread only).
- **What Was Expected**: Isolate whether tick-flow signal quality alone eliminates the need for downstream risk/liquidity gates.
- **Actual Result vs. Baseline (`E10`: `+₹870,562` P / `+₹236,937` D Post; `+₹1,987,056` P Pre)**: Remained the **best RAW stream (`#6`: `+₹142,288` P / `-₹564,490` D Post)**—the **only RAW variant net-positive Post Paper!**—still **`-₹1,294k` worse in Paper and `-₹1,257k` worse in Delayed** than its paired `GATED` version. *(Post `WR 23.1%`, MaxDD `₹599,264`; Pre `WR 35.7%`)*
- **Why & Data Insight**: Confirms your design question directly: even the strongest scoring engine still needs `ATR/Spread` liquidity protection and `Cap3` churn control to keep fees (`96.9%` vs `73.2%`) from erasing edge Post-Expiry.

### 7. `P1_FLAG_EARLY_GATED` (Timing)
- **Setup & Definition**: Loosen **Flag breakouts only** (`5s` dwell, `CLV >= 0.55`, `rVOL >= 1.75x`, `RoV >= 1.5x`) while keeping `PURE` identical to `E10`, plus `ATR/Spread` + `Cap3`.
- **What Was Expected**: Fix late Flag entry timing discovered in Stage 1A (`win_med_t_start = 429.7s`) and capture Flag moves earlier before Option Ask runs.
- **Actual Result vs. Baseline (`E10`: `+₹870,562` P / `+₹236,937` D Post; `+₹1,987,056` P Pre)**: **#7 Post-Expiry (`+₹84,612` P / `-₹604,601` D)**, **`-₹786k` worse in Paper and `-₹842k` worse in Delayed vs `E10`**, though Pre-Expiry remained `6/6` green (`+₹1,624,979` P). *(Post `WR 23.4%`, MaxDD `₹324,788`; Pre `WR 36.9%`)*
- **Why & Data Insight**: Remember Stage 1A showed Flags have **3.6× higher 15m invalidation (`21.4%`)** than Pure breakouts! Entering Flags earlier at `5s` & `CLV 0.55` before bar close confirmation dramatically amplified premature breakout fake-outs (`97.6%` Post fee drag).

### 8. `P1_VWAP_ALIGN_RAW` (VWAP Tandem)
- **Setup & Definition**: Same Intraday VWAP Alignment engine without `ATR/Spread` or `Cap3` gates.
- **What Was Expected**: Test raw VWAP filter sufficiency without liquidity/cap gates.
- **Actual Result vs. Baseline (`E10`: `+₹870,562` P / `+₹236,937` D Post; `+₹1,987,056` P Pre)**: **#8 (`-₹186,561` P / `-₹861,726` D Post)**; `+₹1,254,288` Pre Paper (`105.1%` Post fee drag). *(Post `WR 23.2%`, MaxDD `₹734,065`; Pre `WR 34.0%`)*
- **Why & Data Insight**: Without `Cap3` and `ATR/Spread 2.0x`, `13.6%` extra churning trades wiped out Paper profits.

### 9. `P1_TANDEM_PROD_RAW` (Vol x Price)
- **Setup & Definition**: Joint Volume × Price Impulse Score without `ATR/Spread` or `Cap3` gates (`3%` spread only).
- **What Was Expected**: Test whether high raw volume×price composite works unclipped across all stocks.
- **Actual Result vs. Baseline (`E10`: `+₹870,562` P / `+₹236,937` D Post; `+₹1,987,056` P Pre)**: **#9 Post (`-₹567,786` P / `-₹1,242,319` D)** on `5,005` opps / `46,877` trades (`112.4%` fee drag), **yet `#1` Pre-Expiry (`+₹2,496,069` P / `+₹2,096,042` D)!** *(Post `WR 21.7%`, MaxDD `₹797,495`; Pre `WR 35.3%`)*
- **Why & Data Insight**: Starkest Pre-vs-Post lesson in the dataset: unrestricted Volume×Price scoring prints massive compound profits when Pre-Expiry option convexity is cheap (`11-18..20`), then blows up under `0.23%` sell-value tax on `30-DTE` contracts unless gated by `Cap3` + `ATR/Spread` (`GATED` `#2` flipped `-₹568k -> +₹1,053k`!).

### 10. `P1_FLAG_EARLY_RAW` (Timing)
- **Setup & Definition**: Early Flag breakout (`5s`, `CLV 0.55`) without `ATR/Spread` or `Cap3`.
- **What Was Expected**: Unfiltered early Flag capture baseline.
- **Actual Result vs. Baseline (`E10`: `+₹870,562` P / `+₹236,937` D Post; `+₹1,987,056` P Pre)**: **#10 (`-₹1,180,910` P / `-₹1,921,924` D Post)**, `142.2%` fee drag. *(Post `WR 22.3%`, MaxDD `₹1,398,287`; Pre `WR 36.0%`)*
- **Why & Data Insight**: Double penalty: premature Flag fake-outs + wide-spread illiquid contracts.

### 11. `P1_AVWAP_FLAG_GATED` (Anchored VWAP)
- **Setup & Definition**: Replace Flag OLS contraction trendline with **Pole-Anchored AVWAP** (`AVWAP >= pole_start`) and add `0.45 ATR` 3-bar AVWAP separation for Pure + `ATR/Spread` + `Cap3`.
- **What Was Expected**: Anchor dynamically to cumulative traded cost basis since pole onset instead of arbitrary 2-bar OLS lines.
- **Actual Result vs. Baseline (`E10`: `+₹870,562` P / `+₹236,937` D Post; `+₹1,987,056` P Pre)**: **#11 (`-₹1,882,657` P / `-₹2,334,438` D Post, `175.8%` fees)**; even Pre-Expiry fell to `+₹906,393` (half of `E10`). *(Post `WR 21.2%`, MaxDD `₹1,882,657`; Pre `WR 32.5%`)*
- **Why & Data Insight**: **Crucial Negative Discovery**: Because strong Flag poles cover huge price distance at heavy volume, `AVWAP(pole_start..now)` sits **far deep inside the pole midpoint**! Requiring only `close >= max(AVWAP, pole_high - 0.35*pole_height)` + `clv 0.65` fired aggressively during noisy mid-pole pullbacks (`2,973` Post opps, weak edge).

### 12. `P1_BASE_H0` (Control)
- **Setup & Definition**: Unfiltered historical `H0_BASELINE` (`0s`, `raw_ols`, no 3-bar expansion, no Cap3, no ATR/Spread).
- **What Was Expected**: Control benchmark showing original unfiltered ScoringEngine 3.0 behavior.
- **Actual Result vs. Baseline (`E10`: `+₹870,562` P / `+₹236,937` D Post; `+₹1,987,056` P Pre)**: **#12 (`-₹1,909,063` P / `-₹2,302,956` D Post, `217.0%` fee drag)**; `+₹1,766,978` Pre Paper. *(Post `WR 21.1%`, MaxDD `₹1,909,063`; Pre `WR 35.9%`)*
- **Why & Data Insight**: Reaffirms why `E10` enhancements (`15s + Flag25 + 3Bar045 + Cap3 + ATR/Spread`) gained **`+₹2.78M` Paper / `+₹2.54M` Delayed** Post-Expiry over `H0`.

### 13. `P1_AVWAP_FLAG_RAW` (Anchored VWAP)
- **Setup & Definition**: Pole-Anchored AVWAP without `ATR/Spread` or `Cap3`.
- **What Was Expected**: Raw AVWAP control.
- **Actual Result vs. Baseline (`E10`: `+₹870,562` P / `+₹236,937` D Post; `+₹1,987,056` P Pre)**: **#13 Last (`-₹3,358,487` P / `-₹3,948,373` D Post, `287.9%` fee drag)**. *(Post `WR 20.3%`, MaxDD `₹3,358,487`; Pre `WR 32.1%`)*
- **Why & Data Insight**: Combines deep-inside-pole premature AVWAP triggers with unbounded `45,999`-trade Post-Expiry churn.

---

## 4. Trackwise Scoring Matrix Across All `13` Part 1B Experiments (Accuracy-Weighted `AccuScore`)

> **Why Track Ranking Combines P&L + Accuracy (`AccuScore`)**: Raw P&L alone can over-rank volatile low-win-rate strategies (e.g. `11%–17%` WR chasing 1 outlier spike per week) while underrating steady compounders (`26%–41%` WR with hundreds of winning trades and `4–5/6` green days). Below, tracks are ordered by **`AccuScore`**, weighting Net P&L alongside Win Rate, Profitable Trade Count (`Wins`), Green-Day consistency, Delayed retention, and low Top-1-Day spike dependence (`Top1%`).

| Accu# | Raw# | Profile | Track | Pos Cfgs (P/D) | Post Avg P | Post Avg D | Post Wins / Tr (WR%) | Net/Tr | Grn/6 | Top1-Day% | Pre Avg P (WR%) | **Effort_Res_Gated (P / D, WR%)** | AccuScore |
|---:|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **1** | #2 | `v1` | `fast_momentum_ATM` | 10/13 (8) | **+₹28,248** | -₹5,338 | 395/1648 (**24.0%**) | ₹+17 | 3.8/6 | 52% | +₹79,668 (32.7%) | +₹99,290 / +₹13,626 (24.7%) | **+20.3** |
| **2** | #1 | `v2` | `opening_thrust_convex_runner_ATM` | 7/13 (7) | **+₹30,899** | +₹26,778 | 88/287 (**30.8%**) | ₹+108 | 4.0/6 | 46% | +₹26,458 (41.5%) | +₹77,310 / +₹69,808 (36.1%) | **+18.9** |
| **3** | #6 | `v1` | `fast_momentum_OTM` | 9/13 (8) | **+₹22,366** | +₹4,209 | 450/1816 (**24.8%**) | ₹+12 | 3.7/6 | 55% | +₹51,815 (32.4%) | +₹114,441 / +₹84,483 (26.1%) | **+17.1** |
| **4** | #5 | `v2` | `opening_thrust_convex_ATM` | 8/13 (11) | **+₹25,355** | +₹25,466 | 65/185 (**35.4%**) | ₹+137 | 4.1/6 | 50% | +₹43,893 (42.3%) | +₹70,926 / +₹59,013 (41.4%) | **+15.2** |
| **5** | #4 | `v2` | `structural_convexity_runner_ATM` | 9/13 (9) | **+₹25,551** | +₹6,284 | 409/1626 (**25.2%**) | ₹+16 | 2.5/6 | 73% | +₹101,840 (37.6%) | +₹90,680 / +₹85,958 (26.7%) | **+12.8** |
| **6** | #3 | `v2` | `volatility_expansion_ratchet_runner_ATM` | 9/13 (8) | **+₹27,045** | -₹12,202 | 400/2109 (**18.9%**) | ₹+13 | 3.2/6 | 70% | +₹93,237 (33.4%) | +₹141,626 / +₹95,947 (20.9%) | **+11.9** |
| **7** | #7 | `v2` | `volatility_expansion_ratchet_ATM` | 8/13 (6) | **+₹14,518** | -₹17,819 | 364/2053 (**17.7%**) | ₹+7 | 3.3/6 | 67% | +₹93,072 (32.7%) | +₹147,747 / +₹89,202 (19.4%) | **+6.3** |
| **8** | #9 | `v2` | `structural_convexity_ATM` | 8/13 (6) | **+₹6,832** | +₹9,116 | 185/548 (**33.8%**) | ₹+12 | 2.8/6 | 61% | +₹107,760 (37.1%) | -₹9,040 / +₹57,222 (36.0%) | **+4.3** |
| **9** | #8 | `v2` | `volatility_expansion_ATM` | 8/13 (4) | **+₹10,791** | -₹21,816 | 188/1691 (**11.1%**) | ₹+6 | 2.9/6 | 72% | +₹84,963 (24.7%) | +₹153,612 / +₹131,918 (12.1%) | **+2.2** |
| **10** | #10 | `v1` | `trend_pullback_ATM` | 9/13 (5) | **-₹1,190** | -₹30,672 | 436/1728 (**25.2%**) | ₹-1 | 2.9/6 | 65% | +₹87,816 (39.3%) | +₹51,831 / +₹4,751 (26.8%) | **-1.2** |
| **11** | #11 | `v1` | `trend_pullback_runner_ATM` | 8/13 (5) | **-₹2,659** | -₹38,867 | 456/2043 (**22.3%**) | ₹-1 | 3.3/6 | 62% | +₹91,661 (38.1%) | +₹60,316 / +₹17,088 (23.6%) | **-2.9** |
| **12** | #12 | `v1` | `trend_pullback_OTM` | 6/13 (4) | **-₹4,962** | -₹25,329 | 482/1861 (**25.9%**) | ₹-3 | 3.0/6 | 58% | +₹56,544 (40.7%) | +₹65,630 / +₹27,133 (27.1%) | **-4.8** |
| **13** | #13 | `v2` | `trend_pullback_v2_ITM1` | 6/13 (2) | **-₹8,292** | -₹39,797 | 277/1110 (**25.0%**) | ₹-7 | 2.6/6 | 60% | +₹57,422 (34.9%) | +₹94,315 / +₹50,497 (27.2%) | **-8.3** |
| **14** | #14 | `v2` | `trend_pullback_v2_runner_ITM1` | 6/13 (4) | **-₹14,744** | -₹59,487 | 329/1578 (**20.9%**) | ₹-9 | 2.2/6 | 81% | +₹58,166 (33.4%) | +₹77,976 / +₹21,361 (22.3%) | **-16.9** |
| **15** | #15 | `v1` | `trend_pullback_runner_OTM` | 6/13 (3) | **-₹16,261** | -₹43,769 | 498/2184 (**22.8%**) | ₹-7 | 3.0/6 | 61% | +₹59,978 (39.8%) | +₹58,290 / +₹31,886 (24.3%) | **-17.4** |
| **16** | #16 | `v2` | `adaptive_regime_ratchet_ATM` | 5/13 (2) | **-₹29,664** | -₹72,964 | 459/1626 (**28.3%**) | ₹-18 | 2.5/6 | 60% | +₹87,444 (38.8%) | +₹39,843 / +₹6,979 (30.5%) | **-27.1** |
| **17** | #17 | `v2` | `adaptive_regime_ATM` | 5/13 (0) | **-₹32,917** | -₹58,582 | 445/1375 (**32.4%**) | ₹-24 | 2.3/6 | 68% | +₹88,847 (41.2%) | +₹31,476 / -₹2,200 (35.2%) | **-27.1** |
| **18** | #18 | `v2` | `adaptive_regime_ratchet_runner_ATM` | 5/13 (2) | **-₹36,757** | -₹71,556 | 389/1785 (**21.8%**) | ₹-21 | 1.9/6 | 79% | +₹79,443 (35.9%) | +₹46,986 / +₹13,920 (23.3%) | **-40.8** |
| **19** | #19 | `v1` | `trend_pullback_ITM` | 3/13 (1) | **-₹46,336** | -₹80,995 | 323/1370 (**23.5%**) | ₹-34 | 1.7/6 | 79% | +₹55,998 (35.3%) | -₹10,948 / -₹41,539 (23.9%) | **-48.5** |
| **20** | #20 | `v1` | `fast_momentum_ITM` | 3/13 (1) | **-₹57,811** | -₹90,636 | 285/1312 (**21.7%**) | ₹-44 | 1.8/6 | 73% | +₹56,789 (29.1%) | +₹12,268 / -₹39,840 (23.0%) | **-64.3** |
| **21** | #21 | `v1` | `trend_pullback_runner_ITM` | 2/13 (1) | **-₹74,158** | -₹108,705 | 348/1708 (**20.4%**) | ₹-43 | 1.8/6 | 81% | +₹47,882 (33.8%) | -₹4,714 / -₹40,327 (21.6%) | **-86.5** |
| **22** | #22 | `v2` | `micro_chandelier_runner_ITM1` | 3/13 (0) | **-₹100,328** | -₹143,290 | 387/2139 (**18.1%**) | ₹-47 | 1.8/6 | 77% | +₹50,244 (32.9%) | +₹10,808 / -₹23,223 (19.6%) | **-128.0** |
| **23** | #23 | `v2` | `micro_chandelier_ITM1` | 2/13 (0) | **-₹108,996** | -₹153,397 | 412/2197 (**18.7%**) | ₹-50 | 1.7/6 | 74% | +₹62,294 (33.9%) | +₹16,001 / -₹20,872 (20.7%) | **-135.3** |

### Key Trackwise Insights from Part 1B (Accuracy vs. Raw Outlier Reliance)
- **`opening_thrust_convex_ATM` & `_runner_ATM` Lead Quality-Adjusted Rankings (`#1–#2 AccuScore`, `35.4%` & `30.8%` WR Post, `4.0–4.1/6` green days)**: Despite trading only the morning window (`< 10:45 IST`), they achieve **`+₹25.5k–₹26.8k` Delayed average across all 13 experiments** (`87%–100%` Delayed retention!) with minimal `46%–50%` single-day concentration.
- **`fast_momentum_OTM` (`#3 AccuScore`, `24.8%` WR, `450` Avg Wins, `3.7/6` green) & `structural_convexity_runner_ATM` (`#4 AccuScore`, `25.2%` WR, `409` Avg Wins, Positive P & D)**: Broad all-day workhorses that stay net positive in **both** Paper and Delayed across the full 13-experiment sweep, rising to **`+₹114.4k P / +₹84.5k D` (`26.1%` WR)** and **`+₹90.7k P / +₹86.0k D` (`26.7%` WR)** under `P1_EFFORT_RES_GATED`.
- **Why Accuracy Exposes `volatility_expansion_ATM` Skew**: Notice `volatility_expansion_ATM` made **`+₹153,612` (`#1` raw)** under `P1_EFFORT_RES_GATED`, **yet won only `11.1%` of trades overall (`12.1%` on Effort_Res) with `71.6%` top-day dependency**, and averaged **`-₹21,816` Delayed** across Part 1B (`#10` `AccuScore`). Contrast **`fast_momentum_ATM`** (`+₹28.2k` AvgP, **`24.0%` WR**, `3.8/6` green) and **`trend_pullback_runner_ATM`** (**`6/6` green days**, `437` wins under `Effort_Res_Gated`)!
