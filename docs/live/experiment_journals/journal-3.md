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

### Part A — Immediate Selective Experiment (Manifest 2: Queued Now)
- [ ] **Check 1: Empirical Break-Even Audit on `5` Live Greeks Days (`Nov 30 – Dec 04`)**
  - *What we test*: Compare actual `(spot ATR%, option price/spot, spread%, live Delta, live Gamma, Theta)` against real trade wins/profits across `Nov 30–Dec 02` (fit) and `Dec 03` Chop + `Dec 04` Mega-Trend (blind check), AND compare directly against **fixed `0.25%` (`EXP-A2`, `EXP-B1`)**, **`EXP-A1-ER-RV25` (`no ATR gate`)**, and **`E10`**.
  - *What we expect*: Derived `ATR_min` matches or beats fixed `0.25%` on `Dec 03` Chop *while keeping `Dec 04` Mega-Trend gains high* (avoiding `EXP-A2`'s `Dec 04` lag).

- [ ] **Check 2: Back-Apply Clean Leverage Formula (`gamma = 0`) Across Historical `Nov 16 – Nov 27` (`Pre` & Early `Post`)**
  - *What we test*: Since `Nov 16–23` Pre-Expiry didn't record live Greeks (and synthetic BS Gamma near expiry is too noisy), compute `ATR_min` safely using only **Option Leverage (`Spot × Estimated_Delta / Option_Ask`, `gamma = 0`)**. Compare head-to-head against our previous fixed `0.25%` (`EXP-A2`), fixed `rVOL 2.5` (`EXP-A1`), and calendar switch (`EXP-A5b`) over all `14` days.
  - *What we expect*: Because Pre-Expiry option prices (`~1.4%` of spot) are `~2.7×` cheaper than Post-Expiry (`~3.8%`), leverage alone automatically drops `ATR_min` into `~0.11–0.16%` in Pre-Expiry and holds `~0.25%` in Post-Expiry — winning **both** regimes with zero hardcoded calendar rules!

- [ ] **Check 3: Spread-Safe Ratchet Calibration (`EXP-M2-SL-ONLY`, `EXP-M2-SPREAD-SAFE-RATCHET`, `EXP-M2-RATCHET-TARGET-OPT`)**
  - *What we test*: Keep ratchet breakeven (`>= 2×spread + 1.5%`) and ratchet steps (`>= 1.25×spread + 1.0%`) safely wider than live bid-ask spreads, keep non-runner ratchet upper ceilings open, and protect `ratchet_level >= 1` from aggressive timeouts.
  - *What we expect*: Cleanly see whether fixed-spread-bug regression beats `FIXED` on clean feeds (`EXP-B2`, `EXP-A1`, `EXP-A2`), OR prove that simply using **`FIXED targets + ML Stop-Loss + 600s Stall Exit`** is best.

- [ ] **Check 4: True Overnight Daily Retrain (`fit <= Dec 03`) on `Dec 04`**
  - *What we test*: Re-run `Dec 04` with `Dec 03` included in regression training (`fit < today`, just like a live overnight bot) side-by-side against the `Dec 02`-frozen `Dec 04` run.
  - *What we expect*: Measure directly whether absorbing choppy `Dec 03` overnight improves or tightens next-day `Dec 04` trade sizing.

---

### Part B — Full-Month `Dec 16+` A–Z Verification (`Two-Stage Overlapping Suite`)
- [ ] **Stage A — Strict `~15`-Day Blind Test (`Dec 03 – Dec 19+`) Across EVERYTHING A–Z (Kept AND Rejected)**
  - *What we test*: Keep Cycle 1 & Cycle 2 signal definitions locked `<= Dec 02`, refit regressions daily (`fit < today`), and replay **all `13` Cycle-1 + all `18` Cycle-2 + Manifest 2 `DYN-ATR` + `G0–G4` Live Greeks + `₹50k–₹250k` Budgets** (including rejected experiments like `H0`, `VWAP_ALIGN`, `AVWAP`, `FLAG_EARLY`, `DATA_TUNED`, `C1 ORB-Coil`, `C2 Midday-Fade`).
  - *What we expect*: Confirm **(1)** promoted winners (`B1`, `B1b`, `A1`, `A5b`, `DYN_STALL`) still hold over another fresh 15 days + December low-DTE expiry, **(2)** rejected ideas were genuinely right to fail (not victims of small sample size), and **(3)** whether Live Gamma (`G2–G4`) finally unlocks huge gains once `<= 7 DTE` Greeks are recorded.

- [ ] **Stage B — Full `~30`-Day Continuous End-to-End Test (`Nov 16 – Dec 19+`) & Multi-Lot Budget Frontier**
  - *What we test*: Re-run the complete A–Z suite across all `30` days continuously (comparing **7-day rolling** vs **30-day expanding** regressions), and optimize the best `1`-lot capital cap (`₹50k–₹250k`) $\to$ scale that exact winning concurrency cap to `2–3` lots on larger budgets.
  - *What we expect*: Confirm Stage A blind findings hold seamlessly inside the full 30-day curve and see if trading `2–3` lots inside a focused high-ROIC envelope outperforms noisy `1`-lot trading across 23 tracks.

---

## 3. Observed Results & Outcomes
> *(To be completed immediately after running Manifest 2 — and updated again after the Dec 16 Full A–Z run.)*

---

## 4. Linked Manifests & Previous Journals
- Immediate Queue (Manifest 2): [`EXPERIMENT_MANIFEST_ATR_DYNAMIC_GREEKS.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/EXPERIMENT_MANIFEST_ATR_DYNAMIC_GREEKS.md)
- Full-Month A–Z Blueprint: [`FUTURE_PLAN_DYNAMIC_SCORING_DEC16.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/FUTURE_PLAN_DYNAMIC_SCORING_DEC16.md)
- Prior Cycles: [`journal-2.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/experiment_journals/journal-2.md) | [`journal-1.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/experiment_journals/journal-1.md) | [`README.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/experiment_journals/README.md)
