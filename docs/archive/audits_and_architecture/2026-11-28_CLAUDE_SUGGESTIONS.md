# System Improvement Suggestions

> **Author**: Claude Sonnet 4.6 (Thinking) — Automated Architecture Review
> **Date**: 2026-11-28 (IST)
> **Companion**: [`2026-11-28_CLAUDE_AUDIT.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/audits_and_architecture/2026-11-28_CLAUDE_AUDIT.md) (archived after `2026-11-30` triage into `docs/live/IMPROVEMENTS.md`)
> **Scope**: Workflow efficiency, system resilience, observability, and production robustness improvements derived from full codebase inspection
> **Status**: Living document — update as suggestions are implemented or superseded

---

## Overview

This document categorises 30 concrete improvement suggestions across six themes. Each suggestion includes a rationale grounded in observed code behaviour, an implementation sketch, and an estimated complexity. Items are ranked within each theme by impact.

| Theme | Count | Highest Impact |
|-------|-------|----------------|
| [1. Resilience & Fault Tolerance](#1-resilience--fault-tolerance) | 7 | Circuit breaker enforcement, RMS state persistence |
| [2. Signal Quality & Alpha Fidelity](#2-signal-quality--alpha-fidelity) | 5 | Sim fill reproducibility, Thursday expiry edge |
| [3. Observability & Operational Workflow](#3-observability--operational-workflow) | 6 | Unified dashboard metrics, startup validation |
| [4. Performance & Latency](#4-performance--latency) | 5 | Async health probe, SHM consumer pool |
| [5. Testing & Verification](#5-testing--verification) | 4 | Integration pipeline test, config schema tests |
| [6. Developer Experience & Code Hygiene](#6-developer-experience--code-hygiene) | 4 | Private API promotion, doc sync tooling |

---

## 1. Resilience & Fault Tolerance

### S1-01 — Enforce Circuit Breaker for Live Mode at Process Level

**Problem**: `config/strategies.json` explicitly sets `"enable_circuit_breaker": false`. `BaseSuperstructure` reads this and passes it to `ModeRiskManager`. Live mode therefore has no automatic halt on hitting the daily loss limit. This is an unconditional production risk.

**Suggestion**: Override the config value inside `LiveSuperstructure.__init__()` unconditionally:

```python
# In execution/superstructures/live.py, after super().__init__():
if not self.risk_mgr.enable_circuit_breaker:
    _logger.critical(
        "[LIVE_RMS] Circuit breaker is DISABLED in config. "
        "Forcing enable for live mode. Set enable_circuit_breaker=true in strategies.json."
    )
    self.risk_mgr.enable_circuit_breaker = True
```

Separately, change `config/strategies.json` to `"enable_circuit_breaker": true`. The soft override in code acts as a safety net if config is misconfigured again. The log will alert you either way.

**Complexity**: Low — 2-line change + config edit.

---

### S1-02 — Persist RMS Daily Alert Cap Across Process Restarts

**Problem**: `RMSService._daily_symbol_counts` is an in-memory dict. On crash and restart mid-session, the per-symbol alert cap resets to zero, allowing more than the configured 3 alerts per symbol per day.

**Suggestion**: On every cap increment, atomically write a sidecar file:

```python
# In core/rms/rms_service.py
def _persist_daily_counts(self) -> None:
    today = date.today().isoformat()
    path = f"logs/rms_daily_counts_{today}.json"
    tmp = f"{path}.tmp.{os.getpid()}"
    with open(tmp, "w") as f:
        json.dump({str(k): v for k, v in self._daily_symbol_counts.items()}, f)
    os.replace(tmp, path)

def _load_daily_counts(self) -> None:
    today = date.today().isoformat()
    path = f"logs/rms_daily_counts_{today}.json"
    if os.path.exists(path):
        with open(path, "r") as f:
            raw = json.load(f)
        self._daily_symbol_counts = {eval(k): v for k, v in raw.items()}
```

Call `_load_daily_counts()` at startup and `_persist_daily_counts()` after each count increment. The file is naturally date-scoped — yesterday's file is ignored.

**Complexity**: Low — ~30 lines, no new dependencies.

---

### S1-03 — Add a Startup Validation Gate

**Problem**: If `config/strategies.json`, `config/execution.json`, or `config/tracks/*.json` contain schema errors (wrong type, missing required key, out-of-range value), the error surfaces deep inside a component at runtime — not at startup. A misconfigured `max_spread_pct: "3%"` (string instead of float) causes a silent type error in `RMSService` on the first alert.

**Suggestion**: Add a `validate()` method to `ConfigManager` that runs at the top of `runner.py` before any process is launched:

```python
def validate(self) -> List[str]:
    errors = []
    scoring = self.get_scoring_config()
    if not (0.0 < float(scoring.get("min_candle_elapsed_sec", 0)) <= 300):
        errors.append("scoring_engine_3_0.min_candle_elapsed_sec must be in (0, 300]")
    risk = self.get_risk_config()
    if float(risk.get("max_spread_pct", 0)) <= 0:
        errors.append("risk.max_spread_pct must be > 0")
    # ... etc.
    return errors

# In runner.py main():
errs = get_config_manager().validate()
if errs:
    for e in errs: logger.critical(f"CONFIG ERROR: {e}")
    sys.exit(1)
```

**Complexity**: Medium — requires enumerating all critical config keys, but straightforward.

---

### S1-04 — Harden Live Superstructure Against Groww SDK Unavailability

**Problem**: `LiveSuperstructure.__init__` tries to instantiate `GrowwAPI(access_token)`. If this raises, the exception is caught, logged as `WARNING`, and the superstructure continues with `self.groww_client = None`. The subsequent `submit_order()` call will then silently no-op (or raise `AttributeError` on `None.place_order()`), booking a journal entry but placing no real broker order.

**Suggestion**: Change the severity and add a hard guard:

```python
if self.groww_client is None and self.live_confirmed:
    _logger.critical(
        "GrowwAPI client failed to initialize but live_confirmed=True. "
        "Cannot proceed — no broker connectivity. Aborting."
    )
    raise RuntimeError("GrowwAPI client unavailable in live mode.")
```

Additionally, add a connectivity test in `submit_order()` before every live order:

```python
if not self.groww_client:
    _logger.error(f"[LIVE] No Groww client — cannot place order for {request.instrument_token}")
    return OrderResult(status="ERROR", ...)
```

**Complexity**: Low — defensive guard additions.

---

### S1-05 — Feed Handler Reconnection Back-Off Jitter

**Problem**: Both WebSocket connections use the same reconnection logic. If the Upstox server temporarily rejects connections (rate-limit, maintenance), both connections retry simultaneously with the same backoff period, amplifying the load on the endpoint and hitting the same rate-limit window together.

**Suggestion**: Add per-connection jitter to the reconnection delay:

```python
# In _ws_connection_worker():
base_backoff = min(30.0, 2 ** conn.reconnect_count)  # Exponential cap at 30s
jitter = random.uniform(0, base_backoff * 0.3)  # +/- 30% jitter
await asyncio.sleep(base_backoff + jitter + conn.conn_id * 2.0)  # Stagger by conn_id
```

This staggers reconnections by 2 seconds per connection ID and adds random jitter, preventing both connections from hammering the auth endpoint simultaneously.

**Complexity**: Low — 3-line change.

---

### S1-06 — CandleManager Universe Size Mismatch Guard

**Problem**: `NUM_SYMBOLS = 221` is a compile-time constant in `shm_layout.py`. If `data/filtered.csv` is regenerated with a different number of rows (e.g., after an NSE F&O rebalancing), `CandleManager` loads the new universe into `symbol_to_index` but writes to a fixed-size SHM segment sized for 221 symbols. If the new count exceeds 221, `self.candles[idx, bar_idx]` raises `IndexError`. If it's less, the trailing slots contain stale zeros.

**Suggestion**: Add an assertion at CandleManager startup and a config-driven `universe_size`:

```python
n = len(self.symbol_to_index)
if n > NUM_SYMBOLS:
    raise RuntimeError(
        f"Universe CSV has {n} symbols but SHM is sized for {NUM_SYMBOLS}. "
        f"Update NUM_SYMBOLS in shm_layout.py and re-deploy."
    )
if n < NUM_SYMBOLS:
    logger.warning(
        f"Universe has {n} symbols, SHM sized for {NUM_SYMBOLS}. "
        f"Trailing {NUM_SYMBOLS - n} slots will be unused zeros."
    )
```

Long-term: make `NUM_SYMBOLS` derived from `config/system.json` `universe_size` rather than hardcoded.

**Complexity**: Low (assertion) → Medium (config-driven).

---

### S1-07 — Position Registry Cross-Process Stale Entry Cleanup

**Problem**: `ProtectedPositionRegistry` persists to `logs/active_positions.json`. If a paper-mode process crashes after entry but before exit, the trade token remains protected indefinitely — it is never unregistered because the process that would call `register_closed_position()` is dead. On the next session, `FeedHandler` will keep subscribing to this stale contract, burning subscription capacity.

**Suggestion**: Add a session-date expiry to each registry entry:

```python
# In register_open_position():
entry["session_date"] = date.today().isoformat()

# In _load_registry():
today = date.today().isoformat()
self._positions = {
    k: v for k, v in raw.items()
    if v.get("session_date") == today  # Drop cross-day stale entries
}
```

This ensures that any position not closed on the same calendar day is automatically evicted from protection on the next startup. For multi-day hold strategies, replace with an explicit expiry timestamp instead.

**Complexity**: Low — 5-line change to registry load/save logic.

---

## 2. Signal Quality & Alpha Fidelity

### S2-01 — Deterministic Fill Simulation for Reproducible Backtesting

**Problem**: `ColumnarSimEngine` uses `random.uniform(min_delay_ms, max_delay_ms)` to generate fill latency for `paper_delayed` mode without seeding `random`. Two identical runs with the same parameters produce different PnL because fill timing randomly straddles different quote ticks.

**Suggestion**: Derive the random seed from the run parameters to make results deterministic:

```python
# In ColumnarSimEngine.__init__():
import hashlib
seed_str = f"{session_date}_{','.join(sorted(tracks))}_{min_delay_ms}_{max_delay_ms}"
self._rng = random.Random(int(hashlib.md5(seed_str.encode()).hexdigest(), 16) % (2**32))

# In SimDelayedExecutionContext.submit_order():
delay_sec = self._rng.uniform(self.min_delay_ms, self.max_delay_ms) / 1000.0
```

Pass `self._rng` through to `SimDelayedExecutionContext`. Same parameters always produce identical trade sequences — essential for meaningful A/B comparisons between track configurations.

**Complexity**: Low — seed injection into existing `random` calls.

---

### S2-02 — Thursday Expiry Tag Rollover After Market Close

**Problem**: `get_current_expiry_tag()` returns today's date if called on Thursday (`days_ahead = 0`). After 15:30 on expiry Thursday, all F&O contracts for that expiry are settled and de-listed. Any RMS process still running (e.g., during post-market testing or if the system is shut down slowly) will generate strike symbols with the now-expired expiry tag, which QuotesBroker will find in its LVC from the last tick of the day — but these won't have live quotes tomorrow.

**Suggestion**: Roll to the next Thursday if past market close:

```python
def get_current_expiry_tag(ref_date: Optional[date] = None, ref_time: Optional[time] = None) -> str:
    d = ref_date or date.today()
    t = ref_time or datetime.now(IST).time()
    days_ahead = (3 - d.weekday()) % 7
    # On Thursday after 15:30, roll to next week's expiry
    if days_ahead == 0 and t >= time(15, 30):
        days_ahead = 7
    thursday = d + timedelta(days=days_ahead)
    return f"{thursday.day:02d}{thursday.strftime('%b').upper()}"
```

**Complexity**: Very Low — 3-line change.

---

### S2-03 — rVOL Baseline Mtime Staleness Warning

**Problem**: `CandleManager` loads `data/index/index.json` once at startup. During pre-market, `volume_index.py` regenerates this file. If CandleManager is started before the new index is written (or if someone re-runs volume indexing mid-session), the running CandleManager holds the old 30-day baseline, causing all rVOL readings to be computed against stale historical medians for the rest of the session. There is no warning.

**Suggestion**: Record the `mtime` of the index file at load time and check it periodically:

```python
# In CandleManager.__init__():
self._baseline_mtime = os.path.getmtime(self.baseline_file) if os.path.exists(self.baseline_file) else 0.0

# In the main loop (e.g., every 60 seconds):
current_mtime = os.path.getmtime(self.baseline_file) if os.path.exists(self.baseline_file) else 0.0
if current_mtime > self._baseline_mtime + 1.0:
    logger.warning(
        f"Volume baseline file '{self.baseline_file}' has been updated on disk "
        f"(mtime {current_mtime:.0f} > loaded {self._baseline_mtime:.0f}). "
        f"Restart CandleManager to pick up new baseline."
    )
    self._baseline_mtime = current_mtime  # Suppress repeat warnings
```

**Complexity**: Very Low — 5-line periodic check.

---

### S2-04 — Adaptive Regime Track — Confirm Entry-Only Moneyness Selection

**Problem**: `AdaptiveRegimeTrack` and `AdaptiveRegimeRatchetTrack` are documented as dynamically switching between ATM (morning/afternoon) and ITM1 (midday). It is currently unclear — from both the spec and the code comments — whether this switch applies only at entry (new opportunities after 11:00 select ITM1) or also mid-trade (an open ATM position from 10:55 is somehow re-mapped to ITM1 at 11:00).

**Suggestion**: Add an explicit code comment to `on_opportunity()` and `on_tick()` in both track classes making this invariant explicit:

```python
# on_opportunity(): moneyness is selected at trade ENTRY based on current wall-clock regime.
# on_tick(): exit rules evaluate using the ENTRY moneyness — no mid-trade strike remapping.
# A trade opened at 10:55 as ATM remains ATM through its full lifecycle regardless of regime shifts.
```

This prevents any future contributor from accidentally implementing mid-trade strike switching, which would require a complex close-and-reopen that isn't implemented in the broker layer.

**Complexity**: Very Low — documentation-only change.

---

### S2-05 — Add `min_pole_pct` Validation to Scoring Engine Early Gates

**Problem**: `ColumnarSimEngine` accepts a `min_pole_pct` parameter (minimum percentage height of a flag pole for the alert to be valid) and passes it to track evaluation. However, the live `ScoringEngine3.evaluate_universe()` has no equivalent gate — there is no minimum pole height threshold enforced before dispatching alerts. This creates a simulation/live divergence: the sim may filter out small-pole setups that the live engine dispatches.

**Suggestion**: Add `min_pole_pct` to `ScoringEngine3`'s constructor (config-driven, default 0 to maintain current behaviour) and apply it in `_check_flag_breakout()`:

```python
# In ScoringEngine3.__init__():
self.min_pole_pct = float(scoring_cfg.get("min_pole_pct", 0.0))

# In _check_flag_breakout():
pole_pct = pole_height / max(1.0, pole_low)
if self.min_pole_pct > 0.0 and pole_pct < self.min_pole_pct:
    continue  # Pole too small
```

Also add `min_pole_pct` to `config/strategies.json` with a calibrated value (e.g., `0.003` for 0.3%) derived from the existing simulation hypothesis reports.

**Complexity**: Low — 5-line change + config key.

---

## 3. Observability & Operational Workflow

### S3-01 — Unified Pre-Session Readiness Checklist

**Problem**: The pre-market pipeline has 5 steps (`master`, `filter`, `volume`, `manifest`, `cleanup`) run via either `runner.py prepare` or the Admin Ops UI. There is no single command or health check that tells the operator whether all pre-market prerequisites are satisfied before starting Core. An operator might start Core without realising the subscription manifest is from two days ago.

**Suggestion**: Add a `runner.py check` command and a `/api/health/readiness` endpoint that inspects:

```
✅  data/filtered.csv           — mtime today (or warn if older)
✅  data/manifest/subscription_manifest.json — mtime today
✅  data/index/index.json       — mtime within 24h
✅  config/strategies.json      — enable_circuit_breaker == true
✅  GROWW_ACCESS_TOKEN env var   — present and non-empty (live mode only)
✅  TRADING_IPC_AUTHKEY env var  — present and non-empty
✅  .venv/                      — virtualenv exists and importable
```

Output as a coloured checklist in the CLI and as a JSON payload in the API, surfaced as a persistent banner in the Admin Ops UI before any Core start button is enabled.

**Complexity**: Medium — ~80 lines, new CLI subcommand + API endpoint.

---

### S3-02 — Stale PID Eviction from `pids.json`

**Problem**: `logs/pids.json` retains entries for processes that crashed or were killed without calling `runner.py stop`. On next startup, `HealthService` immediately shows these stale PIDs as `DEAD` (RED health), requiring the operator to manually investigate before confirming it's safe.

**Suggestion**: Add a `--cleanup-pids` flag to `runner.py` (or run it automatically at the start of every `runner.py core` command) that evicts dead PIDs:

```python
def cleanup_stale_pids(pids_file: str = "logs/pids.json") -> int:
    pids = load_pids(pids_file)
    alive = {role: info for role, info in pids.items() if is_pid_alive(info.get("pid", 0))}
    n_removed = len(pids) - len(alive)
    if n_removed > 0:
        save_pids(pids_file, alive)
        logger.info(f"Evicted {n_removed} stale PID entries from {pids_file}.")
    return n_removed
```

Call this at the top of `runner.py core`, `runner.py start`, and `runner.py web`. The HealthService then correctly shows GREEN until a process actually dies during the session.

**Complexity**: Low — ~20 lines + call sites.

---

### S3-03 — Per-Track MTM Latency Metric in Live Dashboard

**Problem**: The Live Dashboard surfaces `MTM INR` and `P&L %` per open position, but there is no timestamp showing how stale the quote is. During market microstructure events (auction, circuit filter, halt), the LVC may hold a quote that is 10–60 seconds old. The UI shows an apparently live P&L with no staleness indicator.

**Suggestion**: Add a `quote_age_sec` field to every open position entry in the WebSocket `LIVE_UPDATE` payload:

```python
# In web/live_service.py, when constructing position dicts:
q = self._lvc.get(token, {})
quote_ts = q.get("timestamp", 0.0)
quote_age = max(0.0, now_ts - quote_ts) if quote_ts > 0 else None
position["quote_age_sec"] = round(quote_age, 1) if quote_age is not None else None
```

In the UI, render a subtle amber indicator if `quote_age_sec > 5.0` and a red flash if `quote_age_sec > 30.0`. This immediately tells the operator when a position's MTM is untrustworthy.

**Complexity**: Low backend (5 lines) + Medium UI (staleness badge, ~30 CSS/JS lines).

---

### S3-04 — Startup Absolute Path Logging for All Data Files

**Problem**: `CandleManager`, `RMSService`, `FeedHandler`, and `ColumnarSimEngine` all load critical files (`filtered.csv`, `subscription_manifest.json`, `index.json`) with relative paths. If any process is started from the wrong working directory, it silently uses a default empty state with no error. The log says `"Loading universe..."` but doesn't say which file was actually opened.

**Suggestion**: Log the resolved absolute path at INFO level for every data file load:

```python
# Pattern to apply consistently:
abs_path = os.path.abspath(self.universe_csv)
logger.info(f"Loading F&O universe from: {abs_path}")
if not os.path.exists(abs_path):
    raise FileNotFoundError(f"Universe CSV not found: {abs_path}")
```

Apply to: `CandleManager._load_universe()`, `RMSService._load_universe()`, `RMSService._load_options_map()`, `FeedHandler.__init__()` manifest load, `ColumnarSimEngine._load_manifest_catalog()`.

**Complexity**: Very Low — 2-line pattern, 5–6 call sites.

---

### S3-05 — Admin Ops: Show Freeze Duration in UI

**Problem**: `set_freeze_state()` writes a human-readable timestamp into the flag file content but the Admin Ops UI only shows whether a mode is frozen or unfrozen, not for how long. During a live session freeze, the operator has no UI feedback on how long trading has been halted.

**Suggestion**: Read the flag file content in `get_freeze_status()` and return the freeze timestamp:

```python
def get_freeze_status(logs_dir: str = "logs") -> Dict[str, Any]:
    status = {}
    for m in ["all"] + list(ALL_EXECUTION_MODES):
        flag = os.path.join(logs_dir, f".freeze_{m}" if m != "all" else ".freeze_all")
        if os.path.exists(flag):
            mtime = os.path.getmtime(flag)
            duration_sec = time.time() - mtime
            status[m] = {"frozen": True, "since_ts": mtime, "duration_sec": int(duration_sec)}
        else:
            status[m] = {"frozen": False}
    return status
```

Display as "FROZEN — 3m 42s" in the Admin Ops UI freeze badge.

**Complexity**: Low backend + Low UI.

---

### S3-06 — Batch Simulation: Persist Queue to Disk Across Server Restarts

**Problem**: `SimulationService.runs_history` and registered batches are in-memory only. If the web server is restarted mid-analysis (e.g., after a config change), all completed simulation runs and batch group definitions are lost. The operator must re-run all simulations.

**Suggestion**: Persist `runs_history` and `batch_groups` to `cache/simulations/runs_index.json` on every update:

```python
def _persist_runs_index(self) -> None:
    path = os.path.join(self.cache_dir, "runs_index.json")
    with open(path, "w") as f:
        json.dump({
            "runs": [r.summary() for r in self.runs_history],  # Lightweight, no trade-level data
            "batches": self.batch_groups
        }, f, indent=2)
```

On `SimulationService.__init__()`, load and restore from disk. Full trade-level results are already in the per-date `.dat` cache files; the index just points to them. This makes the web server stateless-restartable without losing analytical context.

**Complexity**: Medium — ~60 lines. Requires defining a `Run.summary()` schema.

---

## 4. Performance & Latency

### S4-01 — Move HealthService `ps` Call to `asyncio.to_thread`

**Problem**: `HealthService._query_ps_metrics()` calls `subprocess.run(["ps", ...], capture_output=True)` synchronously in the aiohttp async event loop. The `ps` call takes 10–50ms on a loaded system. During peak market hours when health polls are frequent (every 5s from the sidebar badge), this blocks the entire aiohttp event loop, delaying WebSocket heartbeats and REST responses for open positions.

**Suggestion**: Wrap in `asyncio.to_thread`:

```python
# In web/health_service.py:
async def get_health_async(self, date_str=None):
    pids_data = load_pids(self.pids_file)
    alive_pids = [int(v["pid"]) for v in pids_data.values() if v.get("pid")]
    # Run the blocking ps call in a thread pool
    ps_metrics = await asyncio.to_thread(self._query_ps_metrics, alive_pids)
    # ... rest of health computation
```

Alternatively, cache the last `ps` result for 5 seconds and return the cached value for rapid successive polls. This is simpler and achieves the same effect.

**Complexity**: Low — 3-line change.

---

### S4-02 — SHM Consumer Signal Pool: Batch SIGUSR1/SIGUSR2 Dispatch

**Problem**: When `CandleManager` signals SHM consumers (`signal_shm_consumers()`), it sends `SIGUSR1`/`SIGUSR2` sequentially to each registered consumer PID. If 5+ consumer processes are running, the signal delivery is serialized. Each `os.kill()` call also re-reads `pids.json` from disk.

**Suggestion**: Read `pids.json` once and dispatch all signals in a single pass:

```python
def signal_shm_consumers(sig: int, pids_file: str = "logs/pids.json") -> List[int]:
    pids_data = load_pids(pids_file)  # Single read
    signaled = []
    for role, info in pids_data.items():
        if role not in SHM_CONSUMER_ROLES:
            continue
        pid = info.get("pid")
        if pid and is_pid_alive(int(pid)):
            try:
                os.kill(int(pid), sig)
                signaled.append(int(pid))
            except ProcessLookupError:
                pass
    return signaled
```

This eliminates N redundant file reads for N consumers. For 5 consumers this saves ~5ms of disk I/O per SHM lifecycle event.

**Complexity**: Very Low — refactor existing dispatch logic.

---

### S4-03 — QuotesBroker: EQ LTP Indexing for Structural Convexity Track

**Problem**: `StructuralConvexityTrack` invalidates a position when the underlying equity LTP crosses `flag_low` / `flag_high`. It receives this via `on_underlying_tick()`. The underlying tick arrives via `QuotesBroker`'s equity LTP stream (`TICK.EQ`), which `QuotesBroker` currently receives by subscribing to `feed_equity_ipc` and re-publishing. However, the equity LTP is published for all 221 underlyings on every tick — the `quotes_stream.ipc` subscribers receive equity ticks for every symbol even if only one is in a live position.

**Suggestion**: Apply the same reference-counting / subscription filter to equity LTP streaming as already applied to option depth streaming. Only publish `QUOTE.EQ.<token>` to consumers that have an active structural-convexity (or any underlying-tick-dependent) trade open on that symbol. This reduces the equity LTP message volume to subscribed superstructures by ~95% when only a few positions are open.

**Complexity**: Medium — requires extending `subscribers_by_token` in `QuotesBroker` to handle equity tokens with the same ref-counting logic as option tokens.

---

### S4-04 — `ColumnarSimEngine`: Pre-Index Options by Minute Boundary

**Problem**: `ColumnarSimEngine` looks up option prices via `np.searchsorted` on pre-sorted timestamp arrays per token (`options_by_token`). This is `O(log N)` per lookup, which is efficient. However, for the min-heap event dispatch, every option depth tick emits an event and each track evaluates every quote tick against exit rules. With 7M+ option ticks per session, this is the dominant compute cost.

**Suggestion**: Pre-bucket option ticks into 5-minute bins aligned to candle boundaries. When evaluating exit rules at time `T`, seek only within the current 5-minute bin rather than the full session arrays. This reduces the searchsorted range from 7M to ~50K per lookup (300× narrowing per 5-minute candle):

```python
# Pre-index: for each token, build a dict of bar_idx -> (start_row, end_row)
self.options_bin_index: Dict[str, Dict[int, Tuple[int, int]]] = {}
for token, arrays in self.options_by_token.items():
    timestamps = arrays["timestamp"]
    bins = {}
    for bar_idx in range(75):
        bar_start_ts = session_start + bar_idx * 300
        bar_end_ts = bar_start_ts + 300
        lo = np.searchsorted(timestamps, bar_start_ts, side="left")
        hi = np.searchsorted(timestamps, bar_end_ts, side="left")
        bins[bar_idx] = (lo, hi)
    self.options_bin_index[token] = bins
```

**Complexity**: Medium — requires refactoring the lookup call sites in `ColumnarSimEngine.run()`.

---

### S4-05 — Scoring Engine: Per-Symbol Short-Circuit on ATR=0

**Problem**: `ScoringEngine3.evaluate_universe()` reads ATR from SHM and falls back to `max(1.0, high - low)` when `raw_atr == 0.0`. This fallback is used in both `_check_flag_breakout()` and `_check_pure_breakout()`. For newly listed or low-volume symbols in the first bar of the day, `ATR = 0` is common. The fallback `high - low` is uninformative (could be 0 for a no-move candle). Both archetypes will then use ATR = 1.0, which is arbitrary.

**Suggestion**: Add a 5th early-exit gate: skip evaluation if `ATR == 0 and bar_idx < 3`. This prevents spurious early-day alerts on symbols whose ATR has not yet been seeded by at least 3 closed bars:

```python
# After Gate 3 (rVOL check):
if float(candle["atr"]) == 0.0 and bar_idx < 3:
    continue  # ATR not yet seeded — skip to avoid fallback noise
```

**Complexity**: Very Low — 2-line gate addition.

---

## 5. Testing & Verification

### S5-01 — End-to-End Integration Test: Signal Pipeline

**Problem**: There are 171 unit/integration tests but zero tests that exercise the full signal path: `FeedHandler (mock) → CandleManager (SHM) → ScoringEngine3 → RMSService → PaperSuperstructure → trade journal`. Component-level regressions in IPC serialization, topic subscription filtering, or opportunity routing are invisible until a live session.

**Suggestion**: Add `tests/test_integration_pipeline.py`:

```python
class TestSignalPipeline(unittest.TestCase):
    def test_flag_breakout_produces_trade(self):
        """Full pipeline: inject equity ticks -> assert paper trade journaled."""
        with TempSHM("shm_test_integration") as shm_name:
            ctx = zmq.Context()
            # Start CandleManager in thread with injected equity IPC
            # Inject 8 candles forming a bull flag pattern via mock FeedHandler
            # Start ScoringEngine3 (with min_candle_elapsed_sec=0 for test speed)
            # Start RMSService with mock QuotesBroker returning valid bid/ask
            # Start PaperSuperstructure
            # Assert: journal file contains a TRADE_ENTRY_SUBMITTED event
            # Assert: trade symbol matches the injected flag symbol
```

This test would catch: IPC topic mismatches, SHM seqlock corruption, spread gate misconfiguration, opportunity routing bugs.

**Complexity**: High — requires test harness wiring, but it's the highest-value test addition possible.

---

### S5-02 — Config Schema Validation Tests

**Problem**: No tests verify that all config JSON files parse correctly and satisfy expected types/ranges. A new contributor editing `strategies.json` can inadvertently change `max_spread_pct` from `0.03` to `"0.03"` (string), which would pass JSON parsing but fail silently at runtime.

**Suggestion**: Add `tests/test_config_validation.py`:

```python
class TestConfigSchema(unittest.TestCase):
    def test_strategies_json_types(self):
        cfg = get_config_manager()
        risk = cfg.get_risk_config()
        self.assertIsInstance(risk["max_spread_pct"], float)
        self.assertGreater(risk["max_spread_pct"], 0.0)
        self.assertLess(risk["max_spread_pct"], 1.0)
        self.assertIsInstance(risk["enable_circuit_breaker"], bool)
        scoring = cfg.get_scoring_config()
        self.assertIsInstance(scoring["min_candle_elapsed_sec"], (int, float))
        self.assertGreaterEqual(scoring["min_candle_elapsed_sec"], 0.0)
    
    def test_all_track_profiles_load(self):
        factory = create_tracks(context=mock_context, track_names=get_enabled_track_names())
        self.assertGreater(len(factory), 0)
```

**Complexity**: Low — ~60 lines, high coverage value.

---

### S5-03 — Promote `factory.py` Private APIs Used by `sim_disk_cache.py`

**Problem**: `web/sim_disk_cache.py` imports `from common.tracks.factory import _get_enabled_tracks_spec, _get_momentum_config, _parse_composition`. These are private (underscore-prefixed) functions. If `factory.py` internals are refactored, `sim_disk_cache.py` breaks silently — there is no test that cross-validates the import.

**Suggestion**: 
1. Rename to public APIs: `get_enabled_tracks_spec()`, `get_momentum_config()`, `parse_composition()`.
2. Add a `tests/test_sim_cache_config_hash.py` that imports both modules and verifies the cache key is stable across repeated calls with the same parameters.

This ensures any breaking change to `factory.py` is caught by CI rather than discovered in production when a cache hit silently returns wrong results.

**Complexity**: Low — rename + add docstring + add test.

---

### S5-04 — Scoring Engine Regression Test: Known Candle Sequence

**Problem**: `ScoringEngine3` has unit tests for individual gates but no test that feeds a known sequence of candles through the full `evaluate_universe()` path and asserts a specific alert is (or is not) generated. This means changes to the OLS regression threshold, 50% retracement logic, or CLV calculation can go undetected.

**Suggestion**: Add a parameterised regression test in `tests/strategies/test_scoring_engine_3.py`:

```python
@parameterized.expand([
    ("bull_flag_clean", BULL_FLAG_CANDLES, True, "FLAG_BULL_BREAKOUT"),
    ("bull_flag_deep_retrace", DEEP_RETRACE_CANDLES, False, None),
    ("pure_bull_impulse", IMPULSE_CANDLES, True, "PURE_BULL_BREAKOUT"),
    ("low_rvol_suppressed", LOW_RVOL_CANDLES, False, None),
])
def test_archetype_detection(self, name, candles, should_alert, expected_archetype):
    engine = ScoringEngine3(shm_name=test_shm, pool=mock_pool, min_candle_elapsed_sec=0)
    inject_candles_into_shm(engine, "TESTSTOCK", candles)
    alerts = engine.evaluate_universe(now_ts=candles[-1].timestamp + 1.0)
    if should_alert:
        self.assertEqual(alerts[0].archetype, expected_archetype)
    else:
        self.assertEqual(len(alerts), 0)
```

**Complexity**: Medium — requires building canonical test candle fixtures, but essential for algorithmic regression testing.

---

## 6. Developer Experience & Code Hygiene

### S6-01 — Rename `docs/live/Claude audit.md` to `CLAUDE_AUDIT.md`

**Problem**: The audit document created in this session uses mixed-case with spaces (`Claude audit.md`), inconsistent with the established convention of `UPPERCASE_UNDERSCORE.md` used by `IMPROVEMENTS.md`, `TASKS_DONE.md`, `SIMULATION_HYPOTHESIS_REPORT.md`, and `SCORING_FALSE_POSITIVE_ANALYSIS.md`.

**Suggestion**: Rename immediately:
```bash
mv "docs/live/Claude audit.md" docs/live/CLAUDE_AUDIT.md
```

Also update all internal cross-references in this document and the `HLD_2_0.md` archived links if they reference it.

**Complexity**: Very Low — file rename.

---

### S6-02 — Add a System Diagram to Admin Ops UI: Live Process Topology

**Problem**: The Admin Ops UI shows a process table with PID/CPU/RSS. It does not visualise the IPC connectivity graph — which processes are actively connected and passing messages. During debugging, an operator cannot tell from the UI whether `ScoringEngine3` is actually subscribed to SHM or whether `RMSService` is publishing to a socket that `PaperSuperstructure` is not connected to.

**Suggestion**: Add a `/api/health/topology` endpoint that returns a JSON graph of active IPC connections, inferred from `pids.json` and IPC socket existence probes:

```json
{
  "nodes": ["feed_handler", "candle_manager", "quotes_broker", "rms_service", "scoring_engine", "exec_paper"],
  "edges": [
    {"from": "feed_handler", "to": "candle_manager", "ipc": "feed_equity.ipc", "active": true},
    {"from": "feed_handler", "to": "quotes_broker", "ipc": "feed_options.ipc", "active": true},
    ...
  ]
}
```

Render as a simple SVG flow diagram in the System Health tab. An operator can instantly see which links are dark vs. lit at a glance.

**Complexity**: Medium backend (~80 lines) + Medium frontend (SVG topology diagram).

---

### S6-03 — Document-Code Sync: Auto-Validate Spec Against Implementation

**Problem**: The LLD reference code snippet in `SCORING_ENGINE_3_0.md` uses `45.0` for the elapsed check while the actual implementation uses `15.0` from config (discovered in the audit). These divergences accumulate over time — the spec becomes a historical document rather than a living contract.

**Suggestion**: Add a `scripts/validate_spec.py` that programmatically checks key spec invariants against the live codebase:

```python
# Check that the LLD's stated SHM size matches actual constants
from core.candles.shm_layout import CANDLE_DTYPE, SEQLOCK_DTYPE, NUM_SYMBOLS, NUM_BARS
expected_size = NUM_SYMBOLS * NUM_BARS * CANDLE_DTYPE.itemsize + NUM_SYMBOLS * SEQLOCK_DTYPE.itemsize
assert expected_size == 799136, f"SHM size mismatch: {expected_size}"

# Check default config values match spec
from core.config.config_loader import get_config_manager
cfg = get_config_manager()
assert cfg.get_scoring_config()["min_candle_elapsed_sec"] == 15.0
assert cfg.get_risk_config()["max_spread_pct"] == 0.03
# ... etc.
```

Run as part of the test suite (`runner.py test`). Any drift between spec and implementation immediately fails CI.

**Complexity**: Low — ~50 lines, no new dependencies.

---

### S6-04 — Centralise IPC Socket Cleanup into a Shared Utility

**Problem**: IPC socket cleanup (`os.unlink` on stale `/tmp/*.ipc` files) is duplicated in `FeedHandler.__init__()`, `HealthService` probes, and potentially test fixtures. Each site handles errors differently (some silently `pass`, others log).

**Suggestion**: Centralise into `core/common/ipc_utils.py`:

```python
def cleanup_stale_ipc_sockets(endpoints: List[str], logger=None) -> List[str]:
    """Unlink stale IPC socket files. Returns list of cleaned paths."""
    cleaned = []
    for ep in endpoints:
        if ep and ep.startswith("ipc://"):
            path = ep[6:]
            if os.path.exists(path):
                try:
                    os.unlink(path)
                    cleaned.append(path)
                    if logger:
                        logger.info(f"Cleaned stale IPC socket: {path}")
                except OSError as e:
                    if logger:
                        logger.warning(f"Could not clean IPC socket {path}: {e}")
    return cleaned
```

Replace all current ad-hoc cleanup blocks with calls to this utility. Also use it in `runner.py stop` to clean up after a full system shutdown.

**Complexity**: Very Low — extract and replace ~6 existing code blocks.

---

## Implementation Roadmap

```
Priority 1 (Before Live) ───────────────────────────────────────
  S1-01  Force circuit breaker on in LiveSuperstructure      1h
  S1-04  Hard guard on GrowwAPI init failure                 30m
  S2-02  Thursday expiry tag rollover                        30m

Priority 2 (This Week) ─────────────────────────────────────────
  S1-02  Persist RMS daily alert cap                         2h
  S1-03  Startup config validation gate                      3h
  S3-01  Pre-session readiness checklist                     4h
  S3-02  Stale PID eviction                                  1h
  S4-01  HealthService ps → asyncio.to_thread               30m
  S2-01  Deterministic sim fill seeding                      1h
  S1-07  Position registry session-date expiry               1h

Priority 3 (Next Sprint) ───────────────────────────────────────
  S5-01  End-to-end integration test                         1 day
  S5-04  Scoring engine regression test fixtures             4h
  S3-04  Absolute path logging                               1h
  S2-03  rVOL baseline mtime warning                         30m
  S1-06  Universe size mismatch guard                        1h
  S4-05  ATR=0 early gate in scoring engine                  30m
  S6-01  Rename CLAUDE_AUDIT.md                              5m
  S6-04  Centralise IPC socket cleanup utility               1h

Priority 4 (Backlog) ───────────────────────────────────────────
  S3-03  Quote age staleness indicator in live dashboard     3h
  S3-05  Freeze duration display in Admin Ops UI             2h
  S3-06  Persist sim run history across server restarts      4h
  S5-02  Config schema validation tests                      2h
  S5-03  Promote private factory.py APIs                     1h
  S5-03  Config validation test file                         2h
  S6-03  validate_spec.py document-code sync script          3h
  S4-02  SHM consumer signal batching                        1h
  S4-03  Equity LTP subscription filtering                   1 day
  S4-04  Sim engine 5-minute bin pre-index                   1 day
  S6-02  IPC topology diagram in System Health UI            2 days
  S2-05  min_pole_pct gate in live scoring engine            2h
  S1-05  WS reconnection back-off jitter                     1h
  S2-04  AdaptiveRegime entry-only doc comment               30m
```

---

*Document version 1.0 — 2026-11-28 IST. Update status column as items are implemented.*
