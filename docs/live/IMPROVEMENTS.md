# Platform Enhancements & Alpha Roadmap (`IMPROVEMENTS.md`)

**Date**: 2026-11-30  
**Scope**: Remaining Post-Rollout Architectural Evolution, Scoring/Alpha Research, Simulation Speedups, Live Groww Hardening, Claude Audit/Suggestions Triage (`2026-11-28`), and Carried-Over Audit Remediation.  
**Related Journals**: Daily live milestones live in [`TASKS_DONE.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/TASKS_DONE.md) (archived daily — `2026-11-25`..`2026-11-29` in [`2026-11-29_TASKS_DONE.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/daily_logs/2026-11-29_TASKS_DONE.md)); retired `45/51`-track baseline artifacts archived in [`2026-12-02_EXPERIMENT_E10_W3_CAP3_OOS.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/pre_cycle1_45_51/2026-12-02_EXPERIMENT_E10_W3_CAP3_OOS.md) and [`2026-12-02_EXPERIMENT_45_51_LEGACY_SUMMARY.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/pre_cycle1_45_51/2026-12-02_EXPERIMENT_45_51_LEGACY_SUMMARY.md); archived source reviews in [`2026-11-28_CLAUDE_AUDIT.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/audits_and_architecture/2026-11-28_CLAUDE_AUDIT.md) & [`2026-11-28_CLAUDE_SUGGESTIONS.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/audits_and_architecture/2026-11-28_CLAUDE_SUGGESTIONS.md).

---

## Executive Summary & Synergy Map

Many of the remaining structural, operational, simulation, and alpha improvements below reinforce one another when designed together rather than in isolation:

- **Modular Multi-Strategy Plugin Architecture (#1, #7)**: Building `BaseStrategy` and a second signal family (`mean_reversion`, `11:30–13:30` midday chop) cleanly plugs into the decoupled Core `RMSService` (`TASKS_DONE.md`) over `OPP.<strategy_id>.<symbol>` without duplicating core infrastructure.
- **Immutable Config Presets + Derived Profiles (#2) + Parameter Optimization (#4)**: Versioned `base` / `live` / `simulation` config presets plus user-derived diff profiles yield deterministic config hashes feeding walk-forward parameter optimization and the persistent Simulation Disk Cache (`TASKS_DONE.md`).
- **Mid-Day Freeze Runtime Enforcement (#3) + Mean Reversion (#7)**: Wiring runtime `midday_freeze` exemption hooks lets `momentum` pause selectively during extreme chop (if enabled later) or hand capital cleanly to a mean-reversion sleeve.
- **Master Journal Collation (#5) + Safe Isolated Testing (#6)**: Staging lock-free per-track JSONL files during market hours and atomically merging into a master trade journal on exit cleans up `recordings/<date>/journal/` while keeping `--continue` recovery and web analytics clean and race-free.

---

## Part 1 — Architecture, Data & Execution Infrastructure

### 1. Modular Multi-Strategy Architecture (`BaseStrategy`, `strategies/registry.py`)
- **Prerequisite Already Complete**: `RMSService` has been decoupled into the Core tier (`TASKS_DONE.md`) with `strategy_id` and `OPP.<strategy_id>.<symbol>` topics.
- **Remaining Design**: Define a clean `BaseStrategy` interface & `strategies/registry.py` registry allowing multiple independent strategy families (starting with `mean_reversion` alongside `momentum`) to run concurrently or selectively with shared Core infrastructure.

### 2. Web UI Config Manager with Immutable Presets (`base`, `live`, `simulation`)
- **Current Limitation**: Configuration lives in flat JSON files (`config/execution.json`, `config/strategies.json`, `config/tracks/*.json`) edited manually; live parameters and experimental simulation tweaks risk colliding.
- **Target Design**:
  1. **Three Protected Root Presets** (version-controlled, locked read-only in UI):
     - `config/presets/base.json`: Canonical shared defaults, risk invariants, trading schedule, brokerage, and base track definitions.
     - `config/presets/live.json`: Conservative production overrides targeting `base.json` (strict caps, EOD 15:10 freeze / 15:15 squareoff, confirmed live tracks only).
     - `config/presets/simulation.json`: Experimental research baseline (relaxed gates, multi-track ablations).
  2. **Derived Profiles (`config/profiles/<name>.json`)**:
     - Store `{ "name": "...", "parent": "base|live|simulation", "created_at": "...", "overrides": {...} }` as a sparse diff over its immutable parent.
     - UI Config Manager supports: **Inspect Effective Config** (merged tree with origin badges), **Clone/Derive New Profile**, **Edit & Schema-Validate Overrides**, and **Delete Custom Profile** (blocked for root presets or active live profiles).

### 3. Runtime Mid-Day Freeze Window Enforcement (`11:30–13:30` IST)
- **Current State**: [`config/strategies.json`](file:///Users/yorha/Documents/Trading%20Stuff/config/strategies.json) defines `"midday_freeze": {"enabled": false, "start": "11:30", "end": "13:30"}` (`enabled: false` per `E10_W3_CAP3`), and [`MarketSchedule`](file:///Users/yorha/Documents/Trading%20Stuff/core/config/trading_schedule.py) defines `is_midday_lull()`, **but** neither [`BaseSuperstructure`](file:///Users/yorha/Documents/Trading%20Stuff/execution/superstructures/base_superstructure.py) nor [`ColumnarSimEngine`](file:///Users/yorha/Documents/Trading%20Stuff/simulation/columnar_sim_engine.py) yet wires runtime `enabled`/`allow_exits`/`exempt_strategies`/`exempt_tracks` enforcement.
- **Target Design**: Enforce unified runtime parity across Live, Paper, Paper-Delayed, and Columnar Simulation when `midday_freeze.enabled = true`, while exempting configured strategies (e.g., `mean_reversion`) and keeping active trailing exits unblocked (`allow_exits=true`).

### 4. Optimization of Per-Track Parameters (LP / MILP + Fast Surrogate Search)
- **Portfolio Allocation Layer (`scipy.optimize.linprog` / HiGHS)**: Using historical multi-day track returns from Batch Reports (`TASKS_DONE.md`), optimize capital allocation weights $w_k$ across tracks and intraday time buckets subject to drawdown / CVaR and daily exposure bounds.
- **Signal-Decoupled Exit Parameter Optimization**: Extract fixed post-entry option depth slices `[t_0..EOD: bid(t), ask(t)]` into compact NumPy arrays so evaluating candidate $(\text{sl\_pct}, \text{target\_pct}, \text{ratchet\_trigger}, \text{stagnation\_sec}, \text{decay\_rate})$ across hundreds of entries takes `< 5ms`, guarded strictly by **Walk-Forward Cross-Validation** and **Parameter Stability Neighborhoods**, exporting winning $\theta^*$ as a derived config profile (#2).

### 5. Lock-Free Staged → Master Trade Journal Pipeline (`recordings/YYYY-MM-DD/journal/`)
- *(Standardized IST logging is complete in `TASKS_DONE.md`.)*
- **Remaining Pipeline**:
  1. During market hours: each `exec_<mode>_<track>` process writes lock-free to `recordings/YYYY-MM-DD/journal/.staging/journal_<mode>_<track>.jsonl`.
  2. On exit / `runner.py post-market`: atomically merge into `master_trades.jsonl` (deduplicated by `(trade_id, event, timestamp)`) + normalized summary Parquet/JSON.
  3. Update unified journal reader (#5 in Part 4) to read seamlessly from both `master_trades.jsonl` and active `.staging/` files.

### 6. Hardening the Test Suite & Eliminating Live Process Interference
- **Hard Sandbox Guard in Production Constructors**: When `TRADING_TEST_MODE=1`, raise `RuntimeError` immediately if any test attempts to bind production `/tmp/*.ipc`, `shm_ohlc_221`, or `logs/active_positions.json`.
- **Shared Isolated Test Fixture (`tests/helpers.py`) & `ResourceWarning` Purge**: Provide unique temp/IPC/`shm` fixtures and close all ZMQ sockets/contexts + file descriptors cleanly (specifically fixing the remaining `ResourceWarning: unclosed file '/tmp/test_scoring_shm.shm'` in [`test_scoring_engine_3_0.py`](file:///Users/yorha/Documents/Trading%20Stuff/tests/strategies/test_scoring_engine_3_0.py)).
- **End-to-End Integration & Schema Coverage (`F8-01` / `S5-01`, `S5-02`, `S5-04`)**: Populate currently empty [`tests/integration/`](file:///Users/yorha/Documents/Trading%20Stuff/tests/integration/__init__.py) with a mock `FeedHandler -> CandleManager -> ScoringEngine3 -> RMSService -> PaperSuperstructure` pipeline test, add `ConfigManager` schema/type tests, add canonical candle-pattern regression fixtures for `ScoringEngine3`, and cover `freeze`/`unfreeze`/`stop-live`, `MarketSchedule` runtime freeze, `CompositeTrack` sub-track recovery, and `MockGrowwGateway` fault injection.

### 7. Ensure Forward `Nifty 50` & `India VIX` Recording in `equity_ticks.parquet`
- **Observation (`2026-11-26`)**: Sessions from `2026-11-18` and `2026-11-26` contain the `215` F&O cash equities without `Nifty 50` (`NSE_INDEX:Nifty 50`), so Batch Regime analytics currently uses its self-contained 5m F&O synthetic basket + breadth classifier. Verify `NSE_INDEX:Nifty 50` (and India VIX if subscribed) flows cleanly through `TICK.EQ` into [`MarketRecorder`](file:///Users/yorha/Documents/Trading%20Stuff/core/recorder/market_recorder.py) so direct index overlay works automatically on future recordings.

### 8. Delayed Mode Execution Parity: Signal-Anchored Targets vs. Fill-Anchored Stop-Losses
- **Verified Gap (`2026-12-02`)**: Currently [`BaseTrack.on_order_result()`](file:///Users/yorha/Documents/Trading%20Stuff/common/tracks/base_track.py#L622-L643) overwrites **both** `trade.target_price` (`result.fill_price * (1 + t_pct)`) and `trade.stop_loss` (`result.fill_price * (1 - s_pct)`) off the delayed fill price. Likewise, [`FastMomentumTrack.evaluate_exit_rules()`](file:///Users/yorha/Documents/Trading%20Stuff/common/tracks/fast_momentum.py#L64) decays `target_price` from updated `trade.entry_price`, and [`ColumnarSimEngine._run_direct_option_simulation()`](file:///Users/yorha/Documents/Trading%20Stuff/simulation/columnar_sim_engine.py#L1294-L1295) computes `target_d` off `delayed_ask`.
- **Target Design**:
  1. Keep `trade.target_price` anchored to the **initial signal-time Ask** (`trade.entry_ask * (1.0 + t_pct)`, with `FastMomentum` time decay anchored consistently to signal expected peak) while anchoring `trade.stop_loss` strictly to **`result.fill_price * (1.0 - s_pct)`** (actual fill slippage exposure).
  2. Add a **stale-chase guard** for `paper_delayed` / `live` fills: if fill slippage consumes too much of the remaining move (`fill_price >= signal_target` or remaining `(signal_target - fill_price) / fill_price` falls below a charge-covering minimum buffer), reject/abort chasing instead of entering a negative-EV trade.
  3. Audit `BaseTrack.exit_trade()` capital release alongside `DelayedSuperstructure` `capital_delta` commits (`trade.entry_ask` vs actual `fill_price * quantity` committed).

### 9. Live UI Telemetry Display Quirk: `Current Budget` Fallback When Available Cash Hits `0`
- **Verified Root Cause (`2026-12-04`)**: Actual execution sizing in [`BaseTrack.available_capital`](file:///Users/yorha/Documents/Trading%20Stuff/common/tracks/base_track.py#L170-L176) (`allocated_capital + realized_pnl - committed_capital`) and backend cash calculation in [`LiveService`](file:///Users/yorha/Documents/Trading%20Stuff/web/live_service.py#L509-L511) (`current_budget = round(max(0.0, start_budget + (gross_pnl - brokerage) - open_committed), 2)`) **never** add unrealized MTM to available budget (`total_equity = round(start_budget + net_pnl, 2)` is tracked separately).
- **Pure UI Display Bug**: In [`web/static/js/live_tab.js:149`](file:///Users/yorha/Documents/Trading%20Stuff/web/static/js/live_tab.js#L149), `const currentBudget = trStats.current_budget || (startBudget + trStats.net_pnl);` treats numeric `0` (`current_budget === 0.0` when capital is fully deployed) as falsy and falls back to `startBudget + trStats.net_pnl` (which includes `mtm_pnl`), temporarily displaying unrealized gains inside the `Current Budget` column. Fix with nullish coalescing (`trStats.current_budget ?? ...`) — and note `LiveService` also deducts open `entry_charges` from `current_budget` (`live_service.py:510`).

---

## Part 2 — Groww Live Execution Audit & Mock Broker Sandbox

Before allocating real capital to [`LiveSuperstructure`](file:///Users/yorha/Documents/Trading%20Stuff/execution/superstructures/live.py), fix and stress-test the remaining broker-layer hazards:

0. **Mandatory Live Safety Guards (`F4-01`/`S1-01`, `S1-04`, `S1-03`)**:
   - Keep `"enable_circuit_breaker": false` intentional for `paper`/`sim` runs (`strategies.json`), **but enforce `self.risk_mgr.enable_circuit_breaker = True` with a `CRITICAL` warning inside `LiveSuperstructure.__init__()`** so live trading never runs without a daily loss halt.
   - Fail loudly (`RuntimeError`) in `LiveSuperstructure.__init__()` if `live_confirmed=True` and `self.groww_client is None`, and return an explicit error result in `submit_order()` if `groww_client` is missing rather than logging a synthetic fill.
1. **Multi-Process State File Collision (Severe Architectural Risk)**: Under `runner.py start --mode live`, each track launches in its own OS process (`exec_live_<track>`), yet every `LiveSuperstructure` shares `logs/live_positions_state.json`, polls `reconcile_broker_positions()` against the same Groww account, and writes `logs/live_trades.csv` concurrently. Partition state per process or funnel all live broker calls through a single centralized **`GrowwOrderGateway`** ZeroMQ process.
2. **Upstox Token vs Groww `trading_symbol` Mismatch**: Map Upstox numeric/exchange tokens (`NSE_FO|43210`) cleanly to verified Groww `trading_symbol` strings (`RELIANCE26NOV2500CE`) via `groww_instruments` validation at `prepare` step.
3. **Verified Groww SDK Contract & API Limits**: Validate all `growwapi.GrowwAPI` signatures, enum values (`COMPLETE`, `OPEN`, `TRIGGER_PENDING`, etc.), and API rate limits against the installed SDK version.
4. **Resting SL Order Type & `0.05` Tick Rounding**: Enforce strict `0.05` INR tick rounding on `price` and `trigger_price` and protective slippage limit buffers on `SL` orders.
5. **Naked Position Hazard if Resting SL Attachment Fails**: Add immediate retry with backoff -> emergency market square-off fallback -> operator freeze + critical alert if `_place_resting_sl_order()` fails after `BUY` fill.
6. **Partial Fills & NSE Freeze Quantity Splitting**: Anchor resting SL quantity strictly to broker `filled_quantity` and slice quantities exceeding NSE `freeze_qty`.
7. **Token Expiry & Clock Sync**: Strictly separate `api_key` from daily TOTP `access_token` (`live.py:110` fallback), validate session on startup, and ensure EOD square-off uses IST consistently.
8. **Dedicated Groww Mock Broker Sandbox (`MockGrowwGateway` / `runner.py mock-broker`)**: Simulate live depth fills against `quotes_stream.ipc`, `TRIGGER_PENDING` resting SLs, 25-modification cap, `0.05` tick validation, and fault injection (401 expiry, 5s timeout idempotency, manual mobile closes).

---

## Part 3 — Scoring Engine Refinements & New Alpha Strategies

### A. Remaining Structural Refinements to `ScoringEngine3`
> *Note*: `min_candle_elapsed_sec = 15s`, Top-25% pole breakout buffer (`flag_pole_buffer_pct = 0.25`), `0.45%` 3-bar expansion (`pure_3bar_expansion_pct`), and the `2.0x` ATR-vs-Spread edge gate (`passes_atr_spread_gate`) were promoted in `E10_W3_CAP3` (`TASKS_DONE.md`) and pruned below.

1. **2-Candle Contraction OLS Slope Clamping & VCP Compression Check**: In [`strategies/momentum/scoring_engine.py`](file:///Users/yorha/Documents/Trading%20Stuff/strategies/momentum/scoring_engine.py#L379-L422), 2-bar `np.polyfit` slopes can project triggers too loose or unreachable; clamp OLS slope `m <= 0` for bull flags (`>= 0` for bear flags) and gate contraction range vs ATR (`contr_range <= 0.8 * ATR`).
2. **Configurable Timeframe Beyond 5m (`300.0`s)**: Parameterize hardcoded `300.0` divisors (`scoring_engine.py:387,430,484`) via config/macro `BAR_DURATION_SEC` to support 3m / 5m / 15m A/B tests.
3. **Opening Gap vs Continuous Bar Contamination (`bar_idx == 0`) & Early `ATR == 0` Guard (`S4-05`)**: Separate opening `09:15–09:20` bar baseline volume, guard `ATR` against overnight auction gap distortions, and evaluate skipping `bar_idx < 3` when `atr == 0.0` instead of falling back to `max(1.0, H - L)`.

### B. New Alpha Strategies Backtestable Against Our 12+ Recorded Parquet Sessions (`2026-11-09` to `2026-11-26`)
1. **Midday VWAP Mean-Reversion / Exhaustion Fade (`11:30–13:30` Specialist)**: Fade extreme VWAP extensions (`> 1.8 sigma` / `2.5 * ATR`) showing climactic volume (`rVOL >= 2.5x`) and anti-CLV wick rejection during `CHOPPY_RANGE` regimes on `ITM1` options.
2. **Opening Range Compression Breakout & Trap Reclaim (`09:25–10:30` IST)**: Trade tight opening 15m coils (`OR_width < 0.65 * Daily ATR`) or failed ORB sweeps reclaiming VWAP.
3. **Cross-Sectional Relative Strength Leader / Laggard Dispersion**: Rank the 215 F&O equities live by normalized return vs basket median, restricting `CE` entries to top-decile leaders and `PE` entries to bottom-decile laggards.
4. **Option-Microstructure & 5-Level Orderbook Imbalance / Expiry Mode**: Exploit recorded 5-level `bids`/`asks` arrays for depth imbalance filtering and tighter expiry-day strike/depth constraints (`ATM` / `ITM1`).

---

## Part 4 — Codebase Efficiency, Hardening & Operational Lifecycle

> *Note*: Part 4 Item 1 (`FeedHandler` Half-Open Socket Detection, Startup Retry & Unbuffered Reconnect Logging), `_run_direct_option_simulation` capital parity (`MED-08`), cross-system config propagation, and `FeedHandler._active_ws` cleanup (`DEAD-001`) were completed and logged in [`TASKS_DONE.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/TASKS_DONE.md).

### 1. Fast Shard-Based `MarketRecorder`, Explicit Collation CLI & Web UI Tasks Tab
- Replace the $O(N^2)$ `read_parquet + pl.concat + rewrite` loop in [`MarketRecorder`](file:///Users/yorha/Documents/Trading%20Stuff/core/recorder/market_recorder.py#L163-L214) (`MED-04`) with `<5ms` immutable part-file shards (`*_part_0001.parquet`) collated cleanly on exit / `runner.py collate --date YYYY-MM-DD`, plus a **Web UI Tasks Tab** exposing pre-market and post-market actions.

### 2. Streamlined `ColumnarSimEngine` Internal Layout & Warm Workers
- *Remaining after `4761ebb` / `96f0c51`*: Replace the ~10,000 `partition_by` sub-DataFrames + ~60,000 NumPy array allocations in [`_build_options_index`](file:///Users/yorha/Documents/Trading%20Stuff/simulation/columnar_sim_engine.py#L438-L494) with a single sort + 6 flat contiguous NumPy arrays indexed by `(start_idx, end_idx)` slice bounds; remove duplicate `ITM`/`ITM1` & `OTM`/`OTM1` lookups (`5` binary searches vs `7`); convert per-tick `datetime.fromtimestamp()` calls in the inner loop to integer IST epoch math; and reuse shared memory buffers across Web UI worker runs.

### 3. `CandleManager`, `ScoringEngine3`, `BaseTrack` & `LiveService` Hot-Path Speedups
- **`CandleManager`**: Precompute `(221, 75)` 5m baseline volume sums at `__init__`, replace per-tick `datetime` creation with integer IST arithmetic, and cache `raw_token -> sym_idx`.
- **`ScoringEngine3`**: Track `last_seen_seq[idx]` per symbol to skip unchanged SHM rows (~80–95% of 200 Hz idle spin work) and cache recent-pole flags across bars.
- **`BaseTrack` & Superstructures**: Maintain `O(1)` `trades_by_token` / `trades_by_underlying` indices, attach read-only to `shm_ohlc_221` for underlying equity LTP updates instead of empty `QuotesBroker` equity subscriptions, and evaluate an optional per-mode multi-track worker mode.
- **`LiveService` & WebSocket Transport**: Tail journals incrementally via byte offsets instead of re-reading from byte `0`, coalesce parquet LVC fallback into one cooldown-gated `group_by("token").last()`, and skip idle WebSocket JSON broadcasts via a lightweight `state_version` hash.

### 4. Canonical Shared Helpers, Exception Hygiene & Modular `cli/`
- **Single Canonical Strike Resolver (`common/options/strike_resolver.py`)**: Deduplicate strike lookup/liquidity gates across `RMSService` and `ColumnarSimEngine` with strict zero-fabrication enforcement.
- **Single Canonical Journal Reader (`common/journals/reader.py`)**: Unify journal folding across `BaseSuperstructure`, `LiveService`, `HistoricalService`, and `runner.py report`.
- **Promote Private Factory Helpers & Shared `SimDiskCache` Read Locking (`F8-03`/`S5-03`, `F5-02`)**: Expose public `get_enabled_tracks_spec`, `get_momentum_config`, and `parse_composition` in [`factory.py`](file:///Users/yorha/Documents/Trading%20Stuff/common/tracks/factory.py) for `sim_disk_cache.py`, and acquire shared `fcntl.flock(LOCK_SH)` around `.dat` slot reads alongside `LOCK_EX` writes.
- **Core Feed, CandleManager, RMS & Startup Safety (`F1-02`/`S1-05`, `F2-01..04`, `F3-03..04`, `F7-01..02`)**:
  - `FeedHandler`: write `mode: "poll"` into `feed_status_file` when `_run_poll_stream()` activates, add per-connection reconnect jitter/stagger (`S1-05`), make auth retry backoff config-driven (`F7-04`), and warn cleanly if `fcntl` is unavailable (`F8-05`).
  - `CandleManager`: add `zmq.RCVHWM = 200000` on `feed_equity.ipc` SUB (`F2-02`), guard/warn on `len(symbol_to_index) != NUM_SYMBOLS` (`F2-04`/`S1-06`), warn if `data/index/index.json` `mtime` advances mid-session (`F2-01`/`S2-03`), and log resolved `abspath` for data files at startup (`F2-03`/`S3-04`).
  - `RMSService`: persist `_daily_symbol_counts` across mid-session restarts (`logs/rms_daily_counts_<date>.json`, `F3-03`/`S1-02`), and roll Thursday `get_current_expiry_tag()` to next week after `15:30` IST (`F3-04`/`S2-02`).
  - Config & Ops: add `ConfigManager.validate()` startup check (`S1-03`/`F7-02`), warn when `authkey` uses `system.json` fallback without `TRADING_IPC_AUTHKEY` (`F7-01`), add `runner.py check` + `/api/health/readiness` (`S3-01`), auto-evict dead PIDs from `logs/pids.json` (`F7-05`/`S3-02`), and batch SHM signal reads of `pids.json` (`S4-02`).
- **Web Async, UI Telemetry & History Persistence (`F6-01..05`, `S3-03`, `S3-05..06`, `S6-02`)**:
  - Run `HealthService._query_ps_metrics()` via `asyncio.to_thread()` / TTL cache (`F6-01`/`S4-01`) and expose SHM-not-ready state in `AlertService` (`F6-05`).
  - Guard `/api/live/ws` against overlapping broadcasts (`F6-03`), add size+mtime check (`F6-02`) and `quote_age_sec` staleness badges in `LiveService` (`S3-03`), show Admin freeze duration (`since_ts`, `S3-05`), bound/persist `SimulationService.runs_history` cleanly (`F6-04`/`S3-06`), and optionally add `/api/health/topology` SVG graph (`S6-02`).
- **Eliminate Silent `except Exception: pass` Handlers & Extract `ipc_utils.py` (`S6-04`)**: Audit and replace silent passes with rate-limited structured logging + atomic per-component health counters, and centralize `cleanup_stale_ipc_sockets()` into `core/common/ipc_utils.py`.
- **Modular `cli/` Package & Macro Constants**: Split `runner.py` commands into `cli/` submodules shared with Web UI Tasks/Admin, hoist remaining domain magic constants (`300.0` in `scoring_engine.py`, `0.05` tick size) to top-level `UPPER_CASE` module macros or `ConfigManager` (charge defaults hoisted to [`core/common/charges.py`](file:///Users/yorha/Documents/Trading%20Stuff/core/common/charges.py)).

---

## Part 5 — Carryover Items from Archived Audit (`2026-11-25_SYSTEM_AUDIT_2_0.md`)

All `CRIT-01..05`, `HIGH-01..07`, and most `MED` items from [`2026-11-25_SYSTEM_AUDIT_2_0.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/audits_and_architecture/2026-11-25_SYSTEM_AUDIT_2_0.md) were resolved and logged in [`2026-11-29_TASKS_DONE.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/daily_logs/2026-11-29_TASKS_DONE.md). Only these targeted low/medium items remain:

| ID | Component | Location | Remaining Action |
|---|---|---|---|
| **MED-03 (p4)** | `QuotesBroker` | [`core/quotes/quotes_broker.py:61`](file:///Users/yorha/Documents/Trading%20Stuff/core/quotes/quotes_broker.py#L61) | Prune evicted / stale option tokens from `self._lvc` periodically so dict cardinality stays bounded across dynamic strike rolls. |
| **MED-09 (rem)** | `CandleService` & `LiveService` | [`candle_service.py:55`](file:///Users/yorha/Documents/Trading%20Stuff/web/candle_service.py#L55), [`live_service.py:49`](file:///Users/yorha/Documents/Trading%20Stuff/web/live_service.py#L49) | Tighten `CandleService` `token OR symbol` filter precedence (`token` match first, fallback `symbol`) and make `LiveService.start()` idempotent if called twice. |
| **DEAD-002..003** | `FeedHandler` | [`core/feed/feed_handler.py`](file:///Users/yorha/Documents/Trading%20Stuff/core/feed/feed_handler.py) | Prune unused imports/helpers left after dual-WebSocket migration (`_active_ws` removed; `_run_poll_stream` intentionally retained for `allow_rest_fallback`). |

---

## Part 6 — Triage of `CLAUDE_AUDIT.md` & `CLAUDE_SUGGESTIONS.md` (`2026-11-28` Review)

Codebase verification (`2026-11-30`) against archived [`2026-11-28_CLAUDE_AUDIT.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/audits_and_architecture/2026-11-28_CLAUDE_AUDIT.md) and [`2026-11-28_CLAUDE_SUGGESTIONS.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/audits_and_architecture/2026-11-28_CLAUDE_SUGGESTIONS.md):

### A. Misunderstandings, False Alarms & Intentionally Rejected Items (Excluded)
| ID | Claim in Claude Review | Verification / Disposition |
|---|---|---|
| **F5-01 / S2-01** | Seed `random` deterministically for `paper_delayed` fill latency | **Rejected by design (`2026-11-29`)**: delayed execution intentionally uses unseeded OS entropy (`random.SystemRandom()`) in [`columnar_sim_engine.py`](file:///Users/yorha/Documents/Trading%20Stuff/simulation/columnar_sim_engine.py) and [`delayed.py`](file:///Users/yorha/Documents/Trading%20Stuff/execution/superstructures/delayed.py); repeatable UI comparisons use `SimDiskCache` + **Cold: Paper Delayed**. |
| **S4-03** | `QuotesBroker` publishes `QUOTE.EQ.<token>` for all 221 underlyings regardless of subscriptions | **False alarm**: [`QuotesBroker.on_tick()`](file:///Users/yorha/Documents/Trading%20Stuff/core/quotes/quotes_broker.py#L158-L176) already gates both equity and option `QUOTE.*` broadcasts strictly on `tok in self.subscribed_tokens`. |
| **F4-04 / S2-04** | `AdaptiveRegime` might remap strikes mid-trade | **Misunderstanding**: `BaseTrack.on_opportunity()` binds option `token` once at entry and locks `trade.metadata["regime_phase"]` at entry; `evaluate_exit_rules()` never switches strikes mid-trade. |
| **F8-04** | `ps -o pid=,pcpu=,rss=,etime=,stat=` silently fails on macOS | **False alarm**: that `ps` flag format in `HealthService._query_ps_metrics()` is POSIX/macOS-compatible (only moving `subprocess.run` off the async loop in `F6-01`/`S4-01` is needed). |
| **F4-05** | `OpeningThrust` cutoff might book `0.0` exit price | Already uses live/heartbeat `bid` / `trade.current_bid` (`zero-fabrication` invariant intentional; zero-bid fallback to LTP is explicitly forbidden). |

### B. Already Covered / Resolved in Current Codebase
| ID | Item | Where Already Covered |
|---|---|---|
| **F3-02 / F8-02** | Scoring config (`15s`, `0.25`, `0.0045`) & `time.sleep(0.005)` | Verified in `ScoringEngine3` & synced in [`SCORING_ENGINE_3_1.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/sys/SCORING_ENGINE_3_1.md). |
| **F4-03** | `QuotesBroker` XPUB/ROUTER HWMs | Verified `SNDHWM=200,000` / `100,000` in [`quotes_broker.py`](file:///Users/yorha/Documents/Trading%20Stuff/core/quotes/quotes_broker.py). |
| **F5-03** | Risk parameters missing from `SimDiskCache` key | Already hashed inside `_normalize_global_settings_for_mode()` in [`sim_disk_cache.py`](file:///Users/yorha/Documents/Trading%20Stuff/web/sim_disk_cache.py#L187-L191). |
| **F5-04** | `shm_sim_ohlc` not PID-scoped | Already PID-scoped (`shm_sim_ohlc_{os.getpid()}`) in [`simulation_service.py`](file:///Users/yorha/Documents/Trading%20Stuff/web/simulation_service.py#L948). |
| **S1-07** | `ProtectedPositionRegistry` stale cross-day cleanup | Already implemented via `_is_position_active_today()` in [`position_registry.py`](file:///Users/yorha/Documents/Trading%20Stuff/core/feed/position_registry.py). |
| **S2-05** | `min_pole_pct` parameter in `ScoringEngine3` | Already implemented on `ScoringEngine3` (`self.min_pole_pct`). |
| **S4-04** | Options indexing optimization in `ColumnarSimEngine` | Superseded by Part 4 Item #2 (single-sort flat NumPy arrays + 5 binary searches). |
| **S6-01** | Rename `Claude audit.md` → `CLAUDE_AUDIT.md` | File already renamed on disk. |

### C. Verified Genuine Gaps Promoted into Roadmap Above
- **Live Safety (`Part 2 #0`, `Part 4 #4`)**: `F4-01`/`S1-01` (force `enable_circuit_breaker=True` in `LiveSuperstructure.__init__`), `S1-04` (fail loudly if `GrowwAPI` is `None` when `live_confirmed=True`), `F7-01` (warn on plaintext `authkey` fallback), `F7-02`/`S1-03` (`ConfigManager.validate()`), `F3-03`/`S1-02` (persist `RMSService._daily_symbol_counts`), `F3-04`/`S2-02` (Thursday post-`15:30` expiry tag rollover).
- **Testing & Hygiene (`Part 1 #6`, `Part 4 #4`)**: `F8-01`/`S5-01` (`tests/integration/test_integration_pipeline.py`), `S5-02`/`S5-04` (config schema & scoring candle-fixture tests), `F8-03`/`S5-03` (promote private `factory.py` helpers for `sim_disk_cache.py`), `F5-02` (shared read lock on `SimDiskCache.get()`), `S6-04` (`core/common/ipc_utils.py`).
- **Core Feed/SHM & Web Observability (`Part 3`, `Part 4 #4`)**: `F1-02`/`S1-05`/`F7-04`/`F8-05`, `F2-01..04`/`S1-06`/`S2-03`/`S3-04`, `S4-02`, `S4-05`, `F6-01..05`/`S3-01..03`/`S3-05..06`/`F7-05`/`S6-02`.
