# Experiment Journals & Plain-English Field Guide (`docs/live/experiment_journals/`)

> **Why these journals exist**: Quant numbers without context turn into alphabet soup fast. Every journal below tells the **whole story from scratch in plain English** — what problem we saw in live/simulated trading, why we tested an idea, what every term actually means, what we expected, what really happened (wins *and* mistakes), and what comes next.

---

## Journal Index

| Journal | Stage | Status | What It Covers in Plain English |
|---|---|---|---|
| **[`journal-1.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/experiment_journals/journal-1.md)** | Cycle 1 (`2026-12-04`) | **Done (Archived)** | Why our baseline (`E10`) bled money in fees after monthly expiry; what actually happened on stock ticks (`16` days); testing flow & volume-price scoring; first attempt at dynamic exit targets & Live Greeks. |
| **[`journal-2.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/experiment_journals/journal-2.md)** | Cycle 2 (`2026-12-04 – 2026-12-05`) | **Done (Active Live)** | Pruning dead trades (`rVOL`, `ATR%`), unlocking continuation trends early (`recent_pole`), protecting runner tracks while stopping dead trades at `10` min, small-vs-large accounts (`₹50k–₹250k`), and the surprise from untouched `Dec 03–04` blind stress testing. |
| **[`journal-3.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/experiment_journals/journal-3.md)** | Cycle 3 (`2026-12-05` + `Dec 16`) | **Queued / Open** | **Right Now**: Letting option price & Greeks automatically set the volatility floor (instead of guessing `0.25%`) and fixing our ratchet bug, then comparing head-to-head against our fixed `0.25%` rules.<br>**At `Dec 16`**: Testing **everything** (kept AND failed ideas) over `15` blind days + all `30` days. |

---

## Plain-English Glossary (Zero Quant Knowledge Assumed)

### 1. How We Measure Trades & Signals
- **Spot / Equity vs. Option**: "Spot" is the underlying stock (like Reliance or Tata Steel). "Option" is the Call (`CE`) or Put (`PE`) contract our execution engine actually buys. A signal can look good on the stock chart and *still* lose money on the option if the option is too expensive or spreads/taxes eat the gain.
- **Paper vs. Delayed (`200–500ms`)**:
  - **Paper** buys the option at the exact instant the alert fires (best-case speed).
  - **Delayed** waits `200ms–500ms` (realistic real-world order travel time). Because options reprice quickly during a spike, Delayed fills at a slightly worse price and must earn enough extra move to cover slippage.
- **Pre-Expiry (`<= 7 DTE`, `Nov 16–23`) vs. Post-Expiry (`> 7 DTE`, `Nov 25–Dec 02`)**:
  - **DTE** = Days To Expiry (days left before the monthly option expires).
  - **Pre-Expiry** contracts are cheap (`~1.4%` of stock price) and jump fast when the stock moves, so making money is much easier (`~38%` win rate).
  - **Post-Expiry** (`25–30 DTE` fresh monthly contracts) are pricey (`~3.8%` of stock price) and move much more slowly per `1%` stock move, while NSE's fixed `0.23%` sell-side STT/exchange tax + `₹40`/trade flat fee still bites full force (`~79%` of gross profit wiped out on baseline!).
- **Fee Drag % (`Brokerage / Gross %`)**: How much of your winning trade profits goes to NSE taxes + brokerage. At `80%` fee drag, if your trades make ₹1,00,000 before costs, you only keep ₹20,000! Getting this down to `45%–55%` is huge.
- **Signal Confusion Terms (`TP`, `FP`, `FN`, `Vol-Conf Win`, `INV15`)**:
  - **True Positive (`TP` / `Vol-Conf Win`)**: An alert where the stock actually pushed up/down meaningfully (`>= +0.5%` OR `>= 1.5×` its normal 5-minute range) *with real follow-through volume* over the next 30 minutes.
  - **False Positive (`FP`)**: A fake alarm — an alert fired, we paid spread and fees, and the stock fizzled or reversed.
  - **False Negative (`FN`)**: A real `>= 1.0%` big stock move happened on NSE that our scanner *missed* or noticed too late.
  - **`INV15%` (15-Minute Invalidation)**: % of signals where the stock immediately snapped the *opposite* way within 15 minutes (classic chop trap).

### 2. What the Stock Filter Knobs Mean
- **`rVOL` (Relative Volume)**: How busy a stock is right now compared to its normal volume at that same time of day (`rVOL = 2.5` means **2.5× normal volume**).
- **`RoV` (Rate of Volume)**: How fast shares are trading *inside the current candle* per second (can spike artificially during the first 10 seconds of a bar!).
- **`ATR%` (Average True Range % of Stock Price)**: How jumpy a stock normally is in a 5-minute candle (`ATR% = 0.25%` means a normal 5m candle moves `0.25%` in price; `< 0.20%` means a slow, sleepy stock that barely moves enough to pay option fees).
- **`CLV` (Close Location Value, `0` to `1`)**: Where the current candle price sits relative to its high and low (`1.0` = right at the high for a bull bar, zero upper rejection wick).
- **`day_pos` (`0` to `1`)**: Where the stock sits inside today's entire high-to-low price range (`0.85` = inside the top 15% of today's highs for a bull move, or bottom 15% for a bear move — meaning it's actually breaking out of the day's range, not chopping around midday VWAP).
- **`flow_share` / "Signed Volume" (Lee-Ready Tick Rule)**: Our recorded stock ticks don't label whether a buyer or seller initiated the trade, so on every price tick we check: did price tick **up** from the last trade (`buy` volume) or tick **down** (`sell` volume)? `flow_share >= 0.60` simply means at least **60% of the shares trading right now happened on upticks** (real one-sided buying pressure, not buyers and sellers cancelling each other out in chop).
- **`recent_pole` Lock**: After a big fast run ("pole") + pause ("flag"), baseline `E10` intentionally locked out `PURE` breakout signals on that stock for 5 candles (`25` minutes) to avoid chasing — accidentally blocking second-wave breakouts!
- **`ORB Coil`**: Opening Range Breakout from a compressed ("coiled") quiet first `15–20` minutes (`09:30–10:30`).
- **`Midday Fade`**: Betting against an extreme morning/midday move (`11:30–13:30`) hoping it snaps back to average price (**VWAP** — Volume-Weighted Average Price).

### 3. What the Exit, Regression & Greeks Knobs Mean
- **Fixed Tracks vs. Runner (`*_runner`) vs. Ratchet Tracks**:
  - **Fixed Target Track**: Exits automatically at a fixed profit % (e.g., `+25%`) or fixed Stop-Loss (`-8%`).
  - **`*_runner` Track**: Turns OFF the upper profit ceiling so big winners keep running until a trailing stop hits or movement stalls for 10 minutes (`600s`).
  - **Ratchet Track**: As profit grows, steps the Stop-Loss up like a one-way gear (`+5%` profit $\to$ move SL to breakeven; every extra `+2.5%` profit $\to$ lock in another `+2.5%`).
- **Walk-Forward Regressions (`REG_RIDGE` and `REG_HGBR`) — In Plain Words**:
  - Instead of hardcoding one fixed target/stop-loss for every stock, we train a math model strictly on **past days (`< today`, never peeking at today or future days!)** using features like `rVOL`, `ATR%`, `day_pos` to ask: *"Based on similar setups in past days, how far does this move usually run, how bad does a winning trade pull back (`q80` MAE), and how fast does it peak?"*
  - **`REG_RIDGE`**: A simple straight-line formula predicting average expectation (tends to predict middle-of-the-road numbers).
  - **`REG_HGBR`**: A smart decision-tree model that handles non-linear combinations (e.g., high `ATR` + high `rVOL` at `09:45` behaves differently than at `14:00`) and predicts an 80th-percentile Stop-Loss (`q80` = tight enough to cut losers, wide enough so ~80% of real winners survive normal wiggles).
  - **`REG_SELECTIVE`**: Our fix after noticing ML target predictions clipped big `*_runner` winners — lets ML tighten Stop-Losses and timeouts, while keeping runner/ratchet upside limits open!
  - **`REG_DYN_STALL` (`600s` Post-Expiry Stall Cutoff)**: Only active when `DTE > 7`. If a trade has been open `10` minutes (`600s`), hasn't even touched `+1.5%` peak profit, and hasn't hit any ratchet lock, close it early instead of letting slow theta decay and chop bleed it out.
- **Option Greeks (`G0` through `G4`)**:
  - **`Delta`**: If the stock moves ₹1, how many rupees does the option move? (e.g. `Delta = 0.50` means ₹1 stock move $\approx$ ₹0.50 option move).
  - **`Gamma`**: How fast `Delta` speeds up *while the stock is moving*. Tiny when an expiry is 28 days away; huge in the final 2–5 days before expiry (making options explode upward faster!).
  - **`Theta`**: How much value an option loses just from time passing while you sit in the trade.
  - **`G0` Linear vs. `G1` Assumed Delta vs. `G2/G3/G4` Live Greeks**: `G0` uses a simple price ratio; `G1` estimates `Delta` from Black-Scholes math using the option's price (useful before `Nov 30` when live Greeks weren't recorded); `G2/G3/G4` read actual live exchange `Delta` and `Gamma` recorded from Upstox starting `Nov 30`.
- **Budget Starvation % & `ROIC%`**:
  - Under a **1-lot minimum**, one ATM trade might lock `₹25k–₹40k` of capital. On a `₹50k` or `₹100k` track budget, opening 2 early trades leaves **no cash left** for the 3rd breakout — **`Starvation %`** is the share of valid signals skipped because the track ran out of margin.
  - **`ROIC%`**: Return on Invested Budget (`Net Profit / Track Budget`).
- **`AccuScore` & `Core-8`**:
  - A consistency score so a track that hits `45%` WR almost every day beats a lottery-ticket track (`12%` WR) that loses 9 days and hits one lucky spike. **`Core-8`** is our top `8` steady tracks out of `23`.

---

## Organized Archive Map (`docs/archive/`)

| Archive Subfolder | Contents | Reference |
|---|---|---|
| [`docs/archive/experiments/cycle1_scoring_and_greeks/`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/cycle1_scoring_and_greeks) | Cycle 1 Manifest, Root Executive Summary & `5` `scoring_alpha_research/` Reports | [`journal-1.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/experiment_journals/journal-1.md) |
| [`docs/archive/experiments/pre_cycle1_45_51/`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/pre_cycle1_45_51) | Early `45 / 51` Track Sweeps, False-Positive Diagnostic & `E10_W3_CAP3` OOS Reports | [`journal-1.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/experiment_journals/journal-1.md) |
| [`docs/archive/audits_and_architecture/`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/audits_and_architecture) | System Audits (`Nov 14–28`), ADR Spec `2.0`, Claude Audit & Architecture History | Pre-Cycle History |
| [`docs/archive/daily_logs/`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/daily_logs) | Rotated daily `TASKS_DONE` logs (`2026-11-29`, `2026-11-30`) | System History |
| [`data/experiments/`](file:///Users/yorha/Documents/Trading%20Stuff/data/experiments) | Raw Parquet & JSON simulation checkpoints (`scoring_alpha_research/` & `precision_alpha_research/`) | Linked inside each Journal |
