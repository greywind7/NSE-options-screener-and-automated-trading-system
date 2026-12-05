# Experiment Manifest: Precision Filtering, Early-Lock Recovery & Regime-Aware Scaling (`Scoring 3.2`)

> **Status**: **ACTIVE DESIGN & VALIDATION (`2026-12-04`)**  
> **Supersedes (Archived)**: [`2026-12-04_EXPERIMENT_MANIFEST_SCORING_AND_GREEKS.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/cycle1_scoring_and_greeks/2026-12-04_EXPERIMENT_MANIFEST_SCORING_AND_GREEKS.md)  
> **Prior Quantitative Baseline**: [`SCORING_AND_GREEKS_SUMMARY.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/cycle1_scoring_and_greeks/2026-12-04_SCORING_AND_GREEKS_SUMMARY.md) & [`docs/archive/experiments/cycle1_scoring_and_greeks/scoring_alpha_research/`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/cycle1_scoring_and_greeks/scoring_alpha_research/README.md)  
> **Target Data Scope**:
> - **Main Experiment Matrix**: `16` Spot Sessions (`Nov 09 – Dec 02, 2026`), `12` Full Option Depth Sessions (`6` Pre-Expiry `Nov 16–23` + `6` Post-Expiry `Nov 25–Dec 02`), `3` Live Greeks Sessions (`Nov 30–Dec 02`).
> - **Strict Blind Control Stress Pair (DO NOT TRAIN / TUNE ON THESE)**: **`2026-12-03`** *(severe chop day where baseline Delayed lost ~`4×` average)* and **`2026-12-04`** *(best single overall trend day since experiment start)*. Both sessions are **strictly excluded** from all parameter discovery, regression fitting (`fit <= 2026-12-02` only), and threshold selection, then replayed untouched at the end as a pure out-of-sample stress control!
> **Follow-On Full-Month Dynamic Study (`2026-12-16`)**: [`FUTURE_PLAN_DYNAMIC_SCORING_DEC16.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/FUTURE_PLAN_DYNAMIC_SCORING_DEC16.md)  
> **Artifact Boundary**: All experiment code lives under `scripts/` and raw JSON/Parquet outputs go strictly under `data/experiments/` (never `docs/`).

---

## 1. Why This New Manifest Exists (What Part 1 & Initial Filter Probes Proved)

Our first completed research cycle (`Scoring Audit + Volume/VWAP + Regressions + Greeks`) established four hard empirical facts:
1. **Binary walls hurt recall**: Strict orthogonal gates (`CLV >= 0.75 AND rVOL >= 2.0 AND RoV >= 2.0 AND thrust >= 2.0`) leave `~1,097` high-accuracy continuation winners behind and fire `~11.4` minutes (`+685.8s` median) after major movers start.
2. **Tick-flow & Volume×Price tandem scoring unlocks signal timing & recall, *but unpruned low-volatility chop caps profits***:
   - `P1_EFFORT_RES_GATED` (`flow_share * rVOL * body/ATR`) raised Post-Expiry Paper from `+₹870.6k` -> `+₹1,436.7k` (`+192%` Delayed), yet still carried `73.2%` fee drag across `34,053` trades because `1,046` alerts in `rVOL [1.5, 2.0)` won only `16.25%` and low-ATR (`< 0.25%`) stocks stalled.
   - `P1_TANDEM_PROD_GATED` (`sqrt(rVOL * RoV) * body/ATR * (0.5 + CLV)`) cut breakout lag the most (`57.9%` of `1,217` movers caught vs `42.2%` `E10`, firing `-94.2s` mean earlier), **but** flooded noisy low-ATR stocks (`838/day` raw, `80.9%` fee drag gated), capping Post Delayed at `+₹269k–₹428k`.
3. **Diagnostic `TP` vs. `FP` feature audit + `12`-day pilot probe (`2026-12-04`) changed the picture dramatically**:
   - Filtering `P1_TANDEM_PROD_GATED` with **`rVOL >= 2.5x` + `ATR% >= 0.25%`** jumped Post-Expiry Paper to **`+₹2,141,776` (`6/6` green days!)** and Post Delayed to **`+₹1,537,496`** (`60.1%` fee drag) — **more than 2× any prior result** — by dropping `59%` of weak FPs while keeping fast ignition!
   - Filtering `P1_EFFORT_RES_GATED` with **`rVOL >= 3.0x` + `ATR% >= 0.30%` + `day_pos >= 0.85`** cut trades by **73.6%** (`34,053 -> 9,007`), cut fee drag to **`45.4%`**, lifted spot precision to **`31.3%`**, lifted option Win Rate to **`28.1%`**, and boosted Post Delayed to **`+₹1,097,277`** (`84.5%` Delayed retention, `5/6` green Delayed days!).
   - Meanwhile, **`P1_EFFORT_RES_GATED` + `rVOL >= 2.5x` alone** was the **only variant to beat `E10` in BOTH regimes simultaneously** without harming Pre-Expiry (`+₹2,030,519 P / +₹1,854,986 D` Pre `6/6` green vs `E10` `+₹1,987k / +₹1,768k`, AND `+₹1,301,572 P / +₹734,283 D` Post vs `E10` `+₹871k / +₹237k`).
4. **The remaining unsolved frontier**: Why did `TP + (2.5 / 0.25%)` sacrifice Pre-Expiry (`+₹2.08M -> +₹1.41M`), why do all engines still suffer a `+626s` lag after Flag poles, and how do our `Part 2` dynamic regressions (`REG_RIDGE`, `REG_HGBR`) + `Live Greeks (G3/G4)` + `AccuScore` track pruning stack on top of these cleaned signals?

---

## 2. Explicit Experiment Naming Convention (Self-Documenting IDs)

To avoid cryptic label soup (`TP_RV25_ATR25` vs `ER_DP85` vs `P1B`), **every experiment in this manifest follows a readable 4-part structured name**:

```text
<FAMILY_ID>__<BASE_ENGINE>__<FILTER_PROFILE>__<EXIT_AND_PORTFOLIO_MODE>
```

Every table in this document pairs the **Structured ID** with a **Full Plain-English Name & Complete Parameter Definition** so every threshold is immediately readable without cross-referencing code.

---

## 3. Master Catalog of Planned Experiments (Detailed Specifications)

### Track A — Precision Filtering: Eliminating Low-Vol / Low-ATR / Mid-Range False Positives
*Goal*: Quantify the exact confusion-matrix trade-off (**True Positives kept vs. False Positives rejected as True Negatives**) and fix the **Pre-Expiry vs. Post-Expiry divergence** seen in our pilot probe.

| Exp Code | Plain-English Title | Base Signal Engine | Exact Entry Filter Rule Added | Problem Addressed & Hypothesis |
|---|---|---|---|---|
| **`EXP-A0-E10`** | **Control Baseline (`ScoringEngine 3.1`)** | `E10_W3_CAP3` | `15s` dwell, `Flag25`, `3Bar >= 0.45%`, `CLV >= 0.75`, `rVOL >= 2.0`, `RoV >= 2.0`, `ATR/Spread >= 2.0`, `Cap3` | Reference control (`+₹870.6k P / +₹236.9k D` Post; `+₹1,987.1k P / +₹1,767.7k D` Pre). |
| **`EXP-A1-ER-RV25`** | **Signed Flow Effort + Raised Volume Floor (`2.5x`)** | `Effort_Res` (`flow_share >= 0.58/0.60`, `eff >= 1.10/1.25`, `CLV >= 0.55`, `RoV >= 1.5`) | Raise minimum relative volume from `1.5x -> 2.5x` (`NO ATR% floor`, `NO day_pos floor`, keeps `ATR/Spread >= 2.0` & `Cap3`) | **Eliminates dead-volume `1.5x–2.5x` churn while keeping cheap Pre-Expiry setups alive.** Pilot proved this improves Post (`+₹1.30M P / +₹734k D`) **AND beats `E10` Pre (`+₹2.03M P / +₹1.85M D`, `6/6` green!)**. Run with Part 2 Regressions & Greeks to push Pre+Post higher. |
| **`EXP-A2-TP-RV25-ATR25`** | **Impulse Composite + Volume (`2.5x`) + Volatility (`0.25% ATR`)** | `Tandem_Prod` (`S_impulse = sqrt(rVOL*RoV)*(body/ATR)*(0.5+CLV) >= 2.2/2.6`, `10s`, `CLV >= 0.50`, `3Bar >= 0.25%`) | Add `rVOL >= 2.5x` **AND** `5m ATR / Spot >= 0.25%` (+ `ATR/Spread >= 2.0` & `Cap3`) | **Pilot Champion (`+₹2.14M P / +₹1.54M D` Post, `6/6` green).** Tests `Tandem_Prod`'s fast ignition stripped of slow `ATR < 0.25%` stocks that cannot clear `0.23%` sell fees. Also sweep softer `ATR% ∈ {0.18%, 0.20%, 0.22%, 0.25%}` to recover Pre-Expiry edge! |
| **`EXP-A3-TP-TRIPLE-85`** | **Impulse Composite + Triple Near-Extreme Precision Gate** | `Tandem_Prod` + `ATR/Spread >= 2.0` + `Cap3` | Add `rVOL >= 2.5x` **AND** `ATR% >= 0.25%` **AND** `day_pos >= 0.85` (within top/bottom 15% of day range) | Rejects mid-range chop; pilot slashed fees to `50.2%`, raised Post WR to `26.8%`, Delayed retention `80.1%` (`+₹1.50M D` Post) & `6/6` green Pre (`+₹1.26M P`). |
| **`EXP-A4-ER-TRIPLE-85`** | **Signed Flow Effort + High-Conviction Triple Gate (`2.5/0.25/0.85` & `3.0/0.30/0.85`)** | `Effort_Res` + `ATR/Spread >= 2.0` + `Cap3` | Variant 4a: `rVOL >= 2.5, ATR% >= 0.25%, day_pos >= 0.85`<br>Variant 4b: `rVOL >= 3.0, ATR% >= 0.30%, day_pos >= 0.85` | **Highest single-signal precision (`31.3%` spot Vol-Conf Win) & lowest Post fee drag (`45.4%`)**, `84.5%` Delayed retention (`+₹1.10M D` Post on only `9,007` trades!). Ideal for small live accounts or strict capital limits. |
| **`EXP-A5-DTE-ADAPTIVE`** | **DTE-Aware Pre- vs. Post-Expiry Precision Filter** | Best of `Tandem_Prod` / `Effort_Res` + `ATR/Spread >= 2.0` + `Cap3` | Causal calendar DTE rule:<br>• When **`DTE <= 7` (Pre-Expiry)**: `rVOL >= 2.25`, `ATR% >= 0.18%`, `day_pos >= 0.55` (allow mid-day trend resumptions on cheap gamma)<br>• When **`DTE > 7` (Post-Expiry)**: `rVOL >= 2.5`, `ATR% >= 0.25%`, `day_pos ∈ {none, 0.75, 0.85}` | **Solves the Pre vs. Post tradeoff directly!** In pilot data, `ATR>=0.25% & day_pos>=0.85` crushed Post fees (`45–60%`) but starved `Nov 16–23` Pre-Expiry mid-day runners (`+₹2.08M -> +₹1.26M`). Testing causal DTE-adaptive floors verifies whether one unified system wins **BOTH** regimes cleanly (`> +₹2.0M` Pre **AND** `> +₹1.8–2.1M` Post). |
| **`EXP-A6-CONTINUATION-SEQ`** | **Anti-Whipsaw & Early-Sequence Filter** | `EXP-A2` (`Tandem_Prod 2.5/0.25`) & `EXP-A4` (`Effort_Res`) | Exclude direction reversals (`is_flip == 0`), optionally cap repeat churn (`seq <= 2` vs `Cap3`), and require `elapsed_sec >= 25s` (filtering `15–25s` micro-RoV spikes) | Stage 1A proved FPs flip direction more often (`28.4%` vs `21.9%` in Effort_Res) and fire faster (`127s` vs `140s` med) with inflated `RoV`. Measures clean FP removal without cutting `25%` WR winners. |

---

### Track B — Solving the Timing Gap (`+626s–686s` Lag) & Recovering False Negatives (`1,217` Movers)
*Goal*: In Track A above, cutting FPs improved Delayed P&L massively, **but missed major movers (`FN-B` missed count) also jumped (`703 -> 814–1,103`)**. Track B explicitly recovers those missed and late movers *early* without re-admitting Track A's low-ATR junk.

| Exp Code | Plain-English Title | Exact Entry & Structural Change | Problem Addressed & Hypothesis |
|---|---|---|---|
| **`EXP-B1-POLE-UNLOCK`** | **Selective 5-Bar Recent-Pole Lock Override Under High Flow** | Remove `m.has_pole_in_last_n_bars(5)` & `bctx["recent_pole"]` suppression before `PURE` breakouts **ONLY IF** strict Precision Conditions pass (`flow_share >= 0.62`, `rVOL >= 2.5`, `ATR% >= 0.25%`, `CLV >= 0.60`, optional `day_pos >= 0.80`). | **Direct fix for the #1 False Negative leak found in Stage 1A!** Blocking `PURE` after a Flag pole rejected `3,013` setups carrying a **`36.4%` win rate (`1,097` wins)** and forced continuation waves to fire `~10 min` late. Releasing that lock *exclusively* under high tick-flow should pull `FN-B` mover latency earlier and boost `TP` count without hurting precision. |
| **`EXP-B2-HYBRID-TANDEM-FLOW`** | **Early Tandem Impulse Score + Signed Tick-Flow Confirmation** | Combine `Tandem_Prod` speed (`10s` dwell, `0.25%` 3-bar, `S_impulse >= 2.2/2.5`) **WITH** `Effort_Res` directional tick-flow filter (`flow_share >= 0.58`) + `rVOL >= 2.5` + `ATR% >= 0.25%` (+ `day_pos ∈ {none, 0.75}`). | Merges the **two winning ideas of Part 1**: `Tandem_Prod`'s `-94.2s` faster detection with `Effort_Res`'s institutional uptick/downtick purity (eliminating two-way chop spikes where `buy_vol ≈ sell_vol`). |
| **`EXP-B3-IGNITION-SUBBAR`** | **Fast Micro-Ignition Trigger on High-ATR Day-Extreme Breaks** | When a stock hits `day_pos >= 0.90` (`>= 90%` toward HOD or LOD), `rVOL >= 3.0`, `ATR% >= 0.30%`, and `flow_share >= 0.65`, allow `PURE` expansion check at `2`-bar (`~0.35%`) instead of waiting for `3`-bar trailing expansion. | Targets the `+626s` lag on runaway day-high/day-low breakouts that expand too fast for a 3-bar lookback + 15s wait. |

---

### Track C — Orthogonal Non-Momentum Specialists (Fixing Choppy Reversal Days like `Nov 23` & `Dec 02`)
*Goal*: Even `EXP-A2` / `Effort_Res` still rely on trend continuation. This track adds two orthogonal alpha sleeves testable on the same `16`-day parquet archive so portfolio equity remains uncorrelated on reversal days.

| Exp Code | Plain-English Title | Exact Setup & Window Rule | Problem Addressed & Hypothesis |
|---|---|---|---|
| **`EXP-C1-ORB-COIL`** | **Opening Range Compression Coil Breakout (`09:25–10:30` IST)** | Measure first `15m`–`20m` opening range (`OR_high - OR_low < 0.65 * Daily_ATR`) and fire when tick flow (`flow_share >= 0.62`, `rVOL >= 2.0`, `ATR% >= 0.25%`) breaks `OR_high` / `OR_low`. | Strengthens our #1 `AccuScore` morning window (`opening_thrust_convex_ATM`, `39%–45%` WR) with a structural compression filter before `09:45`. |
| **`EXP-C2-MIDDAY-VWAP-FADE`** | **Midday Climactic VWAP Exhaustion Fade (`11:30–13:30` IST)** | Fade over-extended midday thrusts (`|vwap_dist_atr| >= 2.5`, `rVOL >= 2.5`, anti-CLV rejection wick `<= 0.35` back inside candle) **counter-directionally** onto `ATM` / `ITM1` tracks when breadth shows non-trend chop. | Captures profit on days like `Dec 02` and `Nov 25` when continuation breakouts fade and reverse cleanly back to VWAP. |

---

### Track D — Full Downstream Matrix: Regressions × Live Greeks × `AccuScore` Track Selection
*Goal*: Ensure every Track A & Track B signal champion is evaluated across **all exit/scaling upgrades** and tested both on **all 23 tracks** and on an **Accuracy-Weighted Core Portfolio (`AccuScore` Top-6 / Top-8)**.

1. **Exit Parameterization (`5` modes per Stream — Baseline Fixed vs. Full vs. Selective Dynamic)**:
   - `FIXED`: Existing JSON track defaults (required baseline control on every new signal stream).
   - `REG_RIDGE`: Causal expanding walk-forward L2 linear expected-MFE / `1.5×` MAE / peak-time (`#1` 12d model previously).
   - `REG_HGBR`: Shallow gradient-boosted nonlinear regression + `q80` MAE (`#1` synergy with Assumed Delta & Live Gamma previously).
   - **`REG_SELECTIVE` (Hybrid Track-Specific Targeting)**: Apply dynamic regressed upper targets **only** on tracks where static targets miscalibrate (`volatility_expansion_ATM`, `structural_convexity_ATM`, `trend_pullback_ATM`, `opening_thrust_convex_ATM`), while leaving trailing/ratchet/decaying **runner tracks** (`*_runner*`, `fast_momentum_*`) **uncapped/native on targets** and using regressions + Greeks strictly for **`sl_pct` + `timeout_scale`**!
   - `REG_DYN_STALL`: Best selective/full regression + DTE-gated `600s` stall early-exit (inactive when `DTE <= 7`, active at `600s < +1.5%` when `DTE > 7` so dead Post-Expiry trades free capital fast!).
2. **Greeks / Option Scaling & Zero Double-Scaling Invariant (`5` modes)**:
   - *Clean Bypass Rule*: Whenever `scale_mode != G0_LINEAR`, set `option_convexity_scaling.enabled = False` cleanly **before** `BaseTrack.on_opportunity()` (and pass `target_pct_override` / `sl_pct_override` directly) so Risk Gate 3 (`bid <= stop_loss`) and entry calculations never mix residual `lin_conv` heuristics with Delta/Gamma targets.
   - `G0_LINEAR` (Linear convexity heuristic across `Nov 16–Dec 02`)
   - `G1_ASSUMED_DELTA` (Causal BS Assumed Delta across `Nov 16–Dec 02`)
   - `G2_ACTUAL_DELTA`, `G3_DELTA_GAMMA_BELOW`, `G4_DELTA_GAMMA_SYM` (Live Upstox Greeks contrast on `Nov 30–Dec 02` + any newly recorded December sessions).
3. **Portfolio Layer (`ALL_23_TRACKS` vs. `ACCUSCORE_CORE_8`)**:
   - Evaluate full `23`-track totals alongside a realistic fee-pruned **`AccuScore` Core 8** (`opening_thrust_convex_ATM`, `opening_thrust_convex_runner_ATM`, `structural_convexity_runner_ATM`, `structural_convexity_ATM`, `fast_momentum_ATM`, `fast_momentum_OTM`, `trend_pullback_runner_ATM`, `volatility_expansion_ratchet_runner_ATM`) to eliminate systematic `-₹50k to -₹154k` ITM/micro-chandelier fee bleed.

---

### Track E — Capital Compartmentalization (`₹50k / ₹100k / ₹150k / ₹200k / ₹250k` Budget Tiers)
*Goal*: Quantify **exactly why track rankings, trade selection, and drawdown sensitivity diverge below `₹150k`**—and identify which scoring filters & tracks win at small live capital (`₹50k` / `₹100k`) vs. full capital (`₹200k` / `₹250k`).

- **Capital Tiers Tested Explicitly Per Finalist (`5` tiers)**:
  - **`CAP_250K`** (`₹250,000` / track — unconstrained baseline ceiling; rare capital saturation)
  - **`CAP_200K`** (`₹200,000` / track — verify near-parity vs `250k`, detect first simultaneous-slot caps on big multi-signal days like `Dec 01` / `Dec 04`)
  - **`CAP_150K`** (`₹150,000` / track — spot initial contention where slow/stale trades start crowding out later breakouts)
  - **`CAP_100K`** (`₹100,000` / track — capital contention reshapes track order: expensive per-lot `ITM` contracts get blocked via `can_allocate()` more often while faster-turnover `ATM`/`OTM` tracks dominate!)
  - **`CAP_50K`** (`₹50,000` / track — high contention & variance test: measures whether tight Precision Filters like `TP_TRIPLE` / `ER_TRIPLE_30` + `REG_DYN_STALL` solve the `50k` drawdown spike by avoiding trapped capital in low-odds trades!)
- **New Tier-Specific Telemetry Logged**:
  - `ROIC %` (`Net PnL / Allocated Budget`)
  - `MaxDD % of Budget` (risk-adjusted return `Calmar = Net / MaxDD`)
  - `Capital Starvation %` (count & % of valid signals blocked solely by `can_allocate()` while holding open positions)
  - `Track Rank Re-Ordering Matrix` (`AccuScore` ranking across `50k -> 100k -> 150k -> 200k -> 250k`)

---

### Blind Control Stress Validation (`2026-12-03` & `2026-12-04`)
*Goal*: Validate out-of-sample generalization on the two extreme regime bookends recorded after the `Dec 02` research freeze without any parameter leakage (`fit <= Dec 02` strictly):
- **`2026-12-03` *(Severe Chop Stress Control — Delayed `-4×` Avg Loss Under Baseline)***: Tests downside defense (`MaxDD %`, `Delayed` survival, fee drag containment, and chop rejection).
- **`2026-12-04` *(Best Overall Trend Breakout Day Since Inception)***: Tests upside convexity capture (`Paper` & `Delayed` capture % vs Baseline `E10`, proving tighter precision & stall guards do not choke mega-trend participation!).
- Evaluate across **all `5` Capital Tiers (`₹50k–₹250k`)** and compare **`FIXED`**, **`REG_RIDGE`/`REG_HGBR`**, **`REG_SELECTIVE`**, and **`G4_DELTA_GAMMA_SYM`** live Greeks (available on both `Dec 03` & `Dec 04`).

---

## 4. Mandatory Evaluation Metrics & Promotion Criteria

Every experiment report produced under this manifest MUST publish **five standardized views** (no numbers-only dumps):
1. **Signal Confusion Matrix (`16`d Spot)**: Exact counts & percentages for **`TP_vol` (`Vol-Conf Wins`)**, **`FP_vol`**, **`TN_gained` (FPs eliminated vs. baseline/unpruned stream)**, **`FN_dropped` (wins lost)**, and **`Movers Caught / Missed / Timing Shift` (`1,217` `FN-B` movers)**.
2. **Regime Parity Check (`Post-Expiry` vs. `Pre-Expiry`)**: A configuration is **flagged** if it boosts Post-Expiry (`Nov 25–Dec 02`) at the cost of crushing Pre-Expiry (`Nov 16–23`), and promoted cleanly only if **both** stay strong (`>= 5/6` green days in both Paper and Delayed) or if the DTE-adaptive rule (`EXP-A5`) resolves the split cleanly.
3. **Delayed Survivability & Fee Drag**: `Delayed / Paper Retention %` (`target >= 70%`) and `Brokerage / Gross %` (`target <= 55%` Post-Expiry).
4. **Full 23-Track Matrix Ordered by `AccuScore`**: Every single report publishes all 23 tracks ranked by accuracy-weighted consistency (`Win Rate %`, `Profitable Wins`, `Green/6`, `Top1-Day%`, `Net/Trade`, `Delayed Retention`), explicitly contrasting `ALL_23` vs `ACCUSCORE_CORE_8`.
5. **Plain-English Qualitative Section**: For each experiment: *What Was Expected -> What Actually Happened -> Why It Helped or Hurt (Pre vs Post) -> Operational Verdict*.

---

## 5. Execution Staging Plan (Resource-Safe on 10 Cores / 16 GiB RAM)

1. **Stage 1 (No Tick Replay Needed — Instant Vectorized Analysis, `~1 min`)**:
   - Sweep **Track A (`EXP-A1..A6`)** + Track D (`G0_LINEAR`, `G1_ASSUMED_DELTA`, `REG_RIDGE`, `REG_HGBR`, `G2–G4` Live Greeks, `ALL_23` vs `ACCUSCORE_CORE_8`) directly off already-cached `day_<date>.pkl` & `part1b_all_signals.parquet` bundles (`max_workers <= 4`).
2. **Stage 2 (Structural Tick Replay Only for New Signal Rules, `~5–8 min`)**:
   - Build compact cache for **Track B (`EXP-B1..B3`)** & **Track C (`EXP-C1..C2`)** in single sequential day-by-day equity passes (`gc.collect()` per day, peak RAM `< 2.5 GiB`), audit their Spot Confusion Matrices (`TP / FP / FN / TN` & `1,217` Mover Earliness), then run full Pre/Post Track D simulations + regressions + Greeks contrast.
3. **Stage 3 (Consolidated Qualitative Reports -> `docs/live/`)**:
   - Publish results strictly under a dedicated subfolder `docs/live/precision_alpha_research/` + executive summary in `docs/live/` while storing raw JSON/Parquet outputs strictly under `data/experiments/precision_alpha_research/`.
