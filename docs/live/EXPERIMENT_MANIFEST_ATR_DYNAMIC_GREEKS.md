# Experiment Manifest 2: Dynamic Greeks-Driven `ATR_min`, Ratchet-Step Calibration & `5`-Day Live Greeks Empirical Audit (`2026-12-05`)

> **Status**: **DESIGNED & READY FOR EXECUTION (Queued Post Part 2–4 Review)**  
> **Builds Directly On**:
> - Cycle 2 Precision & Selective Regression Research: [`PRECISION_AND_TIMING_SUMMARY.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/PRECISION_AND_TIMING_SUMMARY.md) & [`EXPERIMENT_MANIFEST_PRECISION_AND_TIMING.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/EXPERIMENT_MANIFEST_PRECISION_AND_TIMING.md)
> - Cycle 3 Full-Month Roadmap: [`FUTURE_PLAN_DYNAMIC_SCORING_DEC16.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/FUTURE_PLAN_DYNAMIC_SCORING_DEC16.md)
> - Codebase Execution Engine: [`sim_engine_precision.py`](file:///Users/yorha/Documents/Trading%20Stuff/scripts/research_precision_timing/sim_engine_precision.py) (`DATA_OUT_DIR`: `data/experiments/atr_dynamic_greeks/`)

---

## 1. Why Experiment Manifest 2 Exists (Plain-English Summary + Three Open Gaps)

> **Plain-English Version**: Why guess `0.18%` vs `0.25%` volatility cutoffs when the option's actual rupee price already tells us how fast it moves? Right after expiry (expensive `₹38` option), a stock needs to jump ~`0.25%` just to clear spread and NSE taxes; near expiry (cheap `₹14` option), a `0.11%–0.16%` move is enough. We also spotted an accidental code bug shrinking slow `28-DTE` ratchet steps to `+1.125%` (narrower than the bid-ask spread!). So this focused run fixes both cleanly and tests them head-to-head against our earlier fixed `0.25%` results.

1. **Gap 1 — Replacing Guessed Static `ATR%` Floors With Option-Pricing Break-Even Scaling**:
   Static `ATR >= 0.25%` crushed Post-Expiry fee churn (`28 DTE`), yet removed `~₹575k` across `21/23` tracks in Pre-Expiry (`<= 7 DTE`). Rather than guessing step constants (`0.18%` vs `0.25%`), we solve directly for the minimum equity volatility $\text{ATR}_{\min}$ required for an option contract with live price $C$, spot $S$, and Greeks $(\Delta, \Gamma, \theta)$ to clear spread + statutory taxes + safety buffer ($H_{\text{eff}}$).
2. **Gap 2 — Fixing Why Ratchet/Runner Tracks Lost Alpha Under Naive `REG_RIDGE` / `REG_HGBR` / `lev_ratio` Scaling**:
   Code inspection of [`sim_engine_precision.py`](file:///Users/yorha/Documents/Trading%20Stuff/scripts/research_precision_timing/sim_engine_precision.py) and [`volatility_expansion_ratchet.py`](file:///Users/yorha/Documents/Trading%20Stuff/common/tracks/volatility_expansion_ratchet.py) revealed **three distinct structural mismatches** vs. your design goal:
   - *Ratchet thresholds were never regressed*: `breakeven_trigger_pct` and `trailing_step_pct` were multiplied mechanically by `eff_conv` (`lin_conv * scale_t` in `G0`, or `lev_ratio = (delta*S/C) / 33.3` clamped to `0.45` in `G1–G4`). On slow `28 DTE` options (`lev_ratio ≈ 0.45`), a `2.5%` ratchet step compressed down to **`1.125%`** — *smaller than the option's own `1.2%–1.5%` bid-ask spread*, causing instant `SL_HIT` whip-outs!
   - *Non-runner ratchet tracks still got hard-capped*: Tracks like `volatility_expansion_ratchet_ATM` and `adaptive_regime_ratchet_ATM` had `disable_target = False`, so `REG_HGBR` replaced their high `+25%` ceiling with lower expected targets, clipping multi-step ratchet trails early (`EXP-B1` fell `-₹21k` before `REG_SELECTIVE` restored native targets!).
   - *Aggressive `DYN_REGRESSED_TIMEOUT`*: Closed trades early even when `ratchet_level == 1` if `prof_pct < 2.5%`.
3. **Gap 3 — Testing First on the `5` Existing Live-Greeks Days (`Nov 30 – Dec 04`), Then Re-Applying Back Across All `14+` Historical Days**:
   We already have tick-aligned Upstox Live Option Greeks across **`Nov 30`, `Dec 01`, `Dec 02` (Main Post)** and **`Dec 03` (Chop) + `Dec 04` (Mega-Trend)** — `5` full sessions covering both stagnation and explosive breakouts — followed by back-testing over `Nov 16 – Nov 27` (`Pre` & `Post`) using clean **Option Leverage $\Omega = \frac{S|\Delta_{\text{BS}}|}{C_{\text{ask}}}$ (`gamma = 0`, zero noisy synthetic `1-DTE` gamma!)** + live `(C_ask, spread_pct)`.

---

## 2. Exact Mathematical Specifications Tested

### A. Leverage + Gamma Break-Even `ATR_min` Model (`DYN-ATR-GREEKS`)
Given a target option return hurdle $H_{\text{eff}} = H_{\text{cost}}(\text{spread\_pct} + 0.0024) + H_{\text{margin}} + |\theta_{\text{hold}}| / C$ and nominal spot move multiplier $m$ ($\Delta S / S = m \cdot \text{ATR}_{\%}$):

$$\Omega = \frac{S \cdot |\Delta|}{C}, \qquad \Lambda_\Gamma = \frac{S^2 \cdot \Gamma}{C}, \qquad \text{ATR}_{\min} = \frac{-\Omega + \sqrt{\Omega^2 + 2 \Lambda_\Gamma H_{\text{eff}}}}{m \cdot \Lambda_\Gamma}$$

1. **Stage 2A (Pure Empirical Calibration Audit on `Nov 30 – Dec 04`, ZERO Trade Optimization First)**:
   - Measure actual spot `ATR%`, option `C/S`, `spread%`, `|delta|`, `gamma`, `theta`, vs. realized **Option MFE / Net > 0** across all alerts on the `5` Live Greeks days.
   - Verify whether higher $\Omega$ & higher $\Lambda_\Gamma$ empirically lower break-even `ATR%` and fit $(m, H_{\text{opt}})$ vs simple static `0.25%` (`EXP-A2` / `B1`) and `rVOL >= 2.5` (`EXP-A1`).
   - **Causal Daily Walk-Forward Discipline (`fit < d`, Including `Dec 03` for `Dec 04`)**: Structural rules/hyperparameters (`m, H_opt`, model architecture) stay fixed at `<= Dec 02` (zero hyperparameter peeking), **while regression/calibration weights refit overnight strictly on `date < d`** — meaning **`Dec 03` uses `<= Dec 02`**, and **`Dec 04` includes `Dec 03`** (mirroring live daily overnight retraining), alongside a direct side-by-side comparison vs. the `<= Dec 02` frozen model on `Dec 04` to measure how immediately absorbing a choppy shock day impacts next-day trend sizing!
2. **Stage 2B (Historical Back-Application on `Nov 16 – Nov 27` — Clean Leverage $\Omega$ Only, No Noisy Synthetic Gamma)**:
   - Because Upstox Live Greeks were only recorded starting `Nov 30`, **we do NOT synthesize unstable Black-Scholes $\Gamma_{\text{BS}}$ on `1–2 DTE` Pre-Expiry options** (where $\Gamma \propto 1/\sqrt{T}$ magnifies tiny mid-quote noise). Instead, Stage 2B uses exact causal **Option Leverage $\Omega = \frac{S|\Delta_{\text{BS}}|}{C_{\text{ask}}}$ with $\gamma = 0$** (`G1_ASSUMED_DELTA` + live option quote `C_ask/S` & `spread_pct`): because market premium `C_ask / S` falls from `~3.8%` (`28 DTE`) down to `~1.2%–1.5%` (`2–5 DTE`), **`Omega` alone already scales automatically from `~13x` to `~35x`**, dropping `ATR_min = H_eff / (m * Omega)` cleanly from `~0.25%` to `~0.11%–0.16%` without needing unreliable synthetic gamma! Exact live $(\Delta, \Gamma, \theta)$ testing runs strictly on `Nov 30–Dec 04` (`5` days) and all new `Dec 05–16` sessions (including December's own low-DTE week).

### B. Spread-Safe Dynamic Ratchet & Runner Calibration (`REG_RATCHET_GREEKS`)
Tests three clean upgrades fixing why ratchet/runner tracks suffered under naive `REG_RIDGE` / `G1–G4` (`lev_ratio`):
1. **`EXP-M2-SL-ONLY`**: Replace arbitrary `target_pct` ONLY on non-ratchet fixed-TP tracks; let ML MAE (`q80`) + Live Greeks set **Stop-Loss (`sl_pct`)** cleanly across all 23 tracks; keep all ratchet triggers & steps un-shrunk above spread.
2. **`EXP-M2-SPREAD-SAFE-RATCHET`**: Scale `breakeven_trigger_pct` and `trailing_step_pct` using regressed option MFE & live Greeks $(\Omega, \Lambda_\Gamma)$, **strictly floored above live option bid-ask spread + fee hurdle**:
   $$\text{eff\_be} = \max\left(2.0 \cdot \text{spread\_pct} + 0.015,\; \text{reg\_be}\right), \qquad \text{eff\_step} = \max\left(1.25 \cdot \text{spread\_pct} + 0.010,\; \text{reg\_step}\right)$$
   Prevents `28 DTE` ratchet steps from collapsing to `1.1%` inside `1.4%` bid-ask spreads!
3. **`EXP-M2-RATCHET-TARGET-OPT`**: Predict both `q50_mfe_opt` (Ratchet Tier 1 / Breakeven activation point) and `q80_mfe_opt` (Uncapped Runner Step / Scaled Target) per trade rather than scaling a single static multiplier blindly.

---

## 3. Evaluation Standards (`Dec 05+` -> Merged Into `Dec 16` Full-Month Suite)
1. **Live-Greeks `5`-Day Split & Direct Comparison vs. Fixed `0.25%`**: Benchmark the derived `ATR_min` **directly head-to-head against our earlier fixed `0.25%` floor (`EXP-A2-TP-RV25-ATR25`, `EXP-B1-POLE-UNLOCK`), `EXP-A1-ER-RV25` (`no ATR gate`), and `EXP-A0-E10`** — reporting `Nov 30 – Dec 02` (fit/diagnostic) separately from **untouched `Dec 03` Chop & `Dec 04` Trend**.
2. **Historical `14`-Day Split**: Report `Pre 6d (Nov 16–23)` vs. `Post 6d (Nov 25–Dec 02)` vs. `Blind 2d (Dec 03–04)` across `ALL_23` vs `ACCUSCORE_CORE_8`, Paper vs Delayed (`200–500ms`), Fee Drag%, and `₹50k–₹250k` budget tiers.
3. **Full `23`-Track `AccuScore` Matrix & Outlier Audit**: Verify `Top1-Day%`, `Top2-Day%`, median daily Delayed net, `#/14` green days, and Ex-Top2 Delayed PnL so improvements come from repeatable structural capture rather than single-trade variance.
