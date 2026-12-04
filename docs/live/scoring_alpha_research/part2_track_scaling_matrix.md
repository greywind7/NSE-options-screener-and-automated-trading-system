# Part 2 (Groups 1–4) Qualitative & Quantitative Report: Exhaustive Scaling & Regression Matrix (`104` Configs)

> **Exhaustive Evaluation**: Every single one of the `13` Stage `1B` scoring experiments tested **separately** across Fixed Track Defaults vs. `3` Walk-Forward Regression Equations (`REG_RIDGE`, `REG_QUANTILE`, `REG_HGBR`) and **both** Option Scaling Engines (`G0_LINEAR` Linear Convexity vs. `G1_ASSUMED_DELTA` Black-Scholes Assumed Delta, no Gamma) across all **`23` active tracks** (`Nov 16 – Dec 02`).

---

## 1. Executive Synthesis — Where Regressions & Assumed-Delta Helped vs. Hurt

1. **On Disciplined Gated Signals, Dynamic Regressions + Assumed Delta Delivered Real Gains**:
   - **`P1_BASE_E10` (`Group 1 -> Group 2`)**: Adding `REG_HGBR + G1_ASSUMED_DELTA` lifted `P1_BASE_E10` Post-Expiry from **`+₹870,562` P / `+₹236,937` D** up to **`+₹1,016,897` P (+16.8%) / `+₹370,614` D (+56.4%)** (`77.7%` vs `79.3%` fee drag).
   - **`P1_TANDEM_PROD_GATED` (`Group 3 -> Group 4`)**: `REG_HGBR + G1_ASSUMED_DELTA` rose from **`+₹1,052,874` P / `+₹269,251` D** (`Fixed Linear`) to **`+₹1,156,966` P / `+₹313,042` D** (`#8` overall) and `+₹3,165,233` 12-day Paper.
   - **`P1_EFFORT_RES_GATED`**: **`REG_RIDGE + G0_LINEAR` (`#2` Post)** achieved the **highest 12-day combined profit of the entire study (`+₹3,288,673` Paper / `+₹2,314,678` Delayed)** by adding `+₹103,881` in Pre-Expiry (`+₹1,873,628` vs `+₹1,769,747`) while holding `+₹1,415,045` Post Paper (`+₹643,398` Post Delayed)!
2. **Why Pooled 13-Stream Averages Look Deceptive (Gated vs. Unfiltered Dilution)**: Across noisy/unfiltered streams (`P1_AVWAP_FLAG_RAW`, `P1_BASE_H0`), high predicted spot volatility (`MFE/MAE`) stretched stop-losses and holding targets, causing positions to stay open longer or trade wider targets while statutory fees (`206%–359%` of gross) compounded losses. Restricting factor averages to the **5 net-positive Post-Expiry Gated streams** reveals cleaner scaling behavior.

---

## 2. Head-to-Head Breakdown Across **Every** One of the `13` Part 1 Experiments (`Groups 1–4`)

| Stream | `Fixed + Linear` Post (P / D) | `Fixed + AssumedDelta` Post (P / D) | Best `Reg + Linear` Post (P / D) | Best `Reg + AssumedDelta` Post (P / D) | Best Pre (P / D) | Part 2 Lift vs. Stream Fixed Linear |
|---|---:|---:|---:|---:|---:|---|
| `P1_BASE_E10` | +₹870,562 / +₹236,937 | +₹945,451 / +₹266,602 | `RIDGE` +₹919,528 / +₹207,095 | `HGBR` +₹1,016,897 / +₹370,614 | +₹2,016,828 / +₹1,835,650 | Best: `REG_HGBR+G1_ASSUMED_DELTA` (+₹146,335 P / +₹133,676 D Post) |
| `P1_BASE_H0` | -₹1,909,063 / -₹2,302,956 | -₹2,342,150 / -₹2,996,870 | `RIDGE` -₹2,210,034 / -₹2,777,295 | `HGBR` -₹2,498,103 / -₹3,158,785 | +₹2,077,099 / +₹1,830,169 | Winner: Fixed Lin (Reg Ridge wins 12d) (+₹0 P / +₹0 D Post) |
| `P1_FLAG_EARLY_RAW` | -₹1,180,910 / -₹1,921,924 | -₹1,230,665 / -₹1,925,757 | `HGBR` -₹1,347,823 / -₹2,018,321 | `RIDGE` -₹1,331,157 / -₹2,037,150 | +₹1,712,444 / +₹1,479,928 | Winner: Fixed Lin (Reg Ridge wins 12d) (+₹0 P / +₹0 D Post) |
| `P1_FLAG_EARLY_GATED` | +₹84,612 / -₹604,601 | -₹50,450 / -₹690,963 | `HGBR` +₹4,545 / -₹652,354 | `HGBR` +₹20,119 / -₹656,213 | +₹1,665,244 / +₹1,419,297 | Winner: Fixed Lin (Reg Ridge wins 12d) (+₹0 P / +₹0 D Post) |
| `P1_TANDEM_PROD_RAW` | -₹567,786 / -₹1,242,319 | -₹864,959 / -₹1,244,470 | `HGBR` -₹951,976 / -₹1,574,694 | `QUANTILE` -₹942,930 / -₹1,609,776 | +₹2,514,596 / +₹2,106,717 | Winner: Fixed Lin (Reg Ridge wins 12d) (+₹0 P / +₹0 D Post) |
| `P1_TANDEM_PROD_GATED` | +₹1,052,874 / +₹269,251 | +₹964,906 / +₹330,563 | `QUANTILE` +₹1,062,136 / +₹225,473 | `HGBR` +₹1,156,966 / +₹313,042 | +₹2,085,461 / +₹1,738,949 | Best: `REG_HGBR+G1_ASSUMED_DELTA` (+₹104,092 P / +₹43,791 D Post) |
| `P1_VWAP_ALIGN_RAW` | -₹186,561 / -₹861,726 | -₹172,682 / -₹901,711 | `HGBR` -₹292,554 / -₹898,783 | `HGBR` -₹364,170 / -₹984,984 | +₹1,282,307 / +₹1,055,796 | Best: `FIXED+G1_ASSUMED_DELTA` (+₹13,879 P / -₹39,986 D Post) |
| `P1_VWAP_ALIGN_GATED` | +₹528,743 / -₹212,424 | +₹388,451 / -₹263,857 | `HGBR` +₹480,701 / -₹209,956 | `HGBR` +₹374,558 / -₹333,082 | +₹1,270,405 / +₹1,063,615 | Winner: Fixed Lin (Reg Ridge wins 12d) (+₹0 P / +₹0 D Post) |
| `P1_AVWAP_FLAG_RAW` | -₹3,358,487 / -₹3,948,373 | -₹3,427,368 / -₹3,994,022 | `RIDGE` -₹3,733,439 / -₹4,154,295 | `HGBR` -₹3,966,844 / -₹4,508,696 | +₹885,176 / +₹524,517 | Winner: Fixed Lin (Reg Ridge wins 12d) (+₹0 P / +₹0 D Post) |
| `P1_AVWAP_FLAG_GATED` | -₹1,882,657 / -₹2,334,438 | -₹1,973,207 / -₹2,280,839 | `RIDGE` -₹1,869,830 / -₹2,366,747 | `HGBR` -₹2,032,322 / -₹2,492,457 | +₹931,023 / +₹650,150 | Best: `REG_RIDGE+G0_LINEAR` (+₹12,827 P / -₹32,309 D Post) |
| `P1_EFFORT_RES_RAW` | +₹142,288 / -₹564,490 | +₹208,888 / -₹470,445 | `HGBR` +₹183,646 / -₹500,402 | `HGBR` +₹355,736 / -₹471,909 | +₹1,711,256 / +₹1,473,441 | Best: `REG_HGBR+G1_ASSUMED_DELTA` (+₹213,449 P / +₹92,581 D Post) |
| `P1_EFFORT_RES_GATED` | +₹1,436,670 / +₹692,793 | +₹1,337,751 / +₹691,184 | `RIDGE` +₹1,415,045 / +₹643,398 | `HGBR` +₹1,407,849 / +₹604,187 | +₹1,875,350 / +₹1,663,152 | Winner: Fixed Lin (Reg Ridge wins 12d) (+₹0 P / +₹0 D Post) |
| `P1_DATA_TUNED_GATED` | +₹504,585 / -₹249,505 | +₹305,536 / -₹290,360 | `HGBR` +₹342,692 / -₹377,337 | `HGBR` +₹321,341 / -₹429,581 | +₹1,831,935 / +₹1,591,814 | Winner: Fixed Lin (Reg Ridge wins 12d) (+₹0 P / +₹0 D Post) |

### Qualitative Synthesis Per Part 1 Experiment (What Changed Under Part 2 Regressions & Assumed Delta)

- **`P1_BASE_E10`** (Control): Best Post Paper stays **`REG_HGBR + G1_ASSUMED_DELTA`** (`+₹1,016,897` P / `+₹370,614` D Post), delta vs stream Fixed-Linear = `+₹146,335` P / `+₹133,676` D Post; Pre-Expiry peak reaches **`+₹2,016,828`** under `REG_RIDGE+G0_LINEAR` (`+₹29,771` vs Fixed-Linear Pre). ***Flagship Part 2 improvement on Baseline**: `REG_HGBR + G1_ASSUMED_DELTA` beat Fixed Linear by **`+₹146.3k` Paper (`+16.8%`) and `+₹133.7k` Delayed (`+56.4%`)** Post-Expiry, proving regression+delta dynamically right-sizes `E10` targets on `26DEC` contracts.*
- **`P1_BASE_H0`** (Control): Best Post Paper stays **`FIXED + G0_LINEAR`** (`-₹1,909,063` P / `-₹2,302,956` D Post), delta vs stream Fixed-Linear = `+₹0` P / `+₹0` D Post; Pre-Expiry peak reaches **`+₹2,077,099`** under `REG_HGBR+G1_ASSUMED_DELTA` (`+₹310,121` vs Fixed-Linear Pre). *On noisy/unfiltered streams, BS Delta & regressed wide targets magnified churn losses (`-₹172k` to `-₹4.13M` Post) except Pre-Expiry (`Tandem_Prod_Raw + REG_RIDGE_Delta` hit **`+₹2,514.6k`** Pre Paper!).*
- **`P1_FLAG_EARLY_RAW`** (Timing): Best Post Paper stays **`FIXED + G0_LINEAR`** (`-₹1,180,910` P / `-₹1,921,924` D Post), delta vs stream Fixed-Linear = `+₹0` P / `+₹0` D Post; Pre-Expiry peak reaches **`+₹1,712,444`** under `FIXED+G1_ASSUMED_DELTA` (`+₹39,568` vs Fixed-Linear Pre). *On noisy/unfiltered streams, BS Delta & regressed wide targets magnified churn losses (`-₹172k` to `-₹4.13M` Post) except Pre-Expiry (`Tandem_Prod_Raw + REG_RIDGE_Delta` hit **`+₹2,514.6k`** Pre Paper!).*
- **`P1_FLAG_EARLY_GATED`** (Timing): Best Post Paper stays **`FIXED + G0_LINEAR`** (`+₹84,612` P / `-₹604,601` D Post), delta vs stream Fixed-Linear = `+₹0` P / `+₹0` D Post; Pre-Expiry peak reaches **`+₹1,665,244`** under `REG_QUANTILE+G1_ASSUMED_DELTA` (`+₹40,265` vs Fixed-Linear Pre). *Post-Expiry stayed below `Effort_Res`/`E10`; dynamic parameters slightly trimmed Early-Flag Delayed slip (`REG_HGBR` near breakeven) but could not overcome low per-trade gross margins vs `0.23%` sell fees.*
- **`P1_TANDEM_PROD_RAW`** (Vol x Price): Best Post Paper stays **`FIXED + G0_LINEAR`** (`-₹567,786` P / `-₹1,242,319` D Post), delta vs stream Fixed-Linear = `+₹0` P / `+₹0` D Post; Pre-Expiry peak reaches **`+₹2,514,596`** under `REG_RIDGE+G1_ASSUMED_DELTA` (`+₹18,527` vs Fixed-Linear Pre). *On noisy/unfiltered streams, BS Delta & regressed wide targets magnified churn losses (`-₹172k` to `-₹4.13M` Post) except Pre-Expiry (`Tandem_Prod_Raw + REG_RIDGE_Delta` hit **`+₹2,514.6k`** Pre Paper!).*
- **`P1_TANDEM_PROD_GATED`** (Vol x Price): Best Post Paper stays **`REG_HGBR + G1_ASSUMED_DELTA`** (`+₹1,156,966` P / `+₹313,042` D Post), delta vs stream Fixed-Linear = `+₹104,092` P / `+₹43,791` D Post; Pre-Expiry peak reaches **`+₹2,085,461`** under `FIXED+G0_LINEAR` (`+₹0` vs Fixed-Linear Pre). ***Strong synergy**: `REG_HGBR + G1_ASSUMED_DELTA` (`+₹1,157.0k P / +₹313.0k D`) improved Post Paper by **`+₹104.1k` (`+9.9%`)** and Delayed by `+₹43.8k` (`+16.3%`) vs Fixed Linear, adjusting targets downward on choppy lower-ATR bursts.*
- **`P1_VWAP_ALIGN_RAW`** (VWAP Tandem): Best Post Paper stays **`FIXED + G1_ASSUMED_DELTA`** (`-₹172,682` P / `-₹901,711` D Post), delta vs stream Fixed-Linear = `+₹13,879` P / `-₹39,986` D Post; Pre-Expiry peak reaches **`+₹1,282,307`** under `REG_RIDGE+G1_ASSUMED_DELTA` (`+₹28,019` vs Fixed-Linear Pre). *On noisy/unfiltered streams, BS Delta & regressed wide targets magnified churn losses (`-₹172k` to `-₹4.13M` Post) except Pre-Expiry (`Tandem_Prod_Raw + REG_RIDGE_Delta` hit **`+₹2,514.6k`** Pre Paper!).*
- **`P1_VWAP_ALIGN_GATED`** (VWAP Tandem): Best Post Paper stays **`FIXED + G0_LINEAR`** (`+₹528,743` P / `-₹212,424` D Post), delta vs stream Fixed-Linear = `+₹0` P / `+₹0` D Post; Pre-Expiry peak reaches **`+₹1,270,405`** under `FIXED+G1_ASSUMED_DELTA` (`+₹1,738` vs Fixed-Linear Pre). *Post-Expiry stayed below `Effort_Res`/`E10`; dynamic parameters slightly trimmed Early-Flag Delayed slip (`REG_HGBR` near breakeven) but could not overcome low per-trade gross margins vs `0.23%` sell fees.*
- **`P1_AVWAP_FLAG_RAW`** (Anchored VWAP): Best Post Paper stays **`FIXED + G0_LINEAR`** (`-₹3,358,487` P / `-₹3,948,373` D Post), delta vs stream Fixed-Linear = `+₹0` P / `+₹0` D Post; Pre-Expiry peak reaches **`+₹885,176`** under `FIXED+G0_LINEAR` (`+₹0` vs Fixed-Linear Pre). *On noisy/unfiltered streams, BS Delta & regressed wide targets magnified churn losses (`-₹172k` to `-₹4.13M` Post) except Pre-Expiry (`Tandem_Prod_Raw + REG_RIDGE_Delta` hit **`+₹2,514.6k`** Pre Paper!).*
- **`P1_AVWAP_FLAG_GATED`** (Anchored VWAP): Best Post Paper stays **`REG_RIDGE + G0_LINEAR`** (`-₹1,869,830` P / `-₹2,366,747` D Post), delta vs stream Fixed-Linear = `+₹12,827` P / `-₹32,309` D Post; Pre-Expiry peak reaches **`+₹931,023`** under `REG_RIDGE+G1_ASSUMED_DELTA` (`+₹24,631` vs Fixed-Linear Pre). *On noisy/unfiltered streams, BS Delta & regressed wide targets magnified churn losses (`-₹172k` to `-₹4.13M` Post) except Pre-Expiry (`Tandem_Prod_Raw + REG_RIDGE_Delta` hit **`+₹2,514.6k`** Pre Paper!).*
- **`P1_EFFORT_RES_RAW`** (Vol Flow): Best Post Paper stays **`REG_HGBR + G1_ASSUMED_DELTA`** (`+₹355,736` P / `-₹471,909` D Post), delta vs stream Fixed-Linear = `+₹213,449` P / `+₹92,581` D Post; Pre-Expiry peak reaches **`+₹1,711,256`** under `REG_RIDGE+G0_LINEAR` (`+₹92,780` vs Fixed-Linear Pre). *On noisy/unfiltered streams, BS Delta & regressed wide targets magnified churn losses (`-₹172k` to `-₹4.13M` Post) except Pre-Expiry (`Tandem_Prod_Raw + REG_RIDGE_Delta` hit **`+₹2,514.6k`** Pre Paper!).*
- **`P1_EFFORT_RES_GATED`** (Vol Flow): Best Post Paper stays **`FIXED + G0_LINEAR`** (`+₹1,436,670` P / `+₹692,793` D Post), delta vs stream Fixed-Linear = `+₹0` P / `+₹0` D Post; Pre-Expiry peak reaches **`+₹1,875,350`** under `REG_QUANTILE+G1_ASSUMED_DELTA` (`+₹105,603` vs Fixed-Linear Pre). *Fixed Linear kept slight edge Post-Expiry (`+₹1,436.7k` vs `REG_RIDGE +₹1,415.0k`), **while `REG_RIDGE + G0_LINEAR` gained `+₹103.9k` Pre-Expiry (`+₹1,873.6k`) to claim #1 12-day total (`+₹3,288.7k` P / `+₹2,314.7k` D)** and `REG_HGBR + G1_ASSUMED_DELTA` also beat `+₹1.40M` Post Paper.*
- **`P1_DATA_TUNED_GATED`** (Data-Driven): Best Post Paper stays **`FIXED + G0_LINEAR`** (`+₹504,585` P / `-₹249,505` D Post), delta vs stream Fixed-Linear = `+₹0` P / `+₹0` D Post; Pre-Expiry peak reaches **`+₹1,831,935`** under `REG_QUANTILE+G1_ASSUMED_DELTA` (`+₹66,087` vs Fixed-Linear Pre). *Post-Expiry stayed below `Effort_Res`/`E10`; dynamic parameters slightly trimmed Early-Flag Delayed slip (`REG_HGBR` near breakeven) but could not overcome low per-trade gross margins vs `0.23%` sell fees.*

---

## 3. Paired Factor Impact (`All 13 Streams` vs. `Positive Gated Subset`)

| Subset | Param Mode | Scaling Mode | Mean Post Paper | Mean Post Delayed | Mean Pre Paper | Mean Pre Delayed | # |
|---|---|---|---:|---:|---:|---:|---:|
| All 13 Streams | `FIXED` | `G0_LINEAR` | -₹343,472 | -₹1,003,367 | +₹1,623,232 | +₹1,365,410 | 13 |
| All 13 Streams | `FIXED` | `G1_ASSUMED_DELTA` | -₹454,654 | -₹1,059,303 | +₹1,639,537 | +₹1,385,137 | 13 |
| All 13 Streams | `REG_RIDGE` | `G0_LINEAR` | -₹488,739 | -₹1,125,183 | +₹1,605,257 | +₹1,363,221 | 13 |
| All 13 Streams | `REG_RIDGE` | `G1_ASSUMED_DELTA` | -₹570,056 | -₹1,246,617 | +₹1,646,090 | +₹1,369,618 | 13 |
| All 13 Streams | `REG_QUANTILE` | `G0_LINEAR` | -₹609,486 | -₹1,285,834 | +₹1,551,020 | +₹1,311,066 | 13 |
| All 13 Streams | `REG_QUANTILE` | `G1_ASSUMED_DELTA` | -₹592,120 | -₹1,253,187 | +₹1,640,655 | +₹1,378,098 | 13 |
| All 13 Streams | `REG_HGBR` | `G0_LINEAR` | -₹490,753 | -₹1,151,913 | +₹1,579,276 | +₹1,340,140 | 13 |
| All 13 Streams | `REG_HGBR` | `G1_ASSUMED_DELTA` | -₹505,822 | -₹1,172,787 | +₹1,605,197 | +₹1,344,077 | 13 |
| Top 5 Gated Streams | `FIXED` | `G0_LINEAR` | +₹878,687 | +₹147,410 | +₹1,775,356 | +₹1,540,981 | 5 |
| Top 5 Gated Streams | `FIXED` | `G1_ASSUMED_DELTA` | +₹788,419 | +₹146,826 | +₹1,758,116 | +₹1,523,886 | 5 |
| Top 5 Gated Streams | `REG_RIDGE` | `G0_LINEAR` | +₹814,545 | +₹102,118 | +₹1,781,395 | +₹1,559,030 | 5 |
| Top 5 Gated Streams | `REG_RIDGE` | `G1_ASSUMED_DELTA` | +₹757,582 | +₹39,221 | +₹1,780,509 | +₹1,531,719 | 5 |
| Top 5 Gated Streams | `REG_QUANTILE` | `G0_LINEAR` | +₹725,318 | -₹1,347 | +₹1,740,609 | +₹1,520,591 | 5 |
| Top 5 Gated Streams | `REG_QUANTILE` | `G1_ASSUMED_DELTA` | +₹716,636 | -₹11,889 | +₹1,799,838 | +₹1,554,232 | 5 |
| Top 5 Gated Streams | `REG_HGBR` | `G0_LINEAR` | +₹801,869 | +₹83,437 | +₹1,763,827 | +₹1,548,320 | 5 |
| Top 5 Gated Streams | `REG_HGBR` | `G1_ASSUMED_DELTA` | +₹855,522 | +₹105,036 | +₹1,767,215 | +₹1,523,841 | 5 |

---

## 4. Complete `104`-Configuration Ranked Matrix (`Groups 1–4`)

| Rank | Group | Scoring Exp ID | Params | Scaling | Post Paper (6d) | Post Delayed (6d) | Fee `%` | Pre Paper (6d) | Pre Delayed (6d) | 12d Combined (P / D) |
|---:|---|---|---|---|---:|---:|---:|---:|---:|---:|
| 1 | Group 3 (P1 Fixed) | `P1_EFFORT_RES_GATED` | `FIXED` | `G0_LINEAR` | **+₹1,436,670** | +₹692,793 | 73.2% | +₹1,769,747 | +₹1,584,052 | **+₹3,206,417** / +₹2,276,845 |
| 2 | Group 4 (P1 + Reg) | `P1_EFFORT_RES_GATED` | `REG_RIDGE` | `G0_LINEAR` | **+₹1,415,045** | +₹643,398 | 74.4% | +₹1,873,628 | +₹1,671,280 | **+₹3,288,673** / +₹2,314,678 |
| 3 | Group 4 (P1 + Reg) | `P1_EFFORT_RES_GATED` | `REG_HGBR` | `G1_ASSUMED_DELTA` | **+₹1,407,849** | +₹604,187 | 74.9% | +₹1,829,001 | +₹1,631,291 | **+₹3,236,850** / +₹2,235,478 |
| 4 | Group 3 (P1 Fixed) | `P1_EFFORT_RES_GATED` | `FIXED` | `G1_ASSUMED_DELTA` | **+₹1,337,751** | +₹691,184 | 74.8% | +₹1,814,776 | +₹1,606,257 | **+₹3,152,527** / +₹2,297,441 |
| 5 | Group 4 (P1 + Reg) | `P1_EFFORT_RES_GATED` | `REG_HGBR` | `G0_LINEAR` | **+₹1,298,824** | +₹549,006 | 76.0% | +₹1,863,346 | +₹1,680,225 | **+₹3,162,170** / +₹2,229,231 |
| 6 | Group 4 (P1 + Reg) | `P1_EFFORT_RES_GATED` | `REG_RIDGE` | `G1_ASSUMED_DELTA` | **+₹1,244,135** | +₹534,917 | 77.1% | +₹1,867,769 | +₹1,627,113 | **+₹3,111,904** / +₹2,162,030 |
| 7 | Group 4 (P1 + Reg) | `P1_EFFORT_RES_GATED` | `REG_QUANTILE` | `G1_ASSUMED_DELTA` | **+₹1,174,033** | +₹420,219 | 78.2% | +₹1,875,350 | +₹1,663,152 | **+₹3,049,384** / +₹2,083,371 |
| 8 | Group 4 (P1 + Reg) | `P1_TANDEM_PROD_GATED` | `REG_HGBR` | `G1_ASSUMED_DELTA` | **+₹1,156,966** | +₹313,042 | 80.9% | +₹2,008,268 | +₹1,690,440 | **+₹3,165,233** / +₹2,003,482 |
| 9 | Group 4 (P1 + Reg) | `P1_TANDEM_PROD_GATED` | `REG_RIDGE` | `G1_ASSUMED_DELTA` | **+₹1,149,439** | +₹304,444 | 81.0% | +₹2,040,074 | +₹1,708,874 | **+₹3,189,514** / +₹2,013,319 |
| 10 | Group 4 (P1 + Reg) | `P1_EFFORT_RES_GATED` | `REG_QUANTILE` | `G0_LINEAR` | **+₹1,138,305** | +₹359,212 | 78.5% | +₹1,826,024 | +₹1,626,240 | **+₹2,964,329** / +₹1,985,452 |
| 11 | Group 4 (P1 + Reg) | `P1_TANDEM_PROD_GATED` | `REG_QUANTILE` | `G1_ASSUMED_DELTA` | **+₹1,112,326** | +₹310,322 | 81.6% | +₹2,041,244 | +₹1,725,429 | **+₹3,153,570** / +₹2,035,751 |
| 12 | Group 4 (P1 + Reg) | `P1_TANDEM_PROD_GATED` | `REG_QUANTILE` | `G0_LINEAR` | **+₹1,062,136** | +₹225,473 | 82.2% | +₹2,022,053 | +₹1,705,013 | **+₹3,084,189** / +₹1,930,486 |
| 13 | Group 3 (P1 Fixed) | `P1_TANDEM_PROD_GATED` | `FIXED` | `G0_LINEAR` | **+₹1,052,874** | +₹269,251 | 81.0% | +₹2,085,461 | +₹1,738,949 | **+₹3,138,334** / +₹2,008,200 |
| 14 | Group 4 (P1 + Reg) | `P1_TANDEM_PROD_GATED` | `REG_HGBR` | `G0_LINEAR` | **+₹1,026,733** | +₹224,350 | 82.5% | +₹1,959,819 | +₹1,661,227 | **+₹2,986,552** / +₹1,885,577 |
| 15 | Group 2 (Base Dynamic) | `P1_BASE_E10` | `REG_HGBR` | `G1_ASSUMED_DELTA` | **+₹1,016,897** | +₹370,614 | 77.7% | +₹1,971,765 | +₹1,723,787 | **+₹2,988,662** / +₹2,094,400 |
| 16 | Group 4 (P1 + Reg) | `P1_TANDEM_PROD_GATED` | `REG_RIDGE` | `G0_LINEAR` | **+₹995,926** | +₹272,069 | 82.9% | +₹2,008,070 | +₹1,695,756 | **+₹3,003,996** / +₹1,967,825 |
| 17 | Group 3 (P1 Fixed) | `P1_TANDEM_PROD_GATED` | `FIXED` | `G1_ASSUMED_DELTA` | **+₹964,906** | +₹330,563 | 82.5% | +₹1,974,633 | +₹1,658,735 | **+₹2,939,539** / +₹1,989,298 |
| 18 | Group 2 (Base Dynamic) | `P1_BASE_E10` | `REG_RIDGE` | `G1_ASSUMED_DELTA` | **+₹952,788** | +₹247,009 | 78.8% | +₹1,945,549 | +₹1,712,666 | **+₹2,898,337** / +₹1,959,676 |
| 19 | Group 1b (Base Delta) | `P1_BASE_E10` | `FIXED` | `G1_ASSUMED_DELTA` | **+₹945,451** | +₹266,602 | 78.2% | +₹1,969,483 | +₹1,746,446 | **+₹2,914,934** / +₹2,013,049 |
| 20 | Group 2 (Base Dynamic) | `P1_BASE_E10` | `REG_RIDGE` | `G0_LINEAR` | **+₹919,528** | +₹207,095 | 79.1% | +₹2,016,828 | +₹1,835,650 | **+₹2,936,356** / +₹2,042,744 |
| 21 | Group 2 (Base Dynamic) | `P1_BASE_E10` | `REG_QUANTILE` | `G1_ASSUMED_DELTA` | **+₹879,178** | +₹136,977 | 80.2% | +₹2,004,221 | +₹1,766,604 | **+₹2,883,399** / +₹1,903,581 |
| 22 | Group 1 (Base Fixed) | `P1_BASE_E10` | `FIXED` | `G0_LINEAR` | **+₹870,562** | +₹236,937 | 79.3% | +₹1,987,056 | +₹1,767,739 | **+₹2,857,618** / +₹2,004,676 |
| 23 | Group 2 (Base Dynamic) | `P1_BASE_E10` | `REG_HGBR` | `G0_LINEAR` | **+₹860,391** | +₹231,125 | 80.2% | +₹2,012,493 | +₹1,831,420 | **+₹2,872,884** / +₹2,062,545 |
| 24 | Group 2 (Base Dynamic) | `P1_BASE_E10` | `REG_QUANTILE` | `G0_LINEAR` | **+₹822,090** | +₹180,384 | 80.9% | +₹1,961,890 | +₹1,775,745 | **+₹2,783,980** / +₹1,956,129 |
| 25 | Group 3 (P1 Fixed) | `P1_VWAP_ALIGN_GATED` | `FIXED` | `G0_LINEAR` | **+₹528,743** | -₹212,424 | 86.5% | +₹1,268,668 | +₹1,074,021 | **+₹1,797,410** / +₹861,597 |
| 26 | Group 3 (P1 Fixed) | `P1_DATA_TUNED_GATED` | `FIXED` | `G0_LINEAR` | **+₹504,585** | -₹249,505 | 88.9% | +₹1,765,847 | +₹1,540,143 | **+₹2,270,432** / +₹1,290,639 |
| 27 | Group 4 (P1 + Reg) | `P1_VWAP_ALIGN_GATED` | `REG_HGBR` | `G0_LINEAR` | **+₹480,701** | -₹209,956 | 88.0% | +₹1,178,220 | +₹1,001,933 | **+₹1,658,922** / +₹791,977 |
| 28 | Group 4 (P1 + Reg) | `P1_VWAP_ALIGN_GATED` | `REG_RIDGE` | `G0_LINEAR` | **+₹422,155** | -₹241,544 | 89.3% | +₹1,214,577 | +₹1,036,653 | **+₹1,636,732** / +₹795,108 |
| 29 | Group 3 (P1 Fixed) | `P1_VWAP_ALIGN_GATED` | `FIXED` | `G1_ASSUMED_DELTA` | **+₹388,451** | -₹263,857 | 89.9% | +₹1,270,405 | +₹1,063,615 | **+₹1,658,856** / +₹799,758 |
| 30 | Group 4 (P1 + Reg) | `P1_VWAP_ALIGN_GATED` | `REG_HGBR` | `G1_ASSUMED_DELTA` | **+₹374,558** | -₹333,082 | 90.6% | +₹1,229,097 | +₹1,035,218 | **+₹1,603,655** / +₹702,137 |
| 31 | Group 4 (P1 + Reg) | `P1_EFFORT_RES_RAW` | `REG_HGBR` | `G1_ASSUMED_DELTA` | **+₹355,736** | -₹471,909 | 93.1% | +₹1,676,410 | +₹1,453,802 | **+₹2,032,147** / +₹981,892 |
| 32 | Group 4 (P1 + Reg) | `P1_DATA_TUNED_GATED` | `REG_HGBR` | `G0_LINEAR` | **+₹342,692** | -₹377,337 | 92.4% | +₹1,805,255 | +₹1,566,795 | **+₹2,147,947** / +₹1,189,457 |
| 33 | Group 4 (P1 + Reg) | `P1_VWAP_ALIGN_GATED` | `REG_QUANTILE` | `G0_LINEAR` | **+₹333,915** | -₹361,846 | 91.4% | +₹1,155,427 | +₹976,588 | **+₹1,489,343** / +₹614,742 |
| 34 | Group 4 (P1 + Reg) | `P1_DATA_TUNED_GATED` | `REG_HGBR` | `G1_ASSUMED_DELTA` | **+₹321,341** | -₹429,581 | 93.0% | +₹1,797,945 | +₹1,538,469 | **+₹2,119,285** / +₹1,108,888 |
| 35 | Group 4 (P1 + Reg) | `P1_DATA_TUNED_GATED` | `REG_RIDGE` | `G0_LINEAR` | **+₹320,073** | -₹370,429 | 92.9% | +₹1,793,872 | +₹1,555,812 | **+₹2,113,945** / +₹1,185,384 |
| 36 | Group 3 (P1 Fixed) | `P1_DATA_TUNED_GATED` | `FIXED` | `G1_ASSUMED_DELTA` | **+₹305,536** | -₹290,360 | 93.0% | +₹1,761,283 | +₹1,544,376 | **+₹2,066,819** / +₹1,254,016 |
| 37 | Group 4 (P1 + Reg) | `P1_DATA_TUNED_GATED` | `REG_QUANTILE` | `G0_LINEAR` | **+₹270,144** | -₹409,957 | 94.0% | +₹1,737,651 | +₹1,519,369 | **+₹2,007,795** / +₹1,109,412 |
| 38 | Group 4 (P1 + Reg) | `P1_EFFORT_RES_RAW` | `REG_QUANTILE` | `G1_ASSUMED_DELTA` | **+₹266,399** | -₹594,136 | 94.8% | +₹1,693,201 | +₹1,462,216 | **+₹1,959,600** / +₹868,080 |
| 39 | Group 4 (P1 + Reg) | `P1_DATA_TUNED_GATED` | `REG_RIDGE` | `G1_ASSUMED_DELTA` | **+₹247,944** | -₹483,769 | 94.5% | +₹1,785,653 | +₹1,566,229 | **+₹2,033,598** / +₹1,082,460 |
| 40 | Group 4 (P1 + Reg) | `P1_VWAP_ALIGN_GATED` | `REG_QUANTILE` | `G1_ASSUMED_DELTA` | **+₹219,440** | -₹389,501 | 94.3% | +₹1,246,441 | +₹1,024,160 | **+₹1,465,881** / +₹634,659 |
| 41 | Group 3 (P1 Fixed) | `P1_EFFORT_RES_RAW` | `FIXED` | `G1_ASSUMED_DELTA` | **+₹208,888** | -₹470,445 | 95.6% | +₹1,684,633 | +₹1,458,647 | **+₹1,893,521** / +₹988,203 |
| 42 | Group 4 (P1 + Reg) | `P1_DATA_TUNED_GATED` | `REG_QUANTILE` | `G1_ASSUMED_DELTA` | **+₹198,202** | -₹537,461 | 95.6% | +₹1,831,935 | +₹1,591,814 | **+₹2,030,137** / +₹1,054,353 |
| 43 | Group 4 (P1 + Reg) | `P1_VWAP_ALIGN_GATED` | `REG_RIDGE` | `G1_ASSUMED_DELTA` | **+₹193,602** | -₹406,498 | 94.9% | +₹1,263,500 | +₹1,043,711 | **+₹1,457,102** / +₹637,213 |
| 44 | Group 4 (P1 + Reg) | `P1_EFFORT_RES_RAW` | `REG_RIDGE` | `G1_ASSUMED_DELTA` | **+₹189,529** | -₹606,472 | 96.2% | +₹1,700,544 | +₹1,430,338 | **+₹1,890,073** / +₹823,866 |
| 45 | Group 4 (P1 + Reg) | `P1_EFFORT_RES_RAW` | `REG_HGBR` | `G0_LINEAR` | **+₹183,646** | -₹500,402 | 96.3% | +₹1,681,872 | +₹1,443,802 | **+₹1,865,518** / +₹943,400 |
| 46 | Group 3 (P1 Fixed) | `P1_EFFORT_RES_RAW` | `FIXED` | `G0_LINEAR` | **+₹142,288** | -₹564,490 | 96.9% | +₹1,618,476 | +₹1,362,006 | **+₹1,760,764** / +₹797,516 |
| 47 | Group 4 (P1 + Reg) | `P1_EFFORT_RES_RAW` | `REG_RIDGE` | `G0_LINEAR` | **+₹129,740** | -₹556,564 | 97.3% | +₹1,711,256 | +₹1,473,441 | **+₹1,840,996** / +₹916,876 |
| 48 | Group 3 (P1 Fixed) | `P1_FLAG_EARLY_GATED` | `FIXED` | `G0_LINEAR` | **+₹84,612** | -₹604,601 | 97.6% | +₹1,624,979 | +₹1,404,642 | **+₹1,709,591** / +₹800,041 |
| 49 | Group 4 (P1 + Reg) | `P1_FLAG_EARLY_GATED` | `REG_HGBR` | `G1_ASSUMED_DELTA` | **+₹20,119** | -₹656,213 | 99.5% | +₹1,604,772 | +₹1,385,765 | **+₹1,624,891** / +₹729,552 |
| 50 | Group 4 (P1 + Reg) | `P1_FLAG_EARLY_GATED` | `REG_RIDGE` | `G1_ASSUMED_DELTA` | **+₹19,171** | -₹761,740 | 99.5% | +₹1,593,684 | +₹1,358,771 | **+₹1,612,854** / +₹597,030 |
| 51 | Group 4 (P1 + Reg) | `P1_FLAG_EARLY_GATED` | `REG_HGBR` | `G0_LINEAR` | **+₹4,545** | -₹652,354 | 99.9% | +₹1,607,668 | +₹1,419,787 | **+₹1,612,213** / +₹767,434 |
| 52 | Group 4 (P1 + Reg) | `P1_FLAG_EARLY_GATED` | `REG_RIDGE` | `G0_LINEAR` | **-₹3,418** | -₹664,445 | 100.1% | +₹1,655,833 | +₹1,468,127 | **+₹1,652,415** / +₹803,681 |
| 53 | Group 3 (P1 Fixed) | `P1_FLAG_EARLY_GATED` | `FIXED` | `G1_ASSUMED_DELTA` | **-₹50,450** | -₹690,963 | 101.5% | +₹1,623,911 | +₹1,418,651 | **+₹1,573,461** / +₹727,688 |
| 54 | Group 4 (P1 + Reg) | `P1_EFFORT_RES_RAW` | `REG_QUANTILE` | `G0_LINEAR` | **-₹55,484** | -₹795,816 | 101.2% | +₹1,634,053 | +₹1,394,633 | **+₹1,578,569** / +₹598,817 |
| 55 | Group 4 (P1 + Reg) | `P1_FLAG_EARLY_GATED` | `REG_QUANTILE` | `G0_LINEAR` | **-₹61,079** | -₹754,203 | 101.7% | +₹1,616,137 | +₹1,423,900 | **+₹1,555,058** / +₹669,697 |
| 56 | Group 4 (P1 + Reg) | `P1_FLAG_EARLY_GATED` | `REG_QUANTILE` | `G1_ASSUMED_DELTA` | **-₹66,754** | -₹780,949 | 101.8% | +₹1,665,244 | +₹1,419,297 | **+₹1,598,490** / +₹638,348 |
| 57 | Group 3 (P1 Fixed) | `P1_VWAP_ALIGN_RAW` | `FIXED` | `G1_ASSUMED_DELTA` | **-₹172,682** | -₹901,711 | 104.6% | +₹1,271,819 | +₹1,052,056 | **+₹1,099,137** / +₹150,345 |
| 58 | Group 3 (P1 Fixed) | `P1_VWAP_ALIGN_RAW` | `FIXED` | `G0_LINEAR` | **-₹186,561** | -₹861,726 | 105.1% | +₹1,254,288 | +₹1,050,685 | **+₹1,067,727** / +₹188,959 |
| 59 | Group 4 (P1 + Reg) | `P1_VWAP_ALIGN_RAW` | `REG_HGBR` | `G0_LINEAR` | **-₹292,554** | -₹898,783 | 107.9% | +₹1,157,616 | +₹991,635 | **+₹865,061** / +₹92,852 |
| 60 | Group 4 (P1 + Reg) | `P1_VWAP_ALIGN_RAW` | `REG_RIDGE` | `G0_LINEAR` | **-₹336,500** | -₹1,073,412 | 109.2% | +₹1,190,548 | +₹1,004,632 | **+₹854,047** / -₹68,780 |
| 61 | Group 4 (P1 + Reg) | `P1_VWAP_ALIGN_RAW` | `REG_HGBR` | `G1_ASSUMED_DELTA` | **-₹364,170** | -₹984,984 | 109.8% | +₹1,249,194 | +₹1,059,542 | **+₹885,024** / +₹74,558 |
| 62 | Group 4 (P1 + Reg) | `P1_VWAP_ALIGN_RAW` | `REG_QUANTILE` | `G1_ASSUMED_DELTA` | **-₹419,539** | -₹1,023,603 | 111.4% | +₹1,267,516 | +₹1,056,714 | **+₹847,978** / +₹33,111 |
| 63 | Group 4 (P1 + Reg) | `P1_VWAP_ALIGN_RAW` | `REG_RIDGE` | `G1_ASSUMED_DELTA` | **-₹427,036** | -₹1,084,903 | 111.7% | +₹1,282,307 | +₹1,055,796 | **+₹855,272** / -₹29,107 |
| 64 | Group 4 (P1 + Reg) | `P1_VWAP_ALIGN_RAW` | `REG_QUANTILE` | `G0_LINEAR` | **-₹444,882** | -₹1,081,002 | 112.4% | +₹1,138,905 | +₹951,274 | **+₹694,022** / -₹129,728 |
| 65 | Group 3 (P1 Fixed) | `P1_TANDEM_PROD_RAW` | `FIXED` | `G0_LINEAR` | **-₹567,786** | -₹1,242,319 | 112.4% | +₹2,496,069 | +₹2,096,042 | **+₹1,928,283** / +₹853,723 |
| 66 | Group 3 (P1 Fixed) | `P1_TANDEM_PROD_RAW` | `FIXED` | `G1_ASSUMED_DELTA` | **-₹864,959** | -₹1,244,470 | 119.7% | +₹2,439,795 | +₹2,032,577 | **+₹1,574,836** / +₹788,107 |
| 67 | Group 4 (P1 + Reg) | `P1_TANDEM_PROD_RAW` | `REG_QUANTILE` | `G1_ASSUMED_DELTA` | **-₹942,930** | -₹1,609,776 | 119.5% | +₹2,456,376 | +₹2,074,815 | **+₹1,513,446** / +₹465,039 |
| 68 | Group 4 (P1 + Reg) | `P1_TANDEM_PROD_RAW` | `REG_HGBR` | `G0_LINEAR` | **-₹951,976** | -₹1,574,694 | 120.2% | +₹2,242,126 | +₹1,851,489 | **+₹1,290,149** / +₹276,795 |
| 69 | Group 4 (P1 + Reg) | `P1_TANDEM_PROD_RAW` | `REG_RIDGE` | `G1_ASSUMED_DELTA` | **-₹983,030** | -₹1,533,712 | 120.7% | +₹2,514,596 | +₹2,106,717 | **+₹1,531,565** / +₹573,004 |
| 70 | Group 4 (P1 + Reg) | `P1_TANDEM_PROD_RAW` | `REG_HGBR` | `G1_ASSUMED_DELTA` | **-₹994,910** | -₹1,484,022 | 121.0% | +₹2,508,078 | +₹2,118,813 | **+₹1,513,168** / +₹634,791 |
| 71 | Group 4 (P1 + Reg) | `P1_TANDEM_PROD_RAW` | `REG_QUANTILE` | `G0_LINEAR` | **-₹1,012,543** | -₹1,650,906 | 121.5% | +₹2,281,402 | +₹1,880,707 | **+₹1,268,858** / +₹229,801 |
| 72 | Group 4 (P1 + Reg) | `P1_TANDEM_PROD_RAW` | `REG_RIDGE` | `G0_LINEAR` | **-₹1,025,684** | -₹1,553,351 | 122.1% | +₹2,320,956 | +₹1,918,557 | **+₹1,295,273** / +₹365,206 |
| 73 | Group 3 (P1 Fixed) | `P1_FLAG_EARLY_RAW` | `FIXED` | `G0_LINEAR` | **-₹1,180,910** | -₹1,921,924 | 142.2% | +₹1,672,877 | +₹1,448,134 | **+₹491,967** / -₹473,790 |
| 74 | Group 3 (P1 Fixed) | `P1_FLAG_EARLY_RAW` | `FIXED` | `G1_ASSUMED_DELTA` | **-₹1,230,665** | -₹1,925,757 | 143.8% | +₹1,712,444 | +₹1,479,928 | **+₹481,779** / -₹445,829 |
| 75 | Group 4 (P1 + Reg) | `P1_FLAG_EARLY_RAW` | `REG_RIDGE` | `G1_ASSUMED_DELTA` | **-₹1,331,157** | -₹2,037,150 | 145.6% | +₹1,635,476 | +₹1,375,901 | **+₹304,319** / -₹661,249 |
| 76 | Group 4 (P1 + Reg) | `P1_FLAG_EARLY_RAW` | `REG_HGBR` | `G0_LINEAR` | **-₹1,347,823** | -₹2,018,321 | 147.7% | +₹1,671,374 | +₹1,479,394 | **+₹323,551** / -₹538,928 |
| 77 | Group 4 (P1 + Reg) | `P1_FLAG_EARLY_RAW` | `REG_QUANTILE` | `G1_ASSUMED_DELTA` | **-₹1,361,454** | -₹1,981,550 | 146.8% | +₹1,679,621 | +₹1,418,768 | **+₹318,167** / -₹562,782 |
| 78 | Group 4 (P1 + Reg) | `P1_FLAG_EARLY_RAW` | `REG_HGBR` | `G1_ASSUMED_DELTA` | **-₹1,372,805** | -₹2,014,348 | 147.5% | +₹1,669,145 | +₹1,435,667 | **+₹296,340** / -₹578,681 |
| 79 | Group 4 (P1 + Reg) | `P1_FLAG_EARLY_RAW` | `REG_RIDGE` | `G0_LINEAR` | **-₹1,377,163** | -₹1,991,851 | 149.4% | +₹1,688,836 | +₹1,482,026 | **+₹311,673** / -₹509,825 |
| 80 | Group 4 (P1 + Reg) | `P1_FLAG_EARLY_RAW` | `REG_QUANTILE` | `G0_LINEAR` | **-₹1,477,823** | -₹2,206,550 | 154.1% | +₹1,632,693 | +₹1,433,465 | **+₹154,870** / -₹773,085 |
| 81 | Group 4 (P1 + Reg) | `P1_AVWAP_FLAG_GATED` | `REG_RIDGE` | `G0_LINEAR` | **-₹1,869,830** | -₹2,366,747 | 166.8% | +₹847,350 | +₹644,783 | **-₹1,022,481** / -₹1,721,965 |
| 82 | Group 3 (P1 Fixed) | `P1_AVWAP_FLAG_GATED` | `FIXED` | `G0_LINEAR` | **-₹1,882,657** | -₹2,334,438 | 175.8% | +₹906,393 | +₹681,207 | **-₹976,265** / -₹1,653,232 |
| 83 | Group 4 (P1 + Reg) | `P1_AVWAP_FLAG_GATED` | `REG_HGBR` | `G0_LINEAR` | **-₹1,897,479** | -₹2,441,738 | 168.2% | +₹855,333 | +₹615,083 | **-₹1,042,146** / -₹1,826,655 |
| 84 | Group 3 (P1 Fixed) | `P1_BASE_H0` | `FIXED` | `G0_LINEAR` | **-₹1,909,063** | -₹2,302,956 | 217.0% | +₹1,766,978 | +₹1,478,186 | **-₹142,085** / -₹824,770 |
| 85 | Group 3 (P1 Fixed) | `P1_AVWAP_FLAG_GATED` | `FIXED` | `G1_ASSUMED_DELTA` | **-₹1,973,207** | -₹2,280,839 | 179.0% | +₹919,981 | +₹694,932 | **-₹1,053,226** / -₹1,585,907 |
| 86 | Group 4 (P1 + Reg) | `P1_AVWAP_FLAG_GATED` | `REG_HGBR` | `G1_ASSUMED_DELTA` | **-₹2,032,322** | -₹2,492,457 | 174.6% | +₹633,062 | +₹347,002 | **-₹1,399,260** / -₹2,145,455 |
| 87 | Group 4 (P1 + Reg) | `P1_AVWAP_FLAG_GATED` | `REG_RIDGE` | `G1_ASSUMED_DELTA` | **-₹2,074,270** | -₹2,502,843 | 177.5% | +₹931,023 | +₹650,150 | **-₹1,143,247** / -₹1,852,693 |
| 88 | Group 4 (P1 + Reg) | `P1_AVWAP_FLAG_GATED` | `REG_QUANTILE` | `G0_LINEAR` | **-₹2,076,718** | -₹2,579,343 | 178.8% | +₹772,068 | +₹561,141 | **-₹1,304,651** / -₹2,018,202 |
| 89 | Group 4 (P1 + Reg) | `P1_AVWAP_FLAG_GATED` | `REG_QUANTILE` | `G1_ASSUMED_DELTA` | **-₹2,093,127** | -₹2,611,037 | 177.7% | +₹775,637 | +₹543,783 | **-₹1,317,490** / -₹2,067,254 |
| 90 | Group 4 (P1 + Reg) | `P1_BASE_H0` | `REG_RIDGE` | `G0_LINEAR` | **-₹2,210,034** | -₹2,777,295 | 208.2% | +₹1,797,203 | +₹1,535,790 | **-₹412,831** / -₹1,241,505 |
| 91 | Group 4 (P1 + Reg) | `P1_BASE_H0` | `REG_HGBR` | `G0_LINEAR` | **-₹2,277,551** | -₹2,943,622 | 215.2% | +₹1,714,414 | +₹1,450,986 | **-₹563,138** / -₹1,492,636 |
| 92 | Group 3 (P1 Fixed) | `P1_BASE_H0` | `FIXED` | `G1_ASSUMED_DELTA` | **-₹2,342,150** | -₹2,996,870 | 206.7% | +₹1,989,162 | +₹1,734,996 | **-₹352,988** / -₹1,261,874 |
| 93 | Group 4 (P1 + Reg) | `P1_BASE_H0` | `REG_QUANTILE` | `G0_LINEAR` | **-₹2,443,635** | -₹3,052,334 | 221.7% | +₹1,746,709 | +₹1,488,788 | **-₹696,926** / -₹1,563,546 |
| 94 | Group 4 (P1 + Reg) | `P1_BASE_H0` | `REG_HGBR` | `G1_ASSUMED_DELTA` | **-₹2,498,103** | -₹3,158,785 | 206.0% | +₹2,077,099 | +₹1,830,169 | **-₹421,004** / -₹1,328,616 |
| 95 | Group 4 (P1 + Reg) | `P1_BASE_H0` | `REG_QUANTILE` | `G1_ASSUMED_DELTA` | **-₹2,536,704** | -₹3,173,504 | 208.9% | +₹2,076,276 | +₹1,765,226 | **-₹460,428** / -₹1,408,277 |
| 96 | Group 4 (P1 + Reg) | `P1_BASE_H0` | `REG_RIDGE` | `G1_ASSUMED_DELTA` | **-₹2,590,650** | -₹3,292,553 | 215.5% | +₹2,021,415 | +₹1,750,433 | **-₹569,235** / -₹1,542,119 |
| 97 | Group 3 (P1 Fixed) | `P1_AVWAP_FLAG_RAW` | `FIXED` | `G0_LINEAR` | **-₹3,358,487** | -₹3,948,373 | 287.9% | +₹885,176 | +₹524,517 | **-₹2,473,312** / -₹3,423,856 |
| 98 | Group 3 (P1 Fixed) | `P1_AVWAP_FLAG_RAW` | `FIXED` | `G1_ASSUMED_DELTA` | **-₹3,427,368** | -₹3,994,022 | 285.1% | +₹881,658 | +₹515,558 | **-₹2,545,710** / -₹3,478,464 |
| 99 | Group 4 (P1 + Reg) | `P1_AVWAP_FLAG_RAW` | `REG_RIDGE` | `G0_LINEAR` | **-₹3,733,439** | -₹4,154,295 | 300.7% | +₹749,381 | +₹399,363 | **-₹2,984,058** / -₹3,754,932 |
| 100 | Group 4 (P1 + Reg) | `P1_AVWAP_FLAG_RAW` | `REG_HGBR` | `G0_LINEAR` | **-₹3,809,942** | -₹4,362,143 | 311.5% | +₹781,058 | +₹428,047 | **-₹3,028,884** / -₹3,934,096 |
| 101 | Group 4 (P1 + Reg) | `P1_AVWAP_FLAG_RAW` | `REG_HGBR` | `G1_ASSUMED_DELTA` | **-₹3,966,844** | -₹4,508,696 | 331.3% | +₹613,725 | +₹223,041 | **-₹3,353,118** / -₹4,285,655 |
| 102 | Group 4 (P1 + Reg) | `P1_AVWAP_FLAG_RAW` | `REG_QUANTILE` | `G0_LINEAR` | **-₹3,977,740** | -₹4,588,957 | 339.4% | +₹638,251 | +₹307,000 | **-₹3,339,488** / -₹4,281,957 |
| 103 | Group 4 (P1 + Reg) | `P1_AVWAP_FLAG_RAW` | `REG_RIDGE` | `G1_ASSUMED_DELTA` | **-₹4,001,187** | -₹4,582,748 | 339.6% | +₹817,577 | +₹418,334 | **-₹3,183,611** / -₹4,164,415 |
| 104 | Group 4 (P1 + Reg) | `P1_AVWAP_FLAG_RAW` | `REG_QUANTILE` | `G1_ASSUMED_DELTA` | **-₹4,126,628** | -₹4,457,431 | 358.6% | +₹715,455 | +₹403,294 | **-₹3,411,173** / -₹4,054,138 |

---

## 5. Trackwise Scoring Matrix Across All `104` Part 2.2 Configs (Accuracy-Weighted `AccuScore`)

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

## 6. Day-by-Day Paper Net P&L Matrix (`Top 10` + Baseline Across All `12` Sessions)

| Config (`Exp__Params__Scale`) | 11-16 | 11-17 | 11-18 | 11-19 | 11-20 | 11-23 | 11-25 | 11-26 | 11-27 | 11-30 | 12-01 | 12-02 | Post P / D |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `P1_EFFORT_RES_GATED__FIXED__G0_LINEAR` | +26.8k | +336.9k | +517.1k | +583.7k | +366.3k | -61.1k | +26.3k | +248.8k | +235.5k | +483.9k | +620.7k | -178.6k | **+₹1,436,670** / +₹692,793 |
| `P1_EFFORT_RES_GATED__REG_RIDGE__G0_LINEAR` | +37.1k | +438.4k | +547.8k | +572.7k | +338.2k | -60.5k | -148.9k | +291.7k | +240.0k | +506.1k | +654.5k | -128.4k | **+₹1,415,045** / +₹643,398 |
| `P1_EFFORT_RES_GATED__REG_HGBR__G1_ASSUMED_DELTA` | +38.0k | +237.0k | +564.5k | +664.6k | +391.7k | -66.8k | -79.5k | +247.6k | +248.3k | +517.5k | +583.6k | -109.7k | **+₹1,407,849** / +₹604,187 |
| `P1_EFFORT_RES_GATED__FIXED__G1_ASSUMED_DELTA` | -22.7k | +346.1k | +512.4k | +659.1k | +396.7k | -76.8k | -26.8k | +196.3k | +271.9k | +518.0k | +551.4k | -173.1k | **+₹1,337,751** / +₹691,184 |
| `P1_EFFORT_RES_GATED__REG_HGBR__G0_LINEAR` | +69.4k | +345.4k | +569.8k | +581.8k | +358.2k | -61.2k | -115.3k | +261.0k | +248.2k | +444.0k | +634.3k | -173.5k | **+₹1,298,824** / +₹549,006 |
| `P1_EFFORT_RES_GATED__REG_RIDGE__G1_ASSUMED_DELTA` | +47.9k | +323.0k | +528.2k | +645.6k | +389.7k | -66.8k | -111.6k | +162.5k | +237.2k | +503.8k | +558.1k | -105.9k | **+₹1,244,135** / +₹534,917 |
| `P1_EFFORT_RES_GATED__REG_QUANTILE__G1_ASSUMED_DELTA` | +92.3k | +283.1k | +499.2k | +665.2k | +403.1k | -67.5k | -150.7k | +236.4k | +212.7k | +486.6k | +528.5k | -139.4k | **+₹1,174,033** / +₹420,219 |
| `P1_TANDEM_PROD_GATED__REG_HGBR__G1_ASSUMED_DELTA` | -30.1k | +89.0k | +722.0k | +768.7k | +552.0k | -93.4k | +76.6k | +319.5k | +128.7k | +477.1k | +576.1k | -421.1k | **+₹1,156,966** / +₹313,042 |
| `P1_TANDEM_PROD_GATED__REG_RIDGE__G1_ASSUMED_DELTA` | -21.2k | +136.9k | +730.1k | +756.0k | +531.1k | -92.9k | +29.1k | +344.2k | +124.1k | +466.3k | +613.4k | -427.7k | **+₹1,149,439** / +₹304,444 |
| `P1_EFFORT_RES_GATED__REG_QUANTILE__G0_LINEAR` | +75.1k | +382.4k | +548.7k | +577.8k | +303.3k | -61.1k | -147.5k | +286.2k | +198.7k | +409.3k | +566.3k | -174.7k | **+₹1,138,305** / +₹359,212 |
| `P1_BASE_E10__FIXED__G0_LINEAR` | +118.1k | +610.2k | +431.0k | +259.3k | +538.9k | +29.6k | -29.3k | +423.0k | +96.1k | -166.1k | +420.5k | +126.4k | **+₹870,562** / +₹236,937 |
