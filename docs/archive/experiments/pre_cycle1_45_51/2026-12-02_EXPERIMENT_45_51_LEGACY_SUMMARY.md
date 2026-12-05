# Legacy Empirical Synthesis: The `45 / 51` Experiment Track (`Nov 16 – Dec 01, 2026`)

> **Status**: **RETIRED EXPERIMENT SERIES** (`2026-12-02`)  
> **Purpose**: Preserve every durable quantitative lesson, surviving production parameter, refuted hypothesis, and track-selection benchmark from the `45 / 51`-hypothesis optimization series before pivoting to a fundamentally different strategy architecture.  
> **Companion Reports & Artifacts**:  
> - Active Scoring Spec: [`SCORING_ENGINE_3_1.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/sys/SCORING_ENGINE_3_1.md)  
> - Final 11-Day Statutory-Charge Report: [`SIMULATION_HYPOTHESIS_REPORT.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/SIMULATION_HYPOTHESIS_REPORT.md)  
> - Archived 9-Day Tick-Parity Pre-Charge Report: [`2026-11-28_SIMULATION_HYPOTHESIS_REPORT.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/pre_cycle1_45_51/2026-11-28_SIMULATION_HYPOTHESIS_REPORT.md)  
> - Superseded OOS Runbook (Retired): [`EXPERIMENT_E10_W3_CAP3_OOS.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/EXPERIMENT_E10_W3_CAP3_OOS.md)  
> - Saved JSON Datasets: [`nov16_26_45exp/`](file:///Users/yorha/Documents/Trading%20Stuff/data/experiments/nov16_26_45exp) | [`nov16_27_51exp_tick/`](file:///Users/yorha/Documents/Trading%20Stuff/data/experiments/nov16_27_51exp_tick) | [`nov16_dec01_51exp_charges_runners/`](file:///Users/yorha/Documents/Trading%20Stuff/data/experiments/nov16_dec01_51exp_charges_runners)

---

## 1. Three Experimental Epochs & Methodological Evolution

The `45 / 51` suite stress-tested **51 structured hypotheses** (`H0_BASELINE`, single-variable `H1–H6b`, Midday mixed `M1–M9`, non-Midday winners `W1–W6`, targeted extensions `E1–E15`, and narrow Midday `12:00–13:00` comparisons `E16–E21`) using recorded equity ticks and 5-level option depth across **`Nov 16 – Dec 01, 2026`** in both **`paper`** (instant fill at ask) and **`paper_delayed`** (`200ms–500ms` unseeded `SystemRandom` latency fill).

| Epoch | Dates | Exps | Tracks | Scoring & Execution Model | Key Purpose & Benchmark (`E10_W3_CAP3`) |
|---|---|---:|---:|---|---|
| **1. Pre-Parity Sweep** | `Nov 16–26` (`8`d) | `45` | `20` | `1.0s` Phase-1 scan, flat `₹30`/order | Promoted `E10_W3_CAP3` over `H0_BASELINE`: `+₹1,874,596` P (`₹0` DD, `8/8` green) / `+₹1,705,447` D (`91.0%` ret); `19` active tracks: `+₹1,948,082` P / `+₹1,778,671` D |
| **2. Tick-Level Parity** | `Nov 16–27` (`9`d) | `51` | `19` | `0ms` per-tick + `250ms` sweeps, manifest strikes, flat `₹30`/order | Eliminating `1.0s` lag improved *every* config (`Nov 16–26` `E10` `+₹340,152` P). Full `9`d `E10`: `+₹2,564,818` P (`₹0` DD, `9/9` green) / `+₹2,187,811` D (`85.3%` ret) vs `H0` `+₹1,053,315` P / `+₹627,657` D |
| **3. Statutory Charges & Runners** | `Nov 16–Dec 01` (`11`d: `6`d Pre + `5`d Post) | `51` | `23` | Canonical `((₹20+₹20) + 0.23% sell) × 118% GST`, `9` uncapped `*_runner` tracks (`600s` stale ratchet) | Exposed post-expiry cost blowout (`Nov 25–Dec 01`): only **`E15`** (`+₹918,174` P / `+₹305,740` D) and **`E10`** (`+₹765,482` P / `+₹213,429` D) stayed net-positive in both modes Post-Expiry |

> [!IMPORTANT]
> **Critical Cost-Model Lesson:** Flat `₹30`/order (`₹60` round-trip) masked the true `0.23% × sell_value + ₹40` (+`18% GST`) statutory burden on high-turnover and ITM option tracks. Always benchmark new strategy families under [`core/common/charges.py`](file:///Users/yorha/Documents/Trading%20Stuff/core/common/charges.py) from day one, and split **Near-Expiry** from **Post-Expiry** sessions.

---

## 2. Structural Drivers Preserved in Scoring Engine 3.1

Every piece of **Scoring Engine 3.1 (`E10_W3_CAP3`)** proved its value cleanly across all three epochs and stays permanently in [`SCORING_ENGINE_3_1.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/sys/SCORING_ENGINE_3_1.md):

1. **`15s` Candle Dwell (`min_candle_elapsed_sec = 15.0`)**: Filters opening-second tick spikes inside a freshly opened 5m candle without suffering the late-fill degradation seen at `30s`.
2. **Flag Top-25% Pole Zone Buffer (`flag_pole_buffer_pct = 0.25`)**: Prevents downward-sloping OLS trendlines from firing prematurely inside the middle of a bull flag (`max(proj_trigger, pole_high - 0.25 * pole_height)` and mirrored for bears).
3. **Pure 3-Bar Expansion (`pure_3bar_expansion_pct = 0.0045`)**: Cuts low-range churn breakouts (`W2` Post Paper `-₹199,632` → `W3` `+₹386,333` just by adding `3Bar >= 0.45%`).
4. **Daily Per-Symbol Cap (`max_alerts_per_symbol_per_day = 3`)**: Single most important post-expiry survival lever alongside scoring rules—turning **`W3`** (`-₹121,965` Post Delayed) into **`E10_W3_CAP3`** (`+₹765,482` Post Paper / **`+₹213,429` Post Delayed**) while delivering **`+₹1,749,389` P (`6/6` green, `₹0` DD)** / **`+₹1,554,282` D** Pre-Expiry.
5. **Paired `OptScale` + `ATR/Spread` Gate (`2.0x`)**: `OptScale` alone (`H6a_OPT_SCALE`) ranked **#51/51** Post-Expiry (`-₹1,841,929` P / `-₹2,365,764` D) because rescaling widened targets onto illiquid/wide-spread contracts. Pairing `OptScale` with `passes_atr_spread_gate()` (`exp_opt_move >= 2.0 * spread_pct`) fixed wide-spread slippage while preserving convexity.
6. **Tick-Level Selective Evaluation (`symbol_indices`)**: Evaluating affected symbols immediately on each tick transition instead of coarse `1.0s` polling improved `H0`, `W2`, `E5`, and `E10` simultaneously in Period 2 (`Nov 16–26` `19t` `E10` jumped `+₹1,948k → +₹2,288k` Paper).

---

## 3. Pre-Expiry vs. Post-Expiry Regime Shock (`Nov 16–23` vs `Nov 25–Dec 01`)

Splitting the 11 recorded sessions at the November monthly expiry uncovered the core structural limitation of spot-only intraday option buying:

| Config | Regime (Days) | Opps | Trades (P) | Paper Gross | Charges (`% Gross`) | Paper Net | Delayed Gross | Delayed Charges (`%`) | Delayed Net |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **`E15_15S_FLAG25_BODY035_SCALED`** | Pre (`6`d) | `442` | `7,486` | `+₹2,124,978` | `₹596,855` (`28.1%`) | **`+₹1,528,123`** | `+₹2,005,280` | `₹596,885` (`29.8%`) | **`+₹1,408,395`** |
| **`E15_15S_FLAG25_BODY035_SCALED`** | Post (`5`d) | `1,303` | `21,933` | `+₹3,490,454` | `₹2,572,281` (`73.7%`) | **`+₹918,174`** | `+₹2,870,712` | `₹2,564,972` (`89.3%`) | **`+₹305,740`** |
| **`E10_W3_CAP3`** *(Prod)* | Pre (`6`d) | `564` | `9,820` | `+₹2,520,282` | `₹770,893` (`30.6%`) | **`+₹1,749,389`** | `+₹2,325,142` | `₹770,861` (`33.2%`) | **`+₹1,554,282`** |
| **`E10_W3_CAP3`** *(Prod)* | Post (`5`d) | `1,528` | `24,676` | `+₹3,626,136` | `₹2,860,654` (`78.9%`) | **`+₹765,482`** | `+₹3,055,825` | `₹2,842,396` (`93.0%`) | **`+₹213,429`** |
| **`W3_15S_FLAG25_3BAR045_OPT_SPREAD`** | Pre (`6`d) | `596` | `10,360` | `+₹2,657,052` | `₹815,560` (`30.7%`) | **`+₹1,841,492`** | `+₹2,462,613` | `₹815,550` (`33.1%`) | **`+₹1,647,064`** |
| **`W3_15S_FLAG25_3BAR045_OPT_SPREAD`** | Post (`5`d) | `1,664` | `26,117` | `+₹3,407,717` | `₹3,021,385` (`88.7%`) | **`+₹386,333`** | `+₹2,874,809` | `₹2,996,774` (`104.2%`) | **`-₹121,965`** |
| **`W2_15S_FLAG25_OPT_SPREAD`** | Pre (`6`d) | `953` | `16,163` | `+₹3,496,009` | `₹1,239,573` (`35.5%`) | **`+₹2,256,436`** | `+₹3,254,395` | `₹1,238,758` (`38.1%`) | **`+₹2,015,637`** |
| **`W2_15S_FLAG25_OPT_SPREAD`** | Post (`5`d) | `2,467` | `32,145` | `+₹3,399,845` | `₹3,599,477` (`105.9%`) | **`-₹199,632`** | `+₹2,915,903` | `₹3,551,796` (`121.8%`) | **`-₹635,893`** |
| **`H0_BASELINE`** | Pre (`6`d) | `1,032` | `17,138` | `+₹2,966,946` | `₹1,339,007` (`45.1%`) | **`+₹1,627,939`** | `+₹2,702,989` | `₹1,337,882` (`49.5%`) | **`+₹1,365,107`** |
| **`H0_BASELINE`** | Post (`5`d) | `2,736` | `27,890` | `+₹1,669,235` | `₹3,078,124` (`184.4%`) | **`-₹1,408,889`** | `+₹1,244,773` | `₹3,018,747` (`242.5%`) | **`-₹1,773,974`** |

### Why Post-Expiry Broke Most Intraday Spot-Breakout Configs
1. **`~2.7x` Opportunity Volume + Lower Convexity**: In `Nov 25 – Dec 01` (`5` sessions), `E10_W3_CAP3` accepted `1,528` opportunities (`305.6/day`) vs `564` Pre-Expiry (`94.0/day`). Fresh next-month options have ~30 DTE (higher nominal premium, lower percentage gamma/delta move per `1%` spot impulse, and wider bid-ask ticks).
2. **`0.23%` Sell-Value Tax Compression**: Because Paper gross profit per trade is smaller on fresh-month contracts while notional option premium is higher, charges surged from **`30.6%`** (`E10` Pre-Expiry) to **`78.9%`** of Paper gross (**`93.0%`** Delayed) Post-Expiry.
3. **`E15` (`Body >= 0.35%`) Drawdown Advantage**: Adding active-bar candle body filtering (`E15`) cut Post-Expiry trades `11.1%` vs `E10` (`21,933` vs `24,676`), dropped Post Paper DD from `₹192,955` to **`₹52,979`**, and won Post-Expiry `#1` (**`+₹918,174` P / `+₹305,740` D**), while sacrificing some Pre-Expiry upside (`+₹1,528,123` P vs `E10` `+₹1,749,389`). Notably, `5/5` of the Post-Expiry Top 5 (`E15`, `E10`, `W3`, `E6`, `W6`) generalized cleanly into Pre-Expiry (`all positive P & D`).

---

## 4. Track & Strike Behavior (Why Single-Track Live Selection Became Regime-Dependent)

### 4.1 Strike Moneyness Inversion Post-Expiry
Across all `51` experiments under statutory charges (`Nov 16 – Dec 01`):
- **`ITM` / `ITM1` tracks collapsed Post-Expiry:** Every `ITM` / `ITM1` track (`fast_momentum_ITM`, `micro_chandelier_ITM1`, `trend_pullback_ITM`, `micro_chandelier_runner_ITM1`, `trend_pullback_runner_ITM`) suffered **negative 51-experiment average Paper (`-₹37,218` to `-₹50,598`) and Delayed (`-₹55,756` to `-₹81,781`)** returns, despite ranking mid-to-upper pack Pre-Expiry (`+₹58k–₹77k` P). High ITM option prices attract heavy `0.23%` sell-value charges on small percentage scalps.
- **Only `7` of `23` tracks averaged positive Paper P&L Post-Expiry across 51 configs**, all `ATM` or `OTM`:
  1. `structural_convexity_runner_ATM` (`49/51` P positive, `46/51` D; `+₹44,012` P / `+₹33,354` D avg Post; `+₹73,026` P Pre)
  2. `fast_momentum_OTM` (`44/51` P, `37/51` D; `+₹24,171` P / `+₹16,135` D avg Post; `+₹37,442` P Pre)
  3. `volatility_expansion_ratchet_runner_ATM` (`38/51` P, `29/51` D; `+₹20,305` P / `-₹3,946` D avg Post; `+₹89,032` P Pre `#3`)
  4. `volatility_expansion_ratchet_ATM` (`+₹12,917` P avg Post; `+₹80,072` P Pre)
  5. `fast_momentum_ATM` (`+₹12,753` P avg Post; `+₹65,567` P Pre)
  6. `volatility_expansion_ATM` (`+₹9,933` P avg Post; `+₹83,913` P Pre)
  7. `opening_thrust_convex_runner_ATM` (`33/51` P, `26/51` D; `+₹2,371` P / `+₹808` D avg Post; `+₹13,312` P Pre)
- **Uncapped Runners Helped (`-₹8,781` vs `-₹12,292` avg Post across 51 exps)** by removing artificial target ceilings on outlier trend legs (`600s` stale-ratchet guard), especially turning `structural_convexity_ATM` (`-₹21,664` avg Post) into **`structural_convexity_runner_ATM`** (`+₹44,012` avg Post).

### 4.2 Standout Production Tracks Under `E10_W3_CAP3` (`11` Days)
| Track | `E10` Trades | `E10` WR | Fees (`% GP`) | Pre 6d (P / D) | Post 5d (P / D) | **11d Combined P (DD)** | **11d Combined D (DD / Ret)** |
|---|---:|---:|---:|---:|---:|---:|---:|
| **`volatility_expansion_ratchet_runner_ATM`** | `1,846` | `27.1%` | `₹191,365` (`48.4%`) | `+₹103,028` (`6/6`) / `+₹95,728` (`6/6`) | `+₹100,798` (`5/5`) / `+₹73,723` (`5/5`) | **`+₹203,826`** (`₹0` DD) | **`+₹169,451`** (`₹0` DD / `83%`) |
| **`structural_convexity_runner_ATM`** | `1,647` | `32.4%` | `₹169,471` (`48.0%`) | `+₹81,932` (`5/6`) / `+₹76,693` (`5/6`) | `+₹102,009` (`4/5`) / `+₹95,577` (`4/5`) | **`+₹183,941`** (`₹4,490` DD) | **`+₹172,269`** (`₹15,609` DD / `94%`) |
| **`fast_momentum_OTM`** | `1,608` | `30.7%` | `₹150,656` (`57.2%`) | `+₹41,133` (`4/6`) / `+₹37,457` (`4/6`) | `+₹71,563` (`5/5`) / `+₹64,471` (`5/5`) | **`+₹112,696`** (`₹1,376` DD) | **`+₹101,927`** (`₹2,389` DD / `90%`) |

*(While daily per-track leaders rotated depending on tape speed—making single-track picking noisy day to day—those three tracks achieved `9/11` to `11/11` green sessions across both Pre-Expiry and Post-Expiry regimes.)*

---

## 5. Settled Refutations & Retired Variations (Do Not Re-Test)

1. **Midday Freeze (`11:30–13:30` & `12:00–13:00` IST) — REJECTED**:
   - Under statutory charges on `E10_W3_CAP3`, adding `12:00–13:00` (`E19`) cut Post Paper `+₹765,482 → +₹282,883`, flipped Post Delayed **`+₹213,429 → -₹239,221`**, and cut Pre Paper `+₹1,749,389 → +₹1,575,379`. `11:30–13:30` (`E20`) was worse (`+₹236,619` P / `-₹104,613` D Post; `+₹1,129,112` P Pre). Same degradation occurred on `W2`, `W3`, and `H0`.
2. **Ultra-Tight `2%` Spread Gate (`E13_W2_SPREAD2PCT`) — REJECTED**:
   - Starved execution fill rate across valid trends (`+₹115,181` P / `-₹376,891` D Post; `#36` Pre-Expiry at `+₹1,254,474` P) vs `3%` + `2.0x ATR/Spread`.
3. **`30s` Dwell (`H4b_ELAPSED_30S`) & High `ATR >= 0.30%` (`H2a`) / `Cap <= 1` (`H5c`) — REJECTED**:
   - `30s` dwell (`H4b`) scored `#50/51` Post (`-₹1,563,950` P / `-₹1,961,642` D); `ATR >= 0.30%` (`H2a`) and `Cap <= 1` (`H5c`) choked sample size and Pre-Expiry compounding.
4. **`14:00` Early Entry Freeze (`E11`, `E12`) — REJECTED**:
   - Missed afternoon breakout legs without improving Delayed Post-Expiry (`E12`: `-₹90,229` D Post vs `E10` `+₹213,429`).
5. **Retired High-Churn / Negative-EV Execution Tracks**:
   - `gamma_runner_OTM2` (`0/45` profitable configs in Epoch 1).
   - `fixed_target_{ITM,ATM,OTM}` & `delta_scalp_ITM2` (small fixed targets destroyed by statutory brokerage + `0.23%` sell tax + GST; `delta_scalp_ITM2` had `6.0%` Delayed retention pre-charge).
   - `composite_shared_{ITM,ATM,OTM}` (retired after narrowing active `v1` styles).

---

## 6. Retirement Decision & Direction for Next Strategy Architecture

### Why This Series Is Being Retired
- **Incremental `ScoringEngine3` threshold tweaking is exhausted**: Across 51 combinations of dwell timers, OLS buffers, 3-bar/body thresholds, cooldowns, and spreads, only `2/51` (`E15`, `E10`) stayed net-positive in Delayed Post-Expiry, and overall 23-track Delayed edge compressed to **`~7%` of gross (`93%` consumed by charges in `E10`)**.
- **Day-to-day track winner dispersion** comes from forcing the *same* 5m equity-breakout trigger onto heterogeneous option regimes (low-DTE high-gamma expiry weeks vs high-DTE flat post-expiry weeks) while trailing purely on option price action without strike-level Greeks or spread-cost awareness.

### Concrete Insights Carried Into the Next Architecture
1. **Use Canonical Charges + Pre/Post Split Immediately**: Never optimize without `core/common/charges.py`; validate every prototype on **Post-Expiry (`DTE >= 20`)** first, then check Pre-Expiry convexity.
2. **Exploit Newly Recorded Upstox Option Greeks (`2026-12-01`)**: `option_depth.parquet` now records `delta`, `gamma`, `theta`, `vega`, `iv`, and `oi`. Instead of static `ITM/ATM/OTM` buckets, select strikes by **delta-per-rupee / theta-to-expected-move ratio** or avoid buying high-premium post-expiry contracts whose expected intraday move cannot outrun `0.23%` sell tax + spread.
3. **Shift From High-Frequency Scalps (`25k` trades / 5d) to Fewer, Higher-Move Trades**: Break statutory cost ceilings either via **longer holding horizons / structural multi-bar trends**, **`Body >= 0.35%`-style conviction gating**, or **defined-risk / hedged structures** rather than competing for `~5%–8%` option scalps against `0.23%` sell-side turnover tax.
4. **Preserve Proven Operational Infrastructure**: Keep `shm_ohlc_221` + signal lifecycle, `RMSService` ATR/spread liquidity checks, `volatility_expansion_ratchet_runner_ATM` / `structural_convexity_runner_ATM` benchmark references, `ColumnarSimEngine` tick parity, and `SimDiskCache`.
