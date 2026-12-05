# Implementation Manifest 4.0: Money-Flow Core, Deferred RMS Greeks, Sim/UI Upgrades & Live Telemetry Hardening

> **Target Version**: Architecture `2.2` / [`SCORING_ENGINE_4_0.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/sys/SCORING_ENGINE_4_0.md) (`Zero-ML Production Core`)  
> **Companion Specs**: [`HIGH_LEVEL_DESIGN_2_0.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/sys/HIGH_LEVEL_DESIGN_2_0.md) | [`LOW_LEVEL_DESIGN_2_0.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/sys/LOW_LEVEL_DESIGN_2_0.md) | [`WEB_VIEW_FLOW.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/sys/WEB_VIEW_FLOW.md)  
> **Backlog Reference**: [`IMPROVEMENTS.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/IMPROVEMENTS.md) *(Only non-blocking P2+ enhancements remain there; all P0/P1 items live here)*  
> **Status**: Approved Blueprint (`Pre-Implementation` — live trading stays paused until Phase 1–5 verification & parity pass cleanly)  
> **Created**: `2026-12-05`

---

## Executive Summary & Scope

This manifest translates the verified Manifest 2 / Engine 4.0 research results into an exact, defect-guarded codebase implementation plan across **5 phases**:

1. **Phase 1 — Core Scoring Engine 4.0 & Deferred RMS Greeks Pipeline**: Lee-Ready uptick/downtick signed flow in `CandleManager`/`shm_layout.py`, `ScoringEngine4` (`ER`, NO equity ATR gate, `e10` `3.1` toggle kept for future `Dec 16` baselines), `QuotesBroker` snapshot-only Greeks delivery (zero `XPUB` bloat), `RMSService` Dynamic Greeks `ATR_min` + `INFO`-level illiquid logs, and RMS-sourced Live UI Alerts showing individual qualifying contracts.
2. **Phase 2 — Simulation Engine Parity, Pre-Greeks Safeguards & Performance**: Matching `ColumnarSimEngine` 1-to-1 with Phase 1, strict date-scoped `compute_assumed_delta` safeguard (`< 2026-11-30` only), flat NumPy options index speedup, and **mandatory full `14`-day numeric parity verification** against cached Manifest 2 results (`+₹3,961,091` Delayed, `14/14` green, `0.0%` DD).
3. **Phase 3 — UI Review Bugfixes, Sim Lab Cache/Multi-Capital & Batch Rank Metrics**: Fix `avg_paper + avg_paper_delayed` double-sum in UI review, add Clear Local Cache button, add Multi-Capital mode (one separate batch per capital tier sharing parsed market cache), and replace `Max Green Days` spotlight with `Highest Avg Rank` + `2nd-Order Cumulative Rank`.
4. **Phase 4 — Live Latency Profiling & System Health Upgrade**: Tick-to-order latency telemetry across `BUY` / `SELL` / `MODIFY` surfaced in Live UI, Core vs Strategy Health tabs + separate logs, and Clear/Acknowledge Alerts control.
5. **Phase 5 — Mission-Critical P0/P1 Safety & Hygiene (Promoted from `IMPROVEMENTS.md`)**: Live Groww circuit-breaker enforcement, isolated multi-process state, `0.05` tick rounding & resting SL emergency fallback, restart-safe RMS daily counts & expiry rollover, async `HealthService`, `SimDiskCache` read locking, and sandboxed IPC/SHM tests.

---

## Phase 1: Scoring Engine 4.0, Snapshot-Only Greeks & Deferred RMS Gate

### Step 1.1 — 48-Byte SHM Preservation & Lee-Ready Flow in `CandleManager`
- **Target Files**:
  - [`core/candles/shm_layout.py`](file:///Users/yorha/Documents/Trading%20Stuff/core/candles/shm_layout.py) (`CANDLE_DTYPE`)
  - [`core/candles/candle_manager.py`](file:///Users/yorha/Documents/Trading%20Stuff/core/candles/candle_manager.py) (`on_tick`, incremental buffers)
- **Exact Design**:
  1. Keep `CANDLE_DTYPE` strictly **48 bytes** (preserving L2-cache alignment) by allocating 4 of the 7 trailing reserved bytes to `("buy_share", "<f4")` (`float32` directional buy-volume fraction `[0.0, 1.0]`, default `0.5`) and `("reserved", "<u1", (3,))`.
  2. In [`CandleManager`](file:///Users/yorha/Documents/Trading%20Stuff/core/candles/candle_manager.py), maintain `float64` `self.bar_buy_vol = np.zeros((NUM_SYMBOLS, NUM_BARS))`, `self.bar_sell_vol`, `self.last_ltp_sym`, and `self.last_tick_sign_sym` (`+1` uptick, `-1` downtick, carry previous on `ltp == last_ltp`). On each `TICK.EQ` volume delta `dv > 0`, accumulate into buy/sell bucket and write atomic `buy_share = buy_v / max(1.0, buy_v + sell_v)` alongside `close/high/low/volume/rvol/atr` inside the existing Seqlock write window.
  3. Propagate tick latency baseline: update `SEQLOCK_DTYPE["last_update_ns"]` and track `last_tick_received_ts[idx]` (monotonic + wall-clock UTC/IST float seconds from `TickEvent.received_timestamp`) for latency attribution.
- **Safety / Regression Guard**: Verify `CANDLE_DTYPE.itemsize == 48` assertion passes and add unit test verifying zero torn reads and `buy_share` exact match against [`stage1b_extract.py`](file:///Users/yorha/Documents/Trading%20Stuff/scripts/research_scoring_greeks/stage1b_extract.py#L177-L197).

### Step 1.2 — `ScoringEngine4` (`ER_RV25`, Preserved `3.1` Baseline Mode)
- **Target Files**:
  - [`strategies/momentum/scoring_engine.py`](file:///Users/yorha/Documents/Trading%20Stuff/strategies/momentum/scoring_engine.py)
  - [`config/strategies.json`](file:///Users/yorha/Documents/Trading%20Stuff/config/strategies.json) & [`core/config/config_loader.py`](file:///Users/yorha/Documents/Trading%20Stuff/core/config/config_loader.py)
  - [`core/common/ipc_schemas.py`](file:///Users/yorha/Documents/Trading%20Stuff/core/common/ipc_schemas.py) (`SetupAlert`, `ActionableOpportunity`)
- **Exact Design**:
  1. Support selectable `scoring_version` / `scoring_mode`:
     - **`"4.0"` / `"effort_res"` (Active Default)**: `rvol >= 2.5`, `min_candle_elapsed_sec = 15.0`, `flag_pole_buffer_pct = 0.25`, `pure_3bar_expansion_pct = 0.0040`, `min_clv = 0.55`, `min_rov_mult = 1.5`, Flag `(flow_share >= 0.58, effort_res >= 1.10)`, Pure `(flow_share >= 0.60, thrust_mult >= 1.50, effort_res >= 1.25)`. **No equity ATR floor gate in Scoring.**
     - **`"3.1"` / `"e10"` (Preserved Baseline Toggle)**: Retains exact `E10_W3_CAP3` (`rvol >= 2.0`, `min_clv = 0.75`, `min_rov_mult = 2.0`, `pure_3bar_expansion_pct = 0.0045`, unsigned volume) for `Dec 16` A–Z baseline parity!
     - **`"pole_unlock_enabled"` (`false` default)**: Preserves experimental 5-bar `recent_pole` bypass flag cleanly behind config for comparative testing.
  2. Extend `SetupAlert.strategy_tags` / fields with `flow_share`, `effort_res`, `scoring_version`, `tick_received_ns`, and `scoring_emit_ns` — **while always keeping `SetupAlert.atr` (`ATR14`) and `SetupAlert.trigger_price` populated on every packet** so `RMSService` can compute `stock_atr_pct = alert.atr / alert.trigger_price` and compare each strike's `solve_dynamic_atr_min(...)` against it cleanly!

### Step 1.3 — `QuotesBroker` Snapshot-Only Option Greeks
- **Target File**: [`core/quotes/quotes_broker.py`](file:///Users/yorha/Documents/Trading%20Stuff/core/quotes/quotes_broker.py#L134-L192)
- **Exact Design**:
  1. In `QuotesBroker.on_tick()`, store optional live option Greeks/IV fields from incoming `TICK.OPT` payloads (`delta`, `gamma`, `theta`, `vega`, `iv`, `oi`, plus `greeks_ts`) inside `self._lvc[token]`.
  2. **Strict Stream Split (Zero Subscription Bloat)**:
     - **`ROUTER` Snapshot Mode (`_format_quote` on `GET_QUOTES` / `GET_SNAPSHOT`)**: Include `"delta"`, `"gamma"`, `"theta"`, `"vega"`, `"iv"`, `"oi"`, and `"greeks_ts"` in snapshot replies so `RMSService` receives full live Greeks!
     - **`XPUB` Streaming Mode (`QUOTE.*` / `self._publish_stream`)**: Construct a compact stream dict containing **ONLY** core execution fields (`token`, `symbol`, `ltp`, `bid`, `ask`, `bid_qty`, `ask_qty`, `bids`, `asks`, `timestamp`) — **never serialize or transmit Greeks over `quotes_stream.ipc`!** Execution tracks have zero use for Greeks and pay zero bandwidth penalty.
  3. **Promoted P1 (`MED-03`)**: Add periodic sweep pruning unsubscribed stale `_lvc` option tokens older than TTL (never evicting active `subscribed_tokens`) so LVC RAM stays bounded during dynamic strike rolls.

### Step 1.4 — `RMSService` Deferred Dynamic Greeks `ATR_min` Gate & `INFO` Illiquid Logs
- **Target Files**: [`core/rms/rms_service.py`](file:///Users/yorha/Documents/Trading%20Stuff/core/rms/rms_service.py)
- **Exact Design**:
  1. Implement canonical `solve_dynamic_atr_min(spot, ask, spread_pct, delta, gamma, theta_daily, h_margin=0.020, m_mult=1.00, hold_sec=600.0)` matching [`stage2a_live_greeks_audit.py`](file:///Users/yorha/Documents/Trading%20Stuff/scripts/research_atr_greeks/stage2a_live_greeks_audit.py#L36-L66) (`[0.0010, 0.0045]` clamp).
  2. Inside `resolve_strikes()`:
     - Request `GET_QUOTES` (with Greeks) from `QuotesBroker`.
     - Enforce `passes_spread_gate(bid, ask, max_spread_pct)`.
     - Compute `atr_pct = atr / trigger_price`. If `dynamic_atr_gate.enabled`, compute per-contract `dyn_atr_min = solve_dynamic_atr_min(...)` using **real quote `delta`/`gamma`/`theta`** (if live quote `delta` is missing/zero, log explicit debug/info fallback diagnostic and fall back to static `0.0025` / legacy linear `passes_atr_spread_gate` without fabricating Black-Scholes Greeks in live mode!), and reject contract if `atr_pct < dyn_atr_min`.
     - Retain legacy `passes_atr_spread_gate` toggleable when `scoring_version == "3.1"`.
     - Attach per-strike metadata into `resolved[role]` (`spread_pct`, `dyn_atr_min`, `atr_pct`, `delta`, `gamma`, `theta`, `iv`) **explicitly inside `ActionableOpportunity.strikes`** so downstream UI Alerts inspect exact contract metrics!
  3. Downgrade [`core/rms/rms_service.py:345`](file:///Users/yorha/Documents/Trading%20Stuff/core/rms/rms_service.py#L345) `"Alert ... rejected: no liquid strikes ..."` from **`_logger.warning`** to **`_logger.info`** so normal illiquid skips never trigger false YELLOW health warnings.
  4. Persist `ActionableOpportunity` records immediately to daily JSONL (`logs/alerts/opportunities_YYYY-MM-DD.jsonl`) alongside ZeroMQ PUB (`rms_strike_pub.ipc`), attaching `rms_emit_ts` and carrying forward `tick_received_ts`.
  5. **Promoted P0/P1**: Persist `_daily_symbol_counts` atomically to `logs/rms_daily_counts_<date>.json` (`F3-03`/`S1-02`) and roll Thursday `get_current_expiry_tag()` cleanly after `15:30` IST (`F3-04`/`S2-02`).

### Step 1.5 — Web UI Alerts Tab Sourced from RMS (`ActionableOpportunity`)
- **Target Files**: [`web/alert_service.py`](file:///Users/yorha/Documents/Trading%20Stuff/web/alert_service.py), [`web/static/js/alerts_tab.js`](file:///Users/yorha/Documents/Trading%20Stuff/web/static/js/alerts_tab.js), [`web/static/index.html`](file:///Users/yorha/Documents/Trading%20Stuff/web/static/index.html)
- **Exact Design**:
  1. Switch `AlertService.get_alerts()` primary source to RMS-emitted `logs/alerts/opportunities_<date>.jsonl` (falling back to legacy `alerts_<date>.jsonl` only for historical dates predating RMS logging).
  2. Update `AlertsTab` cards and table rows to display **individual qualifying options** returned inside `opp.strikes` (`ATM`, `ITM1`, `OTM1`, etc. — strike price, CE/PE, live Bid/Ask, Spread%, Delta, Gamma, `ATR_min` hurdle vs Stock `ATR%`), rather than raw spot-only alerts.

---

## Phase 2: Simulation Engine Parity, Pre-Greeks Safeguards & Performance

### Step 2.1 — Engine 4.0 + Pre-Greeks Guard in `ColumnarSimEngine`
- **Target Files**: [`simulation/columnar_sim_engine.py`](file:///Users/yorha/Documents/Trading%20Stuff/simulation/columnar_sim_engine.py), [`common/utils/greeks.py`](file:///Users/yorha/Documents/Trading%20Stuff/common/) *(extract shared `solve_dynamic_atr_min` & `compute_assumed_delta` cleanly!)*
- **Exact Design**:
  1. Track Lee-Ready uptick/downtick `buy_share` in `ColumnarSimEngine` SHM ingestion matching `CandleManager` bit-for-bit, and run `ScoringEngine4` (`effort_res` default, `"e10"` `3.1` selectable via params/UI).
  2. In `resolve_sim_strikes()`, ingest recorded `delta`, `gamma`, `theta`, `vega`, `iv` columns from `option_depth.parquet` when present.
  3. **Strict Pre-Greeks Assumed-Delta Safeguard**:
     - Define `PRE_GREEKS_CUTOFF_DATE = "2026-11-30"` (`session_date < "2026-11-30"`).
     - Compute `compute_assumed_delta(spot, strike, opt_type, dte_days, mid)` (`gamma = 0.0`) **STRICTLY** when `session_date < PRE_GREEKS_CUTOFF_DATE` **and** recorded Greeks columns are absent/empty.
     - **Refusal / Loud Guard**: If `session_date >= PRE_GREEKS_CUTOFF_DATE` (or `allow_assumed_greeks=False`) and an option parquet lacks valid Greeks, emit explicit warning / metric flag (`missing_greeks_fallback_count`) and never silently impersonate historical pre-Greeks assumptions as recorded Greeks!
  4. **Performance Speedup (Promoted from `IMPROVEMENTS.md` Part 4 #2)**: Replace `_build_options_index`'s `~10,000` `partition_by` sub-DataFrames + `~60,000` array allocations with a single contiguous NumPy sort + slice bounds `(start_idx, end_idx)` + integer IST timestamp math so single-session AND multi-capital simulations run fast.

### Step 2.1b — `paper_delayed` & Live SL `MODIFY` Order Delay, Journal Audit & Fail-on-Early-SL Parity
- **Verified Gap (`base_track.py:486-498`, `delayed.py`, `columnar_sim_engine.py`)**: Currently when breakeven or a trailing ratchet raises `trade.stop_loss` in [`BaseTrack.on_tick()`](file:///Users/yorha/Documents/Trading%20Stuff/common/tracks/base_track.py#L486-L498), `trade.stop_loss` updates **instantly in RAM** without submitting a `MODIFY` `OrderRequest`, without queueing random delay in `DelayedSuperstructure` / `ColumnarSimEngine`, and without writing modify events to `journal_paper_delayed_<track>.jsonl`.
- **Target Design**:
  1. **Dual SL State on `TradeState`**: Keep `trade.stop_loss` = currently **confirmed/active** SL protecting the trade, plus `trade.pending_modify_sl` / `pending_modify_order_id` for any in-flight upgrade so consecutive ticks don't spam duplicate `MODIFY` orders.
  2. **Submit Real `MODIFY` Orders**: When breakeven or a ratchet raises desired SL above `max(trade.stop_loss, pending_modify_sl)` under `paper_delayed` or `live`:
     - Construct `OrderRequest(..., transaction_type="MODIFY", order_type="SL", trigger_price=desired_sl, price=round(desired_sl * 0.98, 2), timestamp=ts)` (rounded to `0.05` INR in live) and pass it via `self.context.submit_order(req)`.
     - **Immediate Journal Event**: Log **`TRADE_MODIFY_SUBMITTED`** (`trade_id`, `order_id`, `prev_sl`, `requested_sl`, `submit_ts`, `latency_ms`) to the mode's journal immediately upon submission.
  3. **Delayed Queue Release (`DelayedSuperstructure` & `ColumnarSimEngine`)**:
     - Leave `trade.stop_loss` at `prev_sl` until `release_ts = submit_ts + _DELAY_RNG.uniform(min_delay_ms, max_delay_ms)` arrives in `_process_queue(ts)`.
     - **If Old SL Was Hit or Trade Closed Earlier (`trade.status != "OPEN"` or `bid <= prev_sl` before `release_ts`)**: Cancel/reject the delayed `MODIFY` (`OrderResult(status="FAILED", error_message="MODIFY_FAILED_SL_HIT_EARLIER")`), keep the trade closed at the **old SL / actual exit price**, and log **`TRADE_MODIFY_FAILED`** in the journal!
     - **If Price Already Breached Requested New SL Before `release_ts` While Above Old SL (`prev_sl < bid <= requested_sl`)**: Reject/trigger immediately at prevailing `bid` (matching real NSE exchange SL-modify rejection / instant market trigger semantics) and log **`TRADE_MODIFY_FAILED`** + resulting `TRADE_EXIT`!
     - **If Trade Still Safely Open Above `requested_sl` at `release_ts`**: Promote `trade.stop_loss = requested_sl` cleanly and log **`TRADE_MODIFY_FILLED`** in the journal!
  4. **`live` Routing**: `LiveSuperstructure.submit_order()` routes `transaction_type == "MODIFY"` directly into `update_sl_on_broker()` (enforcing `25`-modification cancel-and-replace + `0.05` tick rounding + `TRADE_MODIFY_FILLED` / `TRADE_MODIFY_FAILED` journal events). (`paper` applies instantly with zero delay.)

### Step 2.2 — Mandatory Cache-Parity Verification Gate (`14`-Day Check)
- **Verification Protocol**:
  1. Run `ColumnarSimEngine` directly in `4.0` (`ER_RV25 + DYN_ATR_TIGHT + G0_LINEAR` Zero-ML, `₹250k`, `23` tracks) across all `14` days (`Nov 16 – Dec 04`, covering both pre-Greeks `Nov 16–27` with assumed-Delta and live-Greeks `Nov 30–Dec 04`).
  2. Assert match against cached Manifest 2 reference ([`runs_g0_check/`](file:///Users/yorha/Documents/Trading%20Stuff/data/experiments/atr_dynamic_greeks/runs_g0_check)): `Opps = 2,343`, `Dec 03` Chop `≈ +₹268,693`, `Dec 04` Trend `≈ +₹918,749`, `14`-day Paper `≈ +₹4,868,730`, Delayed **`≈ +₹3,961,091` (`14/14` green, `0.0%` DD)** within unseeded delayed-fill jitter tolerance!

---

## Phase 3: UI Review Fix, Sim Lab Multi-Capital/Cache & Batch Rank Metrics

### Step 3.1 — Fix `Net Avg P&L` Double-Counting Across Modes
- **Root Cause Observed**: Both [`web/historical_service.py:133-147`](file:///Users/yorha/Documents/Trading%20Stuff/web/historical_service.py#L133-L147) and [`web/live_service.py:418-436`](file:///Users/yorha/Documents/Trading%20Stuff/web/live_service.py#L418-L436) sum `tot_net` across **all active modes combined (`paper + paper_delayed + live`)** while dividing by `n_active = len(unique_track_names)` (`23`) instead of summing/averaging **per mode**, producing `avg_paper + avg_paper_delayed` (`~2×` inflated!).
- **Fix Design**:
  1. Compute `avg_track_gross_pnl`, `avg_track_mtm_pnl`, and `avg_track_net_pnl` cleanly **inside each `modes_dict[mode]["summary"]`** (`mode_sum["net_pnl"] / len(mode_tracks)`).
  2. For `overall` when viewing `"all"`, divide by total `(mode, track)` pairs OR explicitly anchor `overall.avg_track_net_pnl` to primary mode / weighted mode average while making JS [`live_tab.js`](file:///Users/yorha/Documents/Trading%20Stuff/web/static/js/live_tab.js#L71-L98) & [`historical_tab.js`](file:///Users/yorha/Documents/Trading%20Stuff/web/static/js/historical_tab.js#L142-L163) render per-mode averages cleanly without ever adding Paper + Delayed together!
  3. **Promoted Bugfix (`#9`)**: Fix [`web/static/js/live_tab.js:149`](file:///Users/yorha/Documents/Trading%20Stuff/web/static/js/live_tab.js#L149) `trStats.current_budget || ...` $\to$ `trStats.current_budget ?? ...` so `₹0` deployed cash never displays unrealized MTM inside Current Budget.

### Step 3.2 — Sim Lab Clear Local Cache Button
- **Target Files**: [`web/sim_disk_cache.py`](file:///Users/yorha/Documents/Trading%20Stuff/web/sim_disk_cache.py), [`web/simulation_service.py`](file:///Users/yorha/Documents/Trading%20Stuff/web/simulation_service.py), [`web/server.py`](file:///Users/yorha/Documents/Trading%20Stuff/web/server.py), [`web/static/js/simulation_tab.js`](file:///Users/yorha/Documents/Trading%20Stuff/web/static/js/simulation_tab.js)
- **Exact Design**:
  1. Add `SimDiskCache.clear_all()` removing `cache/simulations/*.dat` and `*.idx.json` under exclusive lock (`fcntl.flock`), exposed via `POST /api/sim/cache/clear` (also bumping `CACHE_VERSION = 2` on 4.0 deployment so old `3.1` entries can't collide!).
  2. Add a **"Clear Local Cache"** button next to "Clear Runs" in `Simulation Lab`, showing count & freed MB in toast confirmation.

### Step 3.3 — Sim Lab Multi-Capital Mode (Separate Batch per Capital Tier)
- **Target Files**: [`web/simulation_service.py`](file:///Users/yorha/Documents/Trading%20Stuff/web/simulation_service.py), [`web/static/js/simulation_tab.js`](file:///Users/yorha/Documents/Trading%20Stuff/web/static/js/simulation_tab.js), [`web/static/index.html`](file:///Users/yorha/Documents/Trading%20Stuff/web/static/index.html)
- **Exact Design**:
  1. Accept multiple capitals in Sim Lab UI (`e.g. 50000,100000,150000,200000,250000` or preset multi-select checkboxes alongside single capital field).
  2. When executing batch across dates `D` and capitals `[C1, C2, ...]`:
     - **Outer-loop by `date` inside worker cache** (so `_ensure_cache(date)` reads Parquet and builds the Phase 2 flat NumPy options index **ONCE per date**, then runs all requested capital simulations for that date back-to-back in memory!).
     - Register **each capital tier as its own independent Batch** (`BATCH-<ts>-CAP50K`, `BATCH-<ts>-CAP100K`, ..., tagged clearly in `batch_label`) so Batch Analytics compares `CAP100K` vs `CAP150K` vs `CAP250K` cleanly side-by-side!

### Step 3.4 — Batch Analytics Rank Spotlights (`Avg Rank` & `2nd-Order Cum Rank`, Retiring `Max Green Days`)
- **Target Files**: [`web/batch_analytics.py`](file:///Users/yorha/Documents/Trading%20Stuff/web/batch_analytics.py#L532-L597), [`web/static/js/simulation_tab.js`](file:///Users/yorha/Documents/Trading%20Stuff/web/static/js/simulation_tab.js#L2140-L2160)
- **Exact Design**:
  1. **Remove `max_green_days`** from `_pick_spotlights()` (`batch_analytics.py:566-588`), `METRIC_SORT_MAP`, and spotlight cards in `simulation_tab.js:2143`.
  2. **Add First-Order Daily Average Rank (`highest_avg_rank`)**:
     - On every filtered session $d \in \{1..D\}$, rank all tracks $i \in \{1..N\}$ from `1` (highest day net P&L) to `N` (`daily_rank[i, d]`).
     - Compute $\overline{R}_i = \frac{1}{D} \sum_{d=1}^{D} \text{daily\_rank}_{i, d}$. Spotlight picks track with **lowest $\overline{R}_i$** (`e.g. Avg Rank #2.4 / 23`).
  3. **Add Second-Order Cumulative Rank (`highest_cum_rank`)**:
     - For each expanding prefix checkpoint $t \in \{1..D\}$: first average each track's ranks up to day $t$ ($\overline{R}_{i, 1..t} = \frac{1}{t}\sum_{d=1}^t \text{daily\_rank}_{i,d}$) — **or equivalently rank expanding cumulative curves $\text{cum\_pnl}_{i, 1..t}$** — producing prefix rank $c_{i,t}$, and average across all checkpoints:
       $$\overline{C}_i = \frac{1}{D}\sum_{t=1}^{D} \text{rank}_i\!\left(\overline{R}_{i, 1..t}\right)$$
     - *Why this second-order metric makes sense*: It tests whether a track didn't just win on the final week or on 1 giant day — it **consistently held a top cumulative average rank throughout the entire multi-day progression**! Expose both `avg_daily_rank` and `cum_avg_rank` columns inside leaderboard tables & spotlight cards.

---

## Phase 4: Live Latency Profiling & System Health Upgrade

### Step 4.1 — End-to-End System Latency Profiling (`Buy` / `Sell` / `Modify` — Zero Delayed-Queue Contamination)
- **Target Files**:
  - [`core/feed/feed_handler.py`](file:///Users/yorha/Documents/Trading%20Stuff/core/feed/feed_handler.py) (wall-clock receipt timestamp `received_timestamp` / `recv_ns`)
  - [`core/candles/candle_manager.py`](file:///Users/yorha/Documents/Trading%20Stuff/core/candles/candle_manager.py) (`SEQLOCK_DTYPE["last_update_ns"]`) & [`core/quotes/quotes_broker.py`](file:///Users/yorha/Documents/Trading%20Stuff/core/quotes/quotes_broker.py) (`recv_ns` in `QuoteDepthUpdate`)
  - [`core/common/ipc_schemas.py`](file:///Users/yorha/Documents/Trading%20Stuff/core/common/ipc_schemas.py) (`SetupAlert`, `ActionableOpportunity`, `QuoteDepthUpdate`, `OrderRequest`, `OrderResult`)
  - [`common/tracks/base_track.py`](file:///Users/yorha/Documents/Trading%20Stuff/common/tracks/base_track.py), [`execution/superstructures/delayed.py`](file:///Users/yorha/Documents/Trading%20Stuff/execution/superstructures/delayed.py), [`execution/superstructures/live.py`](file:///Users/yorha/Documents/Trading%20Stuff/execution/superstructures/live.py)
  - [`web/live_service.py`](file:///Users/yorha/Documents/Trading%20Stuff/web/live_service.py) & [`web/static/js/live_tab.js`](file:///Users/yorha/Documents/Trading%20Stuff/web/static/js/live_tab.js)
- **Exact Measurement Boundaries (Active Only in Live Running Sessions, Never Offline Backtests)**:
  - Use integer nanoseconds **`time.time_ns()`** on the single host OS clock cleanly across processes (avoiding exchange-clock skew or float precision drift).
  - **What System Latency Measures**: Time from **`tick_received_ns`** (moment `FeedHandler` decoded the WebSocket packet) up to **`order_journal_submit_ns`** (exact moment the execution superstructure writes/enqueues the `BUY` / `SELL` / `MODIFY` order to the journal / right before broker send).
  - **Strict Separation in `paper_delayed`**: Stop the `system_latency_ms` clock in [`DelayedSuperstructure.submit_order()`](file:///Users/yorha/Documents/Trading%20Stuff/execution/superstructures/delayed.py#L96) right when the order is pushed & journaled (`TRADE_*_SUBMITTED`) — **STRICTLY EXCLUDING** the simulated `_DELAY_RNG` queue hold time!
- **Step-by-Step Implementation Flow**:
  1. **Origin Capture**: `FeedHandler` stamps `received_timestamp` (`time.time()`) / `recv_ns = time.time_ns()` on every `TICK.EQ` and `TICK.OPT`.
  2. **`BUY` Pipeline Attribution**:
     - `CandleManager.on_tick()` stores `SEQLOCK_DTYPE["last_update_ns"] = tick_recv_ns` on every updated symbol bar.
     - `ScoringEngine4` reads `last_update_ns` atomically with the candle and stamps `scoring_emit_ns = time.time_ns()` onto `SetupAlert` (`tick_received_ns`, `scoring_emit_ns`).
     - `RMSService` stamps `rms_emit_ns = time.time_ns()` onto `ActionableOpportunity` (`tick_received_ns`, `scoring_emit_ns`, `rms_emit_ns`).
     - `BaseTrack.on_opportunity()` forwards those timestamps onto `OrderRequest(transaction_type="BUY")`.
  3. **`SELL` & `MODIFY` Pipeline Attribution**:
     - `QuotesBroker.on_tick()` propagates an 8-byte `recv_ns` (wall-clock receipt time of the `TICK.OPT` update — distinct from exchange timestamp, and **zero Greeks** added!) inside `QuoteDepthUpdate` (`QUOTE.*`).
     - `BaseSuperstructure.on_tick()` passes `tick_recv_ns` to `track.on_tick()`, which attaches `source_tick_ns` (`trigger_source="TICK"`) onto any resulting `OrderRequest(transaction_type="SELL"|"MODIFY")` (`on_heartbeat` exits use `trigger_source="HEARTBEAT"` so timer exits aren't conflated with tick latency).
  4. **Submission Measurement & Logging**:
     - **`paper_delayed`**: `DelayedSuperstructure.submit_order()` records `submit_ns = time.time_ns()` **before** computing `delay_sec` and records `system_latency_ms = (submit_ns - source_tick_ns) / 1e6` (`BUY | SELL | MODIFY`) directly inside the journal submission record.
     - **`live`**: `LiveSuperstructure` records `pre_broker_ns = time.time_ns()` right before `groww_client` (`place_order` / `_place_resting_sl_order` / `modify_order`) and `post_broker_ns = time.time_ns()` right on return, logging **`internal_system_ms = (pre_broker_ns - source_tick_ns) / 1e6`**, **`broker_rtt_ms = (post_broker_ns - pre_broker_ns) / 1e6`**, and `total_tick_to_ack_ms` into the live trade journal!
  5. **UI Surfacing**: `LiveService.get_overview()` aggregates incremental journal latency events into `overall.latency_telemetry` (`avg_system_latency_ms`, `p95_system_latency_ms`, `avg_broker_rtt_ms`, and `by_action: { BUY, SELL, MODIFY }`), rendered clearly as an **Avg System Latency (ms)** card in `live_tab.js`!

### Step 4.2 — System Health UI: Split Core vs Strategy Tabs, Log Separation & Clear Alerts
- **Target Files**: [`web/health_service.py`](file:///Users/yorha/Documents/Trading%20Stuff/web/health_service.py), [`web/server.py`](file:///Users/yorha/Documents/Trading%20Stuff/web/server.py), [`web/static/js/health_tab.js`](file:///Users/yorha/Documents/Trading%20Stuff/web/static/js/health_tab.js), [`web/static/index.html`](file:///Users/yorha/Documents/Trading%20Stuff/web/static/index.html)
- **Exact Design**:
  1. Partition Health UI cleanly into **Core Tab** (`feed_handler`, `candle_manager`, `quotes_broker`, `rms_service`, `market_recorder`, `web_server`) and **Strategy & Execution Tab** (`scoring_engine`, `exec_*`), tagging every log file in `_list_log_files()` by tier (`CORE` vs `STRATEGY`) so users inspect Core vs Strategy processes & logs independently!
  2. *(Paired with Step 1.4)* With RMS `"no liquid strikes"` downgraded to `INFO`, only genuine warnings/errors reach YELLOW/RED.
  3. **Clear / Acknowledge Notifications Control**:
     - Store acknowledged watermark `{ "date": "YYYY-MM-DD", "acked_until_ts": ..., "acked_dead_roles": [...] }` in `logs/health_ack.json` via `POST /api/health/ack`.
     - In `HealthService.get_status()`, count `unacked_errors` / `unacked_warns` strictly for log entries timestamped *after* `acked_until_ts` (while still showing total raw counts in parentheses for forensics). Clicking **"Clear Notifications"** in `health_tab.js` immediately returns header & banner status cleanly to **GREEN** unless a *new* post-ack ERROR/WARN or newly dead process occurs!

---

## Phase 5: Mission-Critical P0/P1 Safety & Hygiene (Promoted from `IMPROVEMENTS.md`)

| Priority | Item (ID) | File(s) | Exact Fix Required Before Live |
|---|---|---|---|
| **P0** | Mandatory Live Circuit Breaker & Client Guard (`F4-01`, `S1-01`, `S1-04`) | [`execution/superstructures/live.py`](file:///Users/yorha/Documents/Trading%20Stuff/execution/superstructures/live.py) | Force `self.risk_mgr.enable_circuit_breaker = True` (with `CRITICAL` log) in `LiveSuperstructure.__init__`; raise `RuntimeError` if `live_confirmed=True` & `self.groww_client is None`; explicit error `OrderResult` if missing client. |
| **P0** | Multi-Process Live State Isolation (`Part 2 #1`) | [`execution/superstructures/live.py`](file:///Users/yorha/Documents/Trading%20Stuff/execution/superstructures/live.py) | Scope `live_positions_state_<track>.json` and `live_trades_<track>.csv` cleanly per track process (or funnel through single broker gateway) to eliminate concurrent read/write corruption & cross-track reconciliation clobbering. |
| **P0** | Groww SL Tick Rounding, Retry & Emergency Exit (`Part 2 #4–7`) | [`execution/superstructures/live.py`](file:///Users/yorha/Documents/Trading%20Stuff/execution/superstructures/live.py) | Enforce `0.05` INR tick rounding on SL `price`/`trigger_price`, anchor SL qty to broker `filled_quantity` + slice `freeze_qty`, retry `_place_resting_sl_order()` with immediate market emergency square-off + freeze if resting SL fails, and verify `api_key` vs daily TOTP `access_token` at startup. |
| **P1** | Startup Config & SHM/Feed Guards (`S1-03`, `F1-02`, `F2-02`, `F2-04`) | [`core/config/config_loader.py`](file:///Users/yorha/Documents/Trading%20Stuff/core/config/config_loader.py), [`feed_handler.py`](file:///Users/yorha/Documents/Trading%20Stuff/core/feed/feed_handler.py), [`candle_manager.py`](file:///Users/yorha/Documents/Trading%20Stuff/core/candles/candle_manager.py) | Add `ConfigManager.validate()` at service boot; write `mode: "poll"` in `feed_status.json`; set `RCVHWM = 200000` & warn if `len(symbol_to_index) != NUM_SYMBOLS` in `CandleManager`. |
| **P1** | WebSocket Overlap & Async Health Probe (`F6-01`, `F6-03`, `S3-03`) | [`web/health_service.py`](file:///Users/yorha/Documents/Trading%20Stuff/web/health_service.py), [`web/server.py`](file:///Users/yorha/Documents/Trading%20Stuff/web/server.py), [`web/live_service.py`](file:///Users/yorha/Documents/Trading%20Stuff/web/live_service.py) | Offload `_query_ps_metrics()` via `asyncio.to_thread()` + short TTL cache; guard `/api/live/ws` against overlapping broadcasts; surface `quote_age_sec` staleness badges cleanly. |
| **P1** | `SimDiskCache` Locking & Public Factory Helpers (`F5-02`, `F8-03`) | [`web/sim_disk_cache.py`](file:///Users/yorha/Documents/Trading%20Stuff/web/sim_disk_cache.py), [`common/tracks/factory.py`](file:///Users/yorha/Documents/Trading%20Stuff/common/tracks/factory.py) | Expose public `get_enabled_tracks_spec`, `get_momentum_config`, `parse_composition` in `factory.py`; acquire `fcntl.flock(..., LOCK_SH)` on `.dat` slot reads alongside `LOCK_EX` writes. |
| **P1** | Sandbox IPC/SHM Test Isolation & Integration Pipeline (`Part 1 #6`) | [`tests/helpers.py`](file:///Users/yorha/Documents/Trading%20Stuff/tests/), [`tests/integration/`](file:///Users/yorha/Documents/Trading%20Stuff/tests/integration/__init__.py) | Raise `RuntimeError` if `TRADING_TEST_MODE=1` opens production `/tmp/*.ipc` / `shm_ohlc_221`; close SHM mmap cleanly (`ResourceWarning` fix); populate `tests/integration/` end-to-end `Feed -> CandleManager -> Scoring4 -> QuotesBroker(Greeks) -> RMS(DynATR) -> Paper/Live` suite. |

---

## Acceptance & Verification Gates Before Live `15`-Day Run

1. **Unit & Integration Suite**: `.venv/bin/python runner.py test` passes 100% (0 `ResourceWarning`, zero production socket/SHM leakage, covering new Scoring 4.0, Snapshot-Greeks, Pre-Greeks Cutoff, RMS Dynamic ATR, Latency Profiling, Batch Rank & Health Ack tests).
2. **Sim Engine Parity Gate**: Re-running `ColumnarSimEngine` across `14` recorded sessions matches [`runs_g0_check/`](file:///Users/yorha/Documents/Trading%20Stuff/data/experiments/atr_dynamic_greeks/runs_g0_check) Engine 4.0 results (`+₹3,961,091` Delayed, `14/14` green, `0.0%` DD, `Dec 03 +₹268.7k`, `Dec 04 +₹918.7k`).
3. **Zero-ML Live Readiness Check**: Run dry `runner.py core` + `runner.py start --mode paper,paper_delayed` + Web UI replay verification confirming RMS UI Alerts render individual contracts, Health tabs split cleanly with Acknowledge resetting status, Net Avg P&L displays per-mode cleanly, and Multi-Capital Sim Lab batches complete cleanly.
