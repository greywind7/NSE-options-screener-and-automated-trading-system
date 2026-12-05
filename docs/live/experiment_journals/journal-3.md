# Experiment Journal 3 — Pricing-Driven Dynamic `ATR_min`, Ratchet Fix & Full A–Z `Dec 16` Two-Stage Test (`2026-12-05+`)

> **Status**: **ACTIVE / PRE-RUN PLAN** *(Part A runs selectively right now; Part B runs A–Z across everything once `Dec 16+` data arrives — do NOT archive until complete)*  
> **Specs**: [`EXPERIMENT_MANIFEST_ATR_DYNAMIC_GREEKS.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/EXPERIMENT_MANIFEST_ATR_DYNAMIC_GREEKS.md) *(Now)* & [`FUTURE_PLAN_DYNAMIC_SCORING_DEC16.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/FUTURE_PLAN_DYNAMIC_SCORING_DEC16.md) *(Dec 16 Full Cycle)*  
> **Previous**: [`journal-2.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/experiment_journals/journal-2.md) | **Terms Explained**: [`README.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/experiment_journals/README.md)

---

## 1. Why We Are Running This Experiment (No Math PhD Required)

Cycle 2 taught us three super clear lessons that naturally lead straight here:

1. **Stop Guessing Volatility Floors (`0.18%` vs `0.25%`)**:
   - Imagine buying a ₹10 option vs a ₹35 option on the same ₹1,000 stock. If it costs roughly `3.25%` of the option price to cover spread + NSE taxes + safe margin, how much does the *stock* have to move just for your option to clear costs?
   - When the option costs **₹38 (`28 DTE`, Post-Expiry)**, `Delta ≈ 0.50` means the stock must jump **~`0.25%`** for the option to gain `3.25%` (`₹1.25`).
   - When the option costs only **₹14 (`3 DTE`, Pre-Expiry)**, a tiny **`0.10%–0.16%`** stock move (plus fast expiry Gamma!) already moves that cheap option by `3.25%`!
   - Instead of us guessing static cutoff numbers, **the option's own price, Delta, and Live Gamma automatically calculate the exact `ATR_min` floor needed per stock, per day — and we will test it head-to-head against our earlier fixed `0.25%` (`EXP-A2` / `B1`) and baseline `E10`!**
2. **Fix the Unintended Ratchet Compression Bug Before Judging Regression**:
   - In Cycle 2, slow 28-DTE options accidentally shrank a `+2.5%` trailing ratchet step down to **`+1.125%`** (narrower than the bid-ask spread itself!) and closed `ratchet_level = 1` trades early on timeouts. Fixing that gives us an honest answer on whether regressions help runner/ratchet tracks universally.
3. **Full A–Z Reality Check (`Dec 16`+)**:
   - Right now we only have `~14` option days and `5` days of recorded live Greeks (none near expiry yet!). Once we have `~30` days (`15+` unseen blind days in Dec including low-DTE live Greeks), we re-run **EVERY** experiment (both winners AND rejected ideas!) in two overlapping checks so nothing hides behind lucky sample size.

---

## 2. Detailed Checklist & What We Expect to Achieve

### Part A — Immediate Selective Experiment (Manifest 2: **COMPLETED!**)
- [x] **Check 1: Empirical Break-Even Audit on `5` Live Greeks Days (`Nov 30 – Dec 04`)** — *Passed (`50.8%` high-leverage win rate below `0.25%` ATR vs `44.1%` low-leverage; `54.7%` vs `37.9%` on `Dec 03`!).*
- [x] **Check 2: Leverage (`gamma = 0`) Historical Back-Test + Derived vs. Fixed `0.25%` (`14` Days, including Apples-to-Apples `G0_LINEAR` `task-6233`)** — *Passed! Note honest audit fix: our first Manifest 2 run accidentally used `opt_scale=False` on `M2 FIXED`, so we re-ran true **`G0_LINEAR` (`opt_scale=True`)** cleanly. Under true `G0_LINEAR`, `DYN_ATR_TIGHT` STILL beat fixed `0.25%` / no-ATR across ALL 3 families (`ER`: `+₹3.96M` `14/14` green `0.0%` DD vs `+₹3.64M`; `TP`: `+₹3.42M` vs `+₹3.33M`; `B1`: `+₹4.22M` `0.3%` DD vs `+₹4.09M`).*
- [x] **Check 3: Spread-Safe Ratchet Calibration (`SL_ONLY` vs `SL_ONLY_G0` vs `SPREAD_SAFE_RATCHET`)** — *Important distinction uncovered: pure **`SL_ONLY_G0`** (`G0_LINEAR` + ML `q80` SL) trailed plain `FIXED_G0` (`+₹4.17M` vs `+₹4.22M`), whereas **`M2_B1_DYN_ATR_TIGHT__SL_ONLY`** (`+₹4,431,528`, `14/14` green Delayed, `0.0%` DD, `Core-8: +₹1,540,065`) won by keeping native unscaled targets on ratchet tracks, converting ML spot-MAE via live Delta/Gamma (`dp_sl/ask`), clamping Delta-leverage ratchets to `[0.85, 1.40]`, and applying `600s` Post stall (`SPREAD_SAFE_RATCHET` widened ratchets `1.4–1.6×` and lost `-₹260k` on `Dec 04`).*
- [x] **Check 4: True Overnight Daily Retrain (`fit <= Dec 03`) on `Dec 04`** — *Verified smooth (`B2 SAFE_RATCHET +₹31.9k`, `B1 -₹25.5k`, `A1 -₹1.3k`); `ER_DYN_ATR + SL_ONLY` printed `+₹873.5k P / +₹808.3k D` on `Dec 04`.*

---

### Part B — Full-Month `Dec 16+` A–Z Verification (`Two-Stage Overlapping Suite`)
- [ ] **Stage A — Strict `~15`-Day Blind Test (`Dec 03 – Dec 19+`) Across EVERYTHING A–Z (Kept AND Rejected)**
  - *What we test*: Keep Cycle 1 & Cycle 2 signal definitions locked `<= Dec 02`, refit regressions daily (`fit < today`), and replay **all `13` Cycle-1 + all `18` Cycle-2 + Manifest 2 `DYN-ATR` + `G0–G4` Live Greeks + `₹50k–₹250k` Budgets** (including rejected experiments like `H0`, `VWAP_ALIGN`, `AVWAP`, `FLAG_EARLY`, `DATA_TUNED`, `C1 ORB-Coil`, `C2 Midday-Fade`).
  - *What we expect*: Confirm **(1)** promoted winners (`B1`, `B1b`, `A1`, `A5b`, `DYN_STALL`) still hold over another fresh 15 days + December low-DTE expiry, **(2)** rejected ideas were genuinely right to fail (not victims of small sample size), and **(3)** whether Live Gamma (`G2–G4`) finally unlocks huge gains once `<= 7 DTE` Greeks are recorded.

- [ ] **Stage B — Full `~30`-Day Continuous End-to-End Test (`Nov 16 – Dec 19+`) & Multi-Lot Budget Frontier**
  - *What we test*: Re-run the complete A–Z suite across all `30` days continuously (comparing **7-day rolling** vs **30-day expanding** regressions), and optimize the best `1`-lot capital cap (`₹50k–₹250k`) $\to$ scale that exact winning concurrency cap to `2–3` lots on larger budgets.
  - *What we expect*: Confirm Stage A blind findings hold seamlessly inside the full 30-day curve and see if trading `2–3` lots inside a focused high-ROIC envelope outperforms noisy `1`-lot trading across 23 tracks.

---

## 3. Manifest 2 Results Summary (Part A — Complete!)
Full plain-English breakdown + `23`-track `AccuScore` matrix published in **[`part5_manifest2_dyn_atr_and_sl_only.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/precision_alpha_research/part5_manifest2_dyn_atr_and_sl_only.md)**:
1. **Option-Derived `ATR_min` (`DYN_ATR_TIGHT`) Beat Static Floors Under True `G0_LINEAR`**: Clean apples-to-apples (`opt_scale=True`) winner across `ER` (`+₹3.96M` `14/14` green, `0.0%` DD), `TP` (`+₹3.42M`), and `B1` (`+₹4.22M`, `0.3%` DD, `+₹942k` on `Dec 04`).
2. **`SL_ONLY` vs `SL_ONLY_G0` Clarification & Overfitting Check**: Plain `G0_LINEAR` + ML SL (`SL_ONLY_G0`) did NOT beat `FIXED_G0` (`+₹4.17M` vs `+₹4.22M`). Only **`SL_ONLY`** (Delta/Gamma SL + `[0.85, 1.40]` Delta-leverage ratchets + native targets on ratchet tracks) hit **`+₹4,431,528` (`14/14` green Delayed, `Core-8 +₹1.54M`)** — and because this exact recipe was tuned on the 14 days, both `DYN_ATR_TIGHT FIXED_G0` and `SL_ONLY` MUST pass completely unseen **`Dec 05–19`** testing before promotion!

*(Part B — `Dec 16` Full A–Z `15`d Blind + `30`d Unified Suite — remains open and scheduled!)*

---

## 4. Linked Manifests & Previous Journals
- Immediate Queue (Manifest 2): [`EXPERIMENT_MANIFEST_ATR_DYNAMIC_GREEKS.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/EXPERIMENT_MANIFEST_ATR_DYNAMIC_GREEKS.md)
- Full-Month A–Z Blueprint: [`FUTURE_PLAN_DYNAMIC_SCORING_DEC16.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/FUTURE_PLAN_DYNAMIC_SCORING_DEC16.md)
- Prior Cycles: [`journal-2.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/experiment_journals/journal-2.md) | [`journal-1.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/experiment_journals/journal-1.md) | [`README.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/experiment_journals/README.md)
