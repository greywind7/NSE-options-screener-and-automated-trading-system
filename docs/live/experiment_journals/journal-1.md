# Experiment Journal 1 — Why Our Baseline Bled Fees & How Stock-Level Audits Changed Everything (`2026-12-04`)

> **Status**: **COMPLETED & ARCHIVED** (Reports stored in [`docs/archive/experiments/cycle1_scoring_and_greeks/`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/cycle1_scoring_and_greeks/2026-12-04_SCORING_AND_GREEKS_SUMMARY.md))  
> **New to any term here?** Keep [`README.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/experiment_journals/README.md) open alongside this — every metric is explained there in plain English.  
> **Raw Data**: [`data/experiments/scoring_alpha_research/`](file:///Users/yorha/Documents/Trading%20Stuff/data/experiments/scoring_alpha_research)

---

## 1. Why We Conducted This Experiment (Plain Story)

Our earlier `45 / 51`-track sweeps looked awesome in **Pre-Expiry** (`Nov 16–23`, when options have `<= 7` days left and explode quickly on any move: baseline `E10` made **+₹19.9 lakh** in 6 days).

**Then the monthly expiry rolled over (`Nov 25 – Dec 02`, fresh ~28-DTE options) — and profits collapsed:**
- Baseline `E10` dropped to **+₹8.7 lakh** on instant fills (**Paper**), and only **+₹2.37 lakh** once you waited a realistic `200–500ms` order delay (**Delayed**)!
- Almost **`80%` of gross trading profits vanished into NSE statutory charges (`0.23%` sell tax + `₹40`/trade + GST)**.

Until Cycle 1, we only looked at final option profit/loss — which made it impossible to tell *which* part was broken:
1. Were our **stock breakout signals (`ScoringEngine 3.1`)** firing on fake chop?
2. Were options moving too fast during the **`200–500ms` delay**?
3. Were our **fixed track targets & stop-losses (`+25% / -8%`)** simply mismatched to expensive 28-DTE options?

So we paused guessing and ran a clean surgical audit (`16` stock days `Nov 09–Dec 02` + `12` option days `Nov 16–Dec 02`).

---

## 2. Detailed Checklist of What We Tested & What We Hoped to Achieve

- [x] **Test 1A — Standalone Stock Signal Audit (Zero Options Yet, `16` Days)**
  - *What we did*: Inspected every `E10` signal (`5,503` alerts) *and* every near-miss candidate rejected by `E10`, plus tracked `1,217` stocks that actually moved `>= 1.0%` within 30 minutes. Also measured how much ATM option prices jump in `250ms`, `500ms`, `1s`, `5s`, `60s` right after a signal.
  - *What we hoped to achieve*: See clearly why trades lose (dead volume? reversals? slow stocks?), find out why we miss big stock movers, and prove mathematically whether waiting `500ms` genuinely hurts fills.

- [x] **Test 1B — Smarter Combined Scoring (`13` Variants: Tick Flow, Vol×Price, VWAP)**
  - *What we did*: Baseline `E10` uses strict rigid boxes (`CLV >= 0.75` AND `rVOL >= 2.0` AND `RoV >= 2.0` AND `thrust >= 2.0`). We tested **13 alternatives** — especially:
    - **`Effort_Res` (Signed Tick Flow)**: Requires buyers (`uptick volume`) or sellers (`downtick volume`) to own at least `58–60%` of the candle's volume, letting mild wicks pass.
    - **`Tandem_Prod` (Volume × Price Score)**: Lets giant volume compensate for a slightly smaller candle, catching fast spikes sooner.
    - **Intraday VWAP & Anchored VWAP (`AVWAP`)**: Requiring moves to align cleanly with VWAP or pole-anchored VWAP.
    - **Safety Gates (`RAW` vs `GATED`)**: Testing each signal *without* and *with* the spread safety rule (`ATR/Spread >= 2.0`) and `Max 3 trades/stock/day` (`Cap3`).
  - *What we hoped to achieve*: Find a cleaner stock signal that cuts dead trades Post-Expiry while keeping Pre-Expiry healthy.

- [x] **Test 2A — Adaptive Exit Targets & Stops (`Walk-Forward Regressions`)**
  - *What we did*: Fit simple straight-line (`REG_RIDGE`) and tree (`REG_HGBR`) models **strictly on past days (`< today`)** to predict how far a breakout usually moves (`MFE`), how bad winning trades pull back (`q80 MAE` for Stop-Loss), and when moves peak — then mapped those spot moves into option percentages using `G0` (simple price ratio) vs `G1` (estimated Black-Scholes Delta).
  - *What we hoped to achieve*: Let slow 28-DTE options automatically use realistic targets and tighter stops instead of blindly waiting for `+25%` every time.

- [x] **Test 2B — First Live Greeks Test (`Nov 30 – Dec 02`, `3` Days Only)**
  - *What we did*: Upstox started recording live exchange Greeks (`delta, gamma, theta`) on `Nov 30`. We tested `G0` (linear), `G1` (assumed Delta), `G2` (live Delta), `G3` (live Delta + downside Gamma), and `G4` (live Delta + symmetric Gamma + Theta).
  - *What we hoped to achieve*: See if real live Greeks beat simple assumptions.

---

## 3. Did We Achieve It or Not? (Honest Verdict)

### A. What Test 1A Proved (Crystal Clear — Biggest Eye-Opener)
1. **Why Post-Expiry Bled Fees (`76%` False Alarm Rate)**: Out of `5,503` `E10` alerts, only **`1,309` (`23.79%`)** turned into genuine volume-backed winners. The other `76%` either reversed or drifted sideways on dead volume.
2. **Slow Stocks Can't Beat NSE Taxes**: Stocks with small 5-minute range (`ATR% < 0.20%`) only moved `+0.18%` median — literally smaller than NSE's `0.23%` sell tax + spread!
3. **We Caught Big Moves `11` Minutes Late & Missed `58%` of Them**: Out of `1,217` major `>= 1%` stock moves, `E10` missed **`703` (`57.8%`)** and triggered `+685.8s` late on the rest. Why? A rule called **`recent_pole` lock** froze any stock for 5 bars (`25` minutes) after an earlier move — blocking **`3,013` follow-through setups that won `36.4%` of the time** (way higher than `E10` itself!).
4. **Why Delayed Trades Hurt**: Within `500ms` of an alert firing, ATM option asks jumped **`+0.13%`** (`+0.26%` Pre-Expiry) and **`+2.38%` (`+4.38%` Pre)** within `60s`.
5. **The 10-Minute Dead-Trade Rule (`600s`)**: If a trade hadn't started moving after `10` minutes, its chance of *ever* winning collapsed from **`23.8%` down to `7.0%`**.

### B. What Test 1B Achieved (Tick Flow Won — `RAW` & `AVWAP` Failed)
- **Winner (`P1_EFFORT_RES_GATED` — Signed Tick Flow)**: Doubled Post-Expiry Delayed profit to **`+₹6.93 lakh`** vs `E10`'s `+₹2.37 lakh` (**2.92× better!**) and jumped Post Paper `+65%` (`+₹14.37L` vs `+₹8.71L`) while keeping Pre-Expiry strong (`+₹17.70L`).
- **Speed Runner (`P1_TANDEM_PROD_GATED`)**: Caught more big movers earlier (`57.9%`, **`-94.2s` faster** than `E10`) and crushed Pre-Expiry (`+₹20.85L`), **but** flooded Post-Expiry with `3,231` alerts (`81%` fee drag!).
- **Proved Dead Wrong (Retire Cleanly)**:
  - **Dropping safety gates (`RAW`)** failed across EVERY single variant (`Cap3` + spread check are non-negotiable).
  - **`AVWAP` (Anchored VWAP)** lost **`-₹18.8L` to `-₹33.6L`** Post-Expiry because big initial bars drag the anchored VWAP deep *inside* the pullback, triggering fake breakouts prematurely.

### C. What Part 2 Regressions & Greeks Showed (Mixed — Revealed Two Flaws)
- `P1_EFFORT_RES_GATED` + `REG_RIDGE` hit `+₹32.89L` over 12 days (`+₹3.29M`), and `E10` + `REG_HGBR` lifted Post Delayed `+56%`.
- **Two problems caught right after**:
  1. Our `AccuScore` consistency check showed raw profit hid `11%`-win-rate lottery tracks (`volatility_expansion_ATM`), whereas steady `25%–45%` WR tracks (`opening_thrust_convex`, `structural_convexity_runner`, `fast_momentum_ATM/OTM`) made consistent profits day after day.
  2. Applying regression targets across *all* tracks accidentally capped uncapped runner tracks AND left native `option_convexity_scaling` enabled at the same time (risking **double-scaling**). Also, `3` days of `28-DTE` Greeks (`Nov 30–Dec 02`) was too small and far from expiry (`Gamma = 0.0042`) to prove Greeks value clearly.

---

## 4. Next Steps & Transition Into Journal 2
Cycle 1 diagnosed *where* the money was leaking (`low rVOL/ATR churn`, `recent_pole` blind spot, `600s` zombies, double-scaling/clipped runners). That directly launched **Cycle 2 ([`journal-2.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/experiment_journals/journal-2.md))**:
1. Prune low `rVOL`/`ATR` churn and fix the `recent_pole` lock under tick-flow confirmation.
2. Add **zero double-scaling**, **Selective Regression** (`REG_SELECTIVE` — never cap runners!), and **`REG_DYN_STALL`** (`600s` Post stall exit).
3. Test realistic **small-to-large budgets (`₹50k–₹250k`)** and validate untouched on **`Dec 03` Chop & `Dec 04` Trend**.

---

## 5. Archived Files & Reports Index

### Cycle 1 Archived Reports ([`docs/archive/experiments/cycle1_scoring_and_greeks/`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/cycle1_scoring_and_greeks))
- Manifest: [`2026-12-04_EXPERIMENT_MANIFEST_SCORING_AND_GREEKS.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/cycle1_scoring_and_greeks/2026-12-04_EXPERIMENT_MANIFEST_SCORING_AND_GREEKS.md)
- Executive Summary: [`2026-12-04_SCORING_AND_GREEKS_SUMMARY.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/cycle1_scoring_and_greeks/2026-12-04_SCORING_AND_GREEKS_SUMMARY.md)
- Detailed Sub-Reports (`scoring_alpha_research/`): [`README.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/cycle1_scoring_and_greeks/scoring_alpha_research/README.md) | [`part1_scoring_audit.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/cycle1_scoring_and_greeks/scoring_alpha_research/part1_scoring_audit.md) | [`part1_volume_vwap_ablation.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/cycle1_scoring_and_greeks/scoring_alpha_research/part1_volume_vwap_ablation.md) | [`part2_regression_models.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/cycle1_scoring_and_greeks/scoring_alpha_research/part2_regression_models.md) | [`part2_track_scaling_matrix.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/cycle1_scoring_and_greeks/scoring_alpha_research/part2_track_scaling_matrix.md) | [`part2_greeks_contrast_nov30_dec02.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/cycle1_scoring_and_greeks/scoring_alpha_research/part2_greeks_contrast_nov30_dec02.md)

### Earlier Legacy Archive Folders (`docs/archive/`)
- [`pre_cycle1_45_51/`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/pre_cycle1_45_51): Early `45/51` track sweeps, FP analysis, and `E10_W3_CAP3` baseline (`Nov 25–Dec 02`).
- [`audits_and_architecture/`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/audits_and_architecture) & [`daily_logs/`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/daily_logs): System audits (`Nov 14–28`), ADR specs, and rotated logs.
