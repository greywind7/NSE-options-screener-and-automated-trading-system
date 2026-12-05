# Experiment Journal 2 — Fixing False Alarms, Unlocking Trends Early, Capital Tiers (`₹50k–₹250k`) & Blind `Dec 03–04` Stress Test (`2026-12-04 – 2026-12-05`)

> **Status**: **COMPLETED — KEPT LIVE IN `docs/live/`** *(archive only once Cycle 3 testing wraps up and you give the word)*  
> **New to any term here?** Keep [`README.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/experiment_journals/README.md) open for plain-English definitions of every knob (`rVOL`, `ATR%`, `day_pos`, `Lee-Ready`, `DYN_STALL`, `Starvation`, `AccuScore`).  
> **Manifest**: [`EXPERIMENT_MANIFEST_PRECISION_AND_TIMING.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/EXPERIMENT_MANIFEST_PRECISION_AND_TIMING.md) | **Master Report**: [`PRECISION_AND_TIMING_SUMMARY.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/PRECISION_AND_TIMING_SUMMARY.md) | **Raw Data**: [`data/experiments/precision_alpha_research/`](file:///Users/yorha/Documents/Trading%20Stuff/data/experiments/precision_alpha_research)

---

## 1. Why We Conducted This Experiment (Plain Story)

After Cycle 1 ([`journal-1.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/experiment_journals/journal-1.md)), we had a huge clue: **Signed Tick Flow (`Effort_Res`)** and **Volume×Price (`Tandem_Prod`)** found way better trades than our old `E10` baseline — **but four real problems stopped us from trusting them live:**

1. **Still Too Many Low-Edge Alerts (`73%–81%` fee drag Post-Expiry)**: Both `Effort_Res` and `Tandem_Prod` still fired on low-volume (`1.5x–2.4x rVOL`) and sleepy (`ATR < 0.25%`) stocks whose moves couldn't clear NSE sell taxes + spreads.
2. **Missing Big Second-Wave Breakouts (`recent_pole` Lock)**: `E10` still froze a stock for `25` minutes after a Flag pole (`5` bars), blocking `36.4%`-win continuation trends.
3. **Regressions & Pre vs. Post Split Confusion**: Blocking `< 0.25% ATR` stocks helped Post-Expiry (`28 DTE`) hugely, yet cut Pre-Expiry (`<= 7 DTE`) cheap gamma profits — *plus* naive regressions capped uncapped runner tracks and risked double-scaling with `option_convexity_scaling`.
4. **Real Money Limits (`₹50k` to `₹250k`) & Blind Validation**: You noticed that `₹250k` and `₹200k` looked identical, `₹100k` shifted which tracks won, and `₹50k` had higher drawdowns. We also just had **`Dec 03` (a choppy delay day where baseline lost 4× normal)** and **`Dec 04` (the best overall trend day yet)** — the ultimate untouched **blind stress test**!

---

## 2. Detailed Checklist of What We Tested & What We Hoped to Achieve

- [x] **Part 1A — Precision Pruning (`Track A`: `EXP-A1..A6`)**
  - *What we tested*: Raising minimum volume (`rVOL >= 2.5x/3.0x`), requiring jumpy enough stocks (`ATR% >= 0.20% / 0.25% / 0.30%`), requiring price near today's high/low (`day_pos >= 0.80 / 0.85`), banning flip-flops (`A6`), and **DTE-Switching (`EXP-A5 / A5b`)** (loose rules when `DTE <= 7`, strict rules when `DTE > 7`).
  - *What we hoped to achieve*: Slash fake alarms (`FP`) cleanly, cut Post-Expiry fee drag down to `~50–60%`, and keep Pre-Expiry intact.

- [x] **Part 1B — Unlocking Trends Earlier (`Track B`: `EXP-B1..B3`) & Opposite Chop Ideas (`Track C`: `C1`, `C2`)**
  - *What we tested*: **`EXP-B1-POLE-UNLOCK`** (unlocking the 5-bar `recent_pole` freeze *only* when uptick/downtick `flow_share >= 0.62`, strong close `CLV >= 0.60`, and strong effort `>= 1.50` confirm), **`EXP-B1b-DP80`** (`+ day_pos >= 0.80`), **`EXP-B2-HYBRID-FLOW`** (merging `Tandem_Prod`'s fast 10s trigger + `Effort_Res` tick flow), **`EXP-B3-IGNITION`** (2-bar fast extreme breakouts), **`EXP-C1-ORB-COIL`** (morning tight-range breakouts), and **`EXP-C2-MIDDAY-FADE`** (betting against stretched midday spikes to hedge choppy days).
  - *What we hoped to achieve*: Catch *more* true movers *earlier* on spot before option prices run away, plus see if `C1`/`C2` protect choppy days.

- [x] **Part 2 — Selective Regressions, `DYN_STALL` & Live Greeks (`Track D`: `5` Modes × `G0–G4` × `Core-8`)**
  - *What we tested*: Clean **zero double-scaling** (turned OFF `option_convexity_scaling` whenever Delta/Gamma ran), strictly causal walk-forward ML fits (`fit < today`, strictly `<= Dec 02`), **`REG_SELECTIVE`** (let ML set stops/timeouts + targets ONLY on fixed-target tracks, leaving the 14 `runner`/`ratchet` tracks uncapped!), **`REG_DYN_STALL`** (adds `10`-min `600s` early exit for dead `>7 DTE` trades `< +1.5%` peak), **`ACCUSCORE_CORE_8`** (pruning bottom 15 tracks), and **`Nov 30–Dec 02` Live Greeks (`G2–G4`)**.
  - *What we hoped to achieve*: Fix runner clipping cleanly, stabilize chop days, test whether trimming to top 8 tracks lowers fees, and verify if live exchange Greeks beat simple Delta estimates.

- [x] **Part 3 — Account Budget Tiers (`Track E`: `₹50k`, `₹100k`, `₹150k`, `₹200k`, `₹250k` per track)**
  - *What we tested*: Replayed core strategies across all 5 capital caps under the `1`-lot mandate, logging **Margin Starvation %**, **ROIC %**, and **Max Drawdown %**.
  - *What we hoped to achieve*: Understand why `₹200k ≈ ₹250k`, why tracks swap rankings below `₹150k`, which tracks survive across *every* budget, and whether clean precision filters keep `₹50k` accounts profitable.

- [x] **Part 4 — Untouched Blind Control Stress Pair (`Dec 03` Chop & `Dec 04` Mega-Trend)**
  - *What we tested*: Ran everything frozen (`<= Dec 02`) on `Dec 03` and `Dec 04` with Live Upstox Greeks & all budget tiers.
  - *What we hoped to achieve*: Catch any strategy that was silently overfit to November chop vs. true all-weather edge.

---

## 3. Did We Achieve It or Not? (Honest Plain-English Results)

### 1. Spot & Signal Purity (Before Options — Proving It Wasn't Curve-Fitting!)
- **Achieved Big With `EXP-B1-POLE-UNLOCK`**: On almost the exact same number of alerts as `E10` (`5,597` vs `5,503`), unlocking `recent_pole` captured **`+251` MORE true spot winners (`1,560` vs `1,309`) AND had `-157` FEWER false alarms**, while firing **`24.5s` earlier** (`27.87%` Vol-Win vs `E10`'s `23.79%`)!
- **`EXP-B1b-DP80` (`30.50%` spot win)** and **`EXP-A4b` (`31.29%` spot win)** cut `47%–79%` of false alarms cleanly.
- **`EXP-A2-TP-RV25-ATR25` Warning Sign on Spot**: Even though it won Post-Expiry options in November, on raw stock behavior its `15m` reversal whipsaw rate actually **went up** (`11.31%` vs `E10`'s `8.69%`) because `Tandem_Prod` uses a quick 10-second trigger *without* checking buyer/seller tick flow!

### 2. Pre-Expiry vs. Post-Expiry Parity
- **`EXP-A2-TP-RV25-ATR25` (The Static Split Lesson)**:
  - Crushed **Post-Expiry** (`+₹20.96L` Paper / `+₹15.09L` Delayed, `6/6` green days, fee drag dropped `79.5% -> 60.6%`).
  - **Yet dropped Pre-Expiry across `21 / 23` tracks** (`+₹14.09L` vs `E10`'s `+₹19.84L`) — worst hit on slow `ITM`/ratchet tracks (`fast_momentum_ITM -₹65k`), though *all `23/23` tracks still stayed net profitable*! Target scaling in Part 2 **could NOT fix this** because the `ATR >= 0.25%` gate blocked `0.18%–0.24%` Pre-Expiry trades before option exits ever ran.
- **What Fixed Both Regimes**:
  - Static: **`EXP-A1-ER-RV25`** (`rVOL >= 2.5` only on signed tick flow) beat `E10` in **both** Pre (`+₹20.30L` vs `+₹19.84L`) and Post (`+₹12.82L P / +₹6.83L D`).
  - Dynamic DTE: **`EXP-A5b-DTE-DP80`** (`<= 7 DTE` relaxed vs `> 7 DTE` strict) + `DYN_STALL` became our **#1 12-Day Delayed winner (`+₹33.21L`, `84.7%` retention)**.
  - Track B Champions: **`EXP-B1 REG_SELECTIVE`** went **`12/12` Main (`14/14` Paper incl. Blind!) = `+₹40.88L P / +₹32.76L D`**, and **`EXP-B2-HYBRID-FLOW FIXED`** hit `#1` 12-day Paper (**`+₹42.17L`, `12/12` green**).

### 3. Track C Specialists
- **`EXP-C1-ORB-COIL`**: Incredible on clean trend days (`0.57%` spot reversal, **`Dec 04: +₹7.61L P / +₹7.00L D` at `39.2%` WR**), bleeds on chop days (`Dec 03: -₹1.99L D`). Only use on confirmed trend mornings.
- **`EXP-C2-MIDDAY-FADE` (Clear Failure)**: **`0/14` green days (`-₹42.4L` across 12 days)**. Why? `67.8%` fought the 15-minute trend; option time decay destroys counter-trend option buyers even when spot touches VWAP later. **Right to reject.**

### 4. Regressions, `Core-8`, Outlier Check & Live Greeks
- **Did Regression Help?**
  - **Pure "override everything" `REG_RIDGE`**: **No**, hurt PnL (`B1: +₹39.7L -> +₹36.4L`).
  - **`REG_SELECTIVE` & `REG_DYN_STALL` (`600s` Post stall cutoff)**: **Clear YES on chop protection (`Dec 03` `E10` loss cut `72.5%`!), Delayed consistency (`A5b` `#1` 12d Delayed, `B1` `14/14` green Paper), and held up even on `Dec 04` trend (`B1b`: `+₹2.90L` 14d net uplift over `FIXED`!).**
  - **Why `FIXED` still slightly beat `SELECTIVE` on `A1`, `A2`, `B2` (`12`d)**: Checking the simulator code caught an unintended bug — `eff_conv` compressed slow `28-DTE` ratchet steps down to **`+1.125%`**, which is *smaller than a `1.4%` bid-ask spread*, getting ratchets whipped out on 1-tick spread noise! Plus non-runner ratchets were still hard-capped under `HGBR`.
- **Were Wins Propped Up by 1–2 Lucky Outlier Days?** **No — baseline `E10` actually was (`Top 2 days = 50.9%` of Delayed profit!)**, whereas **`A5b DYN_STALL` (`13/14` green, `Top 1 day = 14.5%`, median `+₹3.25L/day`)** and **`B1 REG_SELECTIVE` (`14/14` Paper green, worst Delayed day only `-₹37k`)** earn cleanly even after deleting their best 2 days!
- **`Core-8` Portfolio Pruning**: On `E10 FIXED`, running just top `8/23` tracks (`35%` of budget) earned **`+₹2.81L` Post Delayed — `159%` of the whole `23`-track Delayed total (`+₹1.77L`)**, proving the weakest tracks lost money after slippage.
- **Live Greeks (`24–28 DTE`)**: `G2` Live Delta helped noisy `E10` (`+76.7%` `3d` D; `+12.4%` Blind D) and `ER-BASE`, stayed neutral on `ER-RV25`/`B1`, and hurt `A2` slightly because flat far-expiry gamma stretches `TP` above real intraday pullbacks.

### 5. Budget Classes (`₹50k – ₹250k`) & Which Tracks Survive Everything
- **`₹200k ≈ ₹250k` Pre (`0%` starved), and *BEATS* `₹250k` Post Delayed** on `E10` (`+₹3.46L vs +₹1.77L`), `A1 SEL` (`+₹8.41L vs +₹6.38L`), and `B1 FIXED` (`+₹7.92L vs +₹7.69L`) — because tighter capital blocks 4th/5th late chop trades once good positions fill!
- **`₹150k`**: Best capital efficiency (`A1`: `+₹27.05L` 12d Delayed, `1.9%` Post MaxDD).
- **`₹50k` Crisis vs. Rescue**: Baseline `E10` **blew up Delayed (`-₹29.2k` Post D, `16.4%` DD, `67%` starved)**; **`A1-ER-RV25 REG_SELECTIVE` turned that exact same `₹50k` into `+₹6.09L` Post Delayed (`+77.2%` Post ROIC, `5.4%` DD)**! Cheap `OTM` pullback tracks (`trend_pullback_OTM`, `_runner_OTM`) jumped to **`#1–#2`** at `₹50k` as expensive ATM tracks starved `63–79%`.
- **Top All-Weather Track Survivors Across All `70` Tests (`14` configs × `5` budgets)**:
  - **`fast_momentum_ATM` (`70/70` Post P & D, `26.2%` WR)**
  - **`volatility_expansion_ratchet_runner_ATM` (`70/70` Post D, highest cash `+₹1.86L/14d avg`)**
  - **`volatility_expansion_ratchet_ATM` (`70/70` Post P & D)**
  - *(Worst survivors: `micro_chandelier_ITM1` `41/70` & legacy `ITM` pullbacks `50–53/70` — lock heavy margin, slow return.)*

### 6. Blind Stress Control (`Dec 03` Chop & `Dec 04` Trend) — Priceless Reality Check!
- **Held Big (`Effort_Res` / `Pole_Unlock` + `DYN_STALL`)**: While `E10 FIXED` lost `-₹1.68L` D on `Dec 03`, **`EXP-A1-ER-RV25 REG_DYN_STALL`** made **`+₹3.31L D` (`Dec 03`) + `+₹8.40L D` (`Dec 04`) = `+₹11.71L` Delayed**; **`EXP-B1b-DP80 REG_DYN_STALL`** made **`+₹11.69L` Delayed (`89.0%` retention, `36.4%` fees!)**.
- **Exposed Flaw (`Tandem_Prod`: `EXP-A2` / `EXP-A5b`)**: Held up on `Dec 03` chop (`+₹2.93L D`), **but dropped to `+₹3.08L–₹3.53L` D on `Dec 04` Mega-Trend** (< half of `A1`/`B1b`!) because firing 10s impulses without signed tick-flow burned `Cap3` (`3`/stock/day) slots early on morning chop!

---

## 4. Next Steps (Directly Triggering Journal 3)
1. **Immediate Selective Test ([`journal-3.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/experiment_journals/journal-3.md) / Manifest 2)**:
   - Derive `ATR_min` from real Option Price / Leverage / Live Gamma (no guessing!) and compare head-to-head against fixed `0.25%`.
   - Fix the `1.125% < spread` ratchet-step bug cleanly.
   - Re-run `Dec 04` regressions with `Dec 03` included overnight (`fit <= Dec 03`).
2. **Full A–Z `Dec 16` Verification**: Replay **ALL** prior Cycle 1 + Cycle 2 + Manifest 2 tests (both winners & rejected ideas) over `15` blind days $\to$ full `30` days end-to-end + `1`-lot concurrency $\to$ multi-lot scaling.

---

## 5. Master Summary of Key User Insights & Technical Clarifications From Discussion
1. **"Do we even have signed volume?"**: No aggressor flag exists in the feed — `flow_share` uses the causal **Lee-Ready tick rule** (volume on upticks vs downticks in [`stage1b_extract.py`](file:///Users/yorha/Documents/Trading%20Stuff/scripts/research_scoring_greeks/stage1b_extract.py#L171-L198)).
2. **"Did `rVOL`/`ATR` come from stocks or options?"**: Both directions (`> 2.5x`, `ATR < 0.20%` below `0.23%` tax hurdle) came from stock diagnostics; exact pairs had pilot option probing (which Blind `Dec 03–04` subsequently kept honest!).
3. **"Did we train on all data sequentially (leaking future)?"**: Verified **NO** in [`regressions_engine.py`](file:///Users/yorha/Documents/Trading%20Stuff/scripts/research_precision_timing/regressions_engine.py#L50-L96) (`date < d`). Fixed one subtlety: `Dec 04` was frozen at `Dec 02` rather than refitting overnight on `Dec 03`; we're adding `fit < d` daily refit in Manifest 2 / Cycle 3.
4. **"Can't use gamma if Pre-Expiry wasn't recorded!"**: Correct — historical `Nov 16–27` back-testing will use **Option Leverage (`Spot * Delta / Option Ask`) only (`gamma = 0`)**, because option price `Ask / Spot` (`1.4%` Pre vs `3.8%` Post) already encodes expiry speed safely without noisy synthetic `1-DTE` BS gamma; real Live Gamma is used strictly on `Nov 30–Dec 16+`.

---

## 6. Cycle 2 Reports Index (Active in `docs/live/`)
- [`PRECISION_AND_TIMING_SUMMARY.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/PRECISION_AND_TIMING_SUMMARY.md)
- [`part1_precision_and_timing_audit.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/precision_alpha_research/part1_precision_and_timing_audit.md) | [`part2_regime_selective_and_greeks.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/precision_alpha_research/part2_regime_selective_and_greeks.md)
- [`part3_budget_tiers_50k_250k.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/precision_alpha_research/part3_budget_tiers_50k_250k.md) | [`part4_blind_stress_dec03_dec04.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/precision_alpha_research/part4_blind_stress_dec03_dec04.md)
