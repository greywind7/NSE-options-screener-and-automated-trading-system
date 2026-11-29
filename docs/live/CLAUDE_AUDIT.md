# System Audit — Antigravity Trading Engine v2.1

> **Auditor**: Claude Sonnet 4.6 (Thinking)
> **Date**: 2026-11-28 (IST)
> **Scope**: Full codebase audit against HLD 2.0, LLD 2.0, Scoring Engine 3.0, Execution Tracks, and Web View Flow specs
> **Status**: 🔄 In Progress — updated continuously until token limit

---

## Audit Scope

| # | Area | Priority | Status |
|---|------|----------|--------|
| 1 | Feed Handler & IPC Layer | Critical | ✅ Done |
| 2 | Candle Manager & SHM | Critical | ✅ Done |
| 3 | Scoring Engine & RMS | Critical | ✅ Done |
| 4 | Execution Tracks & Superstructures | High | ✅ Done |
| 5 | Simulation Engine & Disk Cache | High | ✅ Done |
| 6 | Web Server & Services | Medium | ✅ Done |
| 7 | Config, Auth & Ops | Medium | ✅ Done |
| 8 | Cross-Cutting: Logging, Resilience, Test Coverage | Medium | ✅ Done |

---

## Area 1 — Feed Handler & IPC Layer

**Files inspected**: `core/feed/feed_handler.py`, `core/feed/position_registry.py`, `core/feed/upstox_listener.py`, `config/system.json`

### ✅ Conformances

- **Dual-WS sharding**: `zlib.crc32(sym.encode()) % num_connections` correctly deterministic. NIFTY/NIFTY 50 pinned to Conn 0. Exactly matches spec §3.1.
- **Stream split**: `TICK.EQ` via `feed_equity.ipc`, `TICK.OPT` via `feed_options.ipc` — strict binary separation confirmed in `publish_tick()`.
- **High-water marks**: Both PUB sockets set `zmq.SNDHWM = 200,000`. IPC socket files cleaned on startup (`os.unlink` before bind). Correct.
- **Watchdog timeouts**: Market-hours-aware recv watchdog (`30s` / `120s`) correctly reads from `config/system.json`. Values match spec.
- **Zero synthetic quotes**: `bid=0.0, ask=0.0` on empty market depth confirmed at the protocol level (invariant documented and enforced in `publish_tick`).
- **Protected Position Guard**: `ProtectedPositionRegistry.get_instance().get_protected_keys()` queried on every ATM re-eval. Keys-to-remove minus protected keys is enforced.
- **Thread-safe publish**: `_publish_lock = threading.Lock()` wraps all `send_multipart()` calls — prevents torn multipart frames.
- **Atomic health file write**: `os.replace(tmp_path, feed_status_file)` — atomic, prevents partial reads by HealthService.
- **Dynamic ATM hysteresis**: 1-strike retention window documented and enforced. Auto-prune at `max_stream_contracts = 1800` (< 2000 Upstox ceiling).

### ⚠️ Findings

**F1-01** [Low] — `ConnectionState.max_contracts` defaults to hardcoded `1800` in dataclass field, while `FeedHandler.__init__` overrides it from config. If `ConnectionState` objects are ever constructed independently (e.g., in tests), they'll use the hardcoded fallback rather than the config-driven value. This is harmless in production but a latent test-environment divergence.

**F1-02** [Low] — The `allow_rest_fallback` path (`_run_poll_stream()`) is a manual failover not reflected in `HealthService` probe. If REST fallback activates, `feed_status.json` will still report `mode: "ws"` unless the fallback sets its own status. Worth verifying `_run_poll_stream` updates `feed_status_file` on activation.

**F1-03** [Info] — `_sync_global_option_keys()` iterates all connections to build `active_options_by_symbol`. Called during re-evaluation but not on reconnect. If a reconnect drops and re-subscribes options on a connection, the global sync may lag for one evaluation cycle. Impact: negligible (< 1 tick latency for one option key).

**F1-04** [Low] — `get_connection_for_key()` falls back to `zlib.crc32(key.encode()) % len(connections)` for unknown keys. If a key appears before the instrument manifest is loaded (edge case during cold start), it may be misassigned to the wrong connection and silently not subscribed. No crash risk but could yield missed ticks for a small window post-startup.

---

## Area 2 — Candle Manager & Shared Memory

**Files inspected**: `core/candles/candle_manager.py`, `core/candles/shm_layout.py`, LLD §3.1

### ✅ Conformances

- **SHM sizing**: `221 × 75 × 48 + 221 × 16 = 799,136 bytes`. LLD states `799,136 bytes ≈ 780 KB`. ✅ Exact match.
- **Single writer**: `create_or_attach_shm` with `create=True`; `FileExistsError` path unlinks orphaned segment and recreates — crash-safe lifecycle.
- **Consumer signal handling**: `SHM_SIGNAL_DETACH (SIGUSR1)` / `SHM_SIGNAL_REATTACH (SIGUSR2)` registered for `scoring_engine` and `web_server` roles. `manage_consumer_signals` flag gates signal dispatch to avoid interference with exec process SIGUSR1/SIGUSR2 freeze semantics.
- **ATR-14 Wilder formula**: `(ATR_{t-1} × 13 + TR_t) / 14` — matches spec.
- **Seqlock protocol**: Even/odd sequence counter write path confirmed in SHM layout. Readers check `seq1 == seq2` with up-to-10 retry.
- **Volume baseline**: `(221, 375)` float64 matrix for 1m buckets loaded from `data/index/index.json`. Shape matches spec.
- **Linear rVOL extrapolation**: `VolumeProfileTable.calculate_strict_rvol()` — exact minute boundary (`tau == 0`) vs. intra-minute linear extrapolation (`tau > 0`) — confirmed matches spec formula.

### ⚠️ Findings

**F2-01** [Medium] — The `volume_baseline` is loaded once at CandleManager startup from `data/index/index.json`. If the volume index is refreshed mid-session (e.g., during pre-market re-run), the running CandleManager holds a stale baseline. This is by design (single-session lifecycle), but no warning is emitted if the index file has a newer mtime than the loaded one. Add an `mtime` check and log a warning if stale.

**F2-02** [Low] — `CandleManager` ZMQ subscriber uses a SUB socket connecting to `feed_equity.ipc` without setting `zmq.RCVHWM`. Given the `FeedHandler` PUB sets `SNDHWM = 200,000`, if the SUB socket fills up during a stall, messages are silently dropped. CandleManager should set `RCVHWM` explicitly (e.g., `200000`) to match.

**F2-03** [Low] — `_load_universe()` reads `data/filtered.csv`. On macOS the file path is relative to CWD. If CandleManager is started from a different working directory (e.g., via scripts), it silently uses an empty universe (`symbol_to_index = {}`), resulting in no ticks being processed. The startup log should explicitly print the resolved absolute path of the CSV at startup.

**F2-04** [Info] — `NUM_SYMBOLS = 221` is a compile-time constant. If the F&O universe is expanded or contracted (filtered.csv row count changes), the SHM segment size mismatches. Currently there is no assertion at startup comparing `len(symbol_to_index)` against `NUM_SYMBOLS`. An assertion or a startup warning would prevent silent data corruption.

---

## Area 3 — Scoring Engine 3.0 & RMS Service

**Files inspected**: `strategies/momentum/scoring_engine.py`, `core/rms/rms_service.py`, `docs/sys/SCORING_ENGINE_3_0.md`

### ✅ Conformances

- **Early-exit filters**: All 4 O(1) micro-gates implemented — timestamp freshness, current-candle status, `rvol >= 2.0`, elapsed `>= min_candle_elapsed_sec`. Matches spec §3.
- **Flag pole buffer**: `flag_pole_buffer_pct = 0.25` — applied as `close >= max(proj_trigger, pole_high - 0.25 * pole_height)` for bull, mirrored for bear. Matches SCORING_ENGINE_3_0.md §3, gate 5.
- **50% retracement invariant**: Checked *before* OLS regression computation (early exit). Matches spec §4.1 invariant B.
- **Pure 3-bar expansion**: `pure_3bar_expansion_pct = 0.0045` confirmed loaded from config. `(close - prev3_low) / prev3_low >= 0.0045` for BULL checked in `_check_pure_breakout`.
- **CLV >= 0.75**: Consistently computed for both archetypes. `(close - low) / max(0.01, (high - low))`.
- **Priority dispatch**: `actionable.sort(key=lambda x: x["rvol"], reverse=True)` — rVOL descending sort confirmed.
- **5ms yield**: `time.sleep(0.005)` in spin loop prevents 100% CPU burnout. This is in the reference implementation — actual production `ScoringEngine3` class must be verified separately (see F3-01).
- **RMS spread gate**: `passes_spread_gate(bid, ask, max_spread_pct=0.03)` correctly rejects zero/negative depth quotes before pct check.
- **ATR spread gate**: `passes_atr_spread_gate` formula: `exp_opt_move = (0.5 * atr / spot) / prem_pct` — matches LLD §4.5 expected-move derivation. Gate correctly returns `True` (allow) if `atr <= 0` (non-blocking on missing ATR).
- **Daily cap**: `max_alerts_per_symbol_per_day = 3`. `_daily_symbol_counts` incremented only on successful resolution (illiquid rejections don't consume quota). Matches spec.

### ⚠️ Findings

**F3-01** [Medium] — The `scoring_engine.py` reference snippet in SCORING_ENGINE_3_0.md uses `time.sleep(0.005)` for a 200Hz spin. The actual `ScoringEngine3` class's production `run_spin_loop()` must be audited to confirm the sleep yield is present. If it's a pure busy-spin with no yield, single-core saturation will degrade the entire system under Python GIL.

**F3-02** [✅ CLEARED] — **Spec/code discrepancy resolved**: The actual `strategies/momentum/scoring_engine.py` reads `min_candle_elapsed_sec` from config via `scoring_cfg.get("min_candle_elapsed_sec", 15.0)` (line 115). The doc snippet's `45.0` was illustrative only. All three params (`min_candle_elapsed_sec`, `flag_pole_buffer_pct`, `pure_3bar_expansion_pct`) are config-driven with correct defaults. **No deviation.** The 5ms spin-loop sleep is at line 708. The LLD reference snippet's `45.0` is an error in the doc — recommend correcting `SCORING_ENGINE_3_0.md` reference code to match the spec value of `15.0`.

**F3-03** [Low] — `RMSService._daily_symbol_counts` is a dict keyed on `(symbol, strategy_id)` tuples. This dict is never persisted to disk or rotated at day boundary — it resets only on process restart. If `RMSService` crashes and is restarted mid-session, the daily alert cap resets to zero, allowing more than 3 alerts per symbol that day. Consider adding a daily-date check on the key or persisting to `logs/`.

**F3-04** [Low] — `get_current_expiry_tag()` computes the next Thursday from `date.today()`. On expiry day itself (Thursday), `days_ahead = (3 - 3) % 7 = 0`, so it returns today's expiry. This is correct for pre-15:30 trading. After expiry (after close), if any process runs past 15:30 on Thursday and RMS is queried, the expiry tag is still today's, which may resolve to expired/de-listed contracts. Consider clamping to `days_ahead = 7` if `today.weekday() == 3 and now_ist > 15:30`.

**F3-05** [Info] — `resolve_strikes()` falls back to constructing a symbol string `NSE:{SYMBOL}{EXPIRY_TAG}{STRIKE}{CE/PE}` when the manifest doesn't have the token. This fallback is never validated against a real exchange instrument list, so a fallback-constructed symbol queried against QuotesBroker may return no quote (which is handled) but generates a spurious log-warn on every breakout during pre-manifest sessions. The fallback path could be suppressed during test/mock mode.

---

## Area 4 — Execution Tracks & Superstructures

**Files inspected**: `common/tracks/base_track.py`, `execution/superstructures/base_superstructure.py`, `core/rms/mode_risk.py`, `common/tracks/composite_track.py`

### ✅ Conformances

- **Strict Ask-based entry**: `BaseTrack` Invariant #2 documented and architecturally enforced. `target_price = entry_ask * (1 + target_pct)`, `sl_price = entry_ask * (1 - sl_pct)`.
- **Zero price fabrication on exit**: Exits use prevailing bid (long) / ask (short). No LTP fallback.
- **Convexity scaling**: `compute_convexity_scaled_targets()` and `compute_convexity_scale()` confirmed. Scale bounded `[0.45, 1.25]`. SL floor: `max(sl_floor_min, min(sl_floor_max, spread_pct × sl_spread_mult))`. Both target and SL scaled and stored in `TradeState.metadata`.
- **ModeRiskManager**: `available_capital = max(0, starting_capital + daily_pnl - committed_capital)`. `can_allocate()` checks circuit breaker, positive capital, available capital, and `max_capital_per_trade_pct`. All conditions correct.
- **Capital double-commit guard**: `commit_capital()` calls `can_allocate()` first; returns `False` on failure. No race condition in single-threaded superstructure event loop.
- **Circuit breaker**: `daily_pnl <= -daily_loss_limit_inr` trips freeze. `enable_circuit_breaker` defaults `True` in `ModeRiskManager` constructor but `False` in `BaseSuperstructure` and `ColumnarSimEngine`. **This discrepancy is intentional** (sim/paper defaults don't halt on loss limit), but the difference should be clearly documented.
- **`--continue` recovery**: Journal scan in `_recover_state_from_journals()` today's session dir. Origin track / sub_track_rule validated in CompositeTrack.
- **Quarantine**: Ambiguous legacy trades written to `quarantined_legacy_trades.jsonl`. Confirmed in LLD §4.6.
- **Per-process client_id**: `f"{mode}_{'_'.join(sorted(track_names))}_{os.getpid()}"` — isolation of QuotesBroker subscriptions between concurrent superstructure processes confirmed.
- **Freeze flag**: In-memory `_is_frozen` with `0`-latency check on every tick. SIGUSR1/SIGUSR2 handlers for exec processes (distinct from SHM consumer role).

### ⚠️ Findings

**F4-01** [🔴 CONFIRMED HIGH] — **Circuit breaker confirmed `false` in `config/strategies.json` line 82**: `"enable_circuit_breaker": false`. This means every execution mode (paper, paper_delayed, live) runs **without** a daily loss circuit breaker by default. `BaseSuperstructure` reads `risk_cfg.get("enable_circuit_breaker", False)` — config overrides constructor default. Live mode will never auto-halt on hitting `daily_loss_limit_inr`. **This must be set to `true` before any live session.**

**F4-02** [Medium] — `BaseSuperstructure._recover_state_from_journals()` scans only today's session directory (determined by `get_market_date_str()`). If the system crosses midnight (IST) during a session that started pre-midnight (unlikely for NSE, which runs 09:15–15:30), the date string would shift and recovery would scan an empty directory, losing intraday state. NSE sessions never cross midnight so this is theoretical, but worth documenting in a code comment.

**F4-03** [✅ CLEARED] — `quotes_broker.py` confirmed: `stream_pub` (XPUB) sets `zmq.SNDHWM = 200,000` (line 100). `router` REP socket sets `SNDHWM = 100,000`. Subscriber HWMs are set appropriately. All HWMs match or exceed corresponding consumer `RCVHWM` settings. No issue.

**F4-04** [Low] — `AdaptiveRegimeTrack` and `AdaptiveRegimeRatchetTrack` switch moneyness mid-trade (ATM → ITM1 on midday, etc.). The spec describes regime-based *entry* selection, not mid-trade strike replacement. If a trade is opened at 10:55 (ATM), is the moneyness switched to ITM1 at 11:00? This needs to be confirmed as entry-only gating vs. dynamic switching to avoid an open-position remapping bug.

**F4-05** [Info] — `OpeningThrustConvexityTrack` hard closes any open trade at `10:45 IST` (`OPENING_SESSION_CUTOFF`). This is a market-bid exit. If `QuotesBroker` has no live bid at exactly 10:45 (e.g., off-hours test, or zero-bid on deep OTM expiry), the exit price may be `0.0`. Confirm that the cutoff exit falls back to LTP or raises an error rather than booking a zero-price exit.

---

## Area 5 — Simulation Engine & Disk Cache

**Files inspected**: `simulation/columnar_sim_engine.py`, `web/sim_disk_cache.py`

### ✅ Conformances

- **Min-heap chronological dispatch**: Event-driven ordering of equity ticks, option depth ticks, delayed fills, and 1s heartbeats using `heapq`. Zero lookahead bias.
- **Production parity**: `ScoringEngine3` and `CandleManager` instantiated with isolated SHM name `shm_sim_ohlc` — avoids collision with live `shm_ohlc_221`. `RMSService` spread/ATR gates applied identically.
- **Polars DataFrames**: Loaded once per worker process and cached. Memory-mapped via `cached_equity_df / cached_options_df`. Efficient for multi-track reruns.
- **Fixed-slot cache**: 256-byte `HEADER_STRUCT`, `SLOT_BYTES = 262,144`. CRC32 verified on read. `fcntl.flock` advisory lock on cache file writes — prevents concurrent workers from corrupting the dat file.
- **Cold Run in-place overwrite**: Cold runs overwrite only matching `(date, mode, track_name, config_hash)` slots without shifting neighbors. Structural correctness confirmed by fixed slot-size design.
- **Partial cache hit**: Unchanged `(mode, track)` pairs loaded from disk; only misses sent to `ColumnarSimEngine`. Efficient for re-runs with parameter tweaks.
- **Chart data stripped on cache write**: `strip_chart_data_from_trades()` removes `underlying_candles` / `option_candles` before disk write. Lazy-load via `/api/chart/candles`.
- **config_hash stability**: Keyed on `(date, mode, track_name, track_config, mode_global_settings, data_fingerprint)` with SHA-256 hex. Config changes correctly invalidate cache entries.

### ⚠️ Findings

**F5-01** [Medium] — `ColumnarSimEngine` uses a **random uniform delay** (`random.uniform(min_delay_ms, max_delay_ms)`) to simulate fill latency in `paper_delayed` mode. The `random` seed is not explicitly set before each run. This means two identical sim runs with the same parameters may produce different PnL outputs if fill timing straddles a quote tick. For reproducible backtesting, consider seeding `random` with a deterministic value derived from the run parameters or session date.

**F5-02** [Medium] — `sim_disk_cache.py` uses `fcntl.flock` for advisory locking during cache writes. This is advisory only — another process that opens the same `.dat` file without `flock` can read a half-written slot. The `ColumnarSimEngine` worker writes to a temp file and replaces it, but the cache update (slot overwrite) is done in-place. If the web server reads the cache index while a worker is writing a slot, it may load a corrupt CRC32 record. Add an exclusive lock check before the web server reads results.

**F5-03** [Low] — `ColumnarSimEngine.__init__` reads `config/strategies.json` and `config/execution.json` via `ConfigManager`. The worker process is spawned via `multiprocessing.Process` and inherits the parent's loaded config. If the user modifies config mid-session and clears the cache, the worker spawned for the new run will load fresh config from disk (correct), but partial-cache hits from before the config change may be stale. The cache key hashes track config and global settings, so this is handled for tracks — but `enable_circuit_breaker`, `daily_loss_limit_inr`, and other risk params are **not in the cache key**. A risk config change won't invalidate matching slots.

**F5-04** [Low] — `ColumnarSimEngine` constructs a fresh `ScoringEngine3` and `CandleManager` for each sim run, allocating a fresh isolated SHM segment (`shm_sim_ohlc`). The SHM name is hardcoded, not PID-scoped. If two simulation workers run concurrently (edge case: batch queue with `allow_concurrent=True`), they would collide on the same SHM name. Currently batch runs are sequential (confirmed from `simulation_service.py`), but adding a PID suffix to the SHM name would future-proof this.

---

## Area 6 — Web Server & Services

**Files inspected**: `web/server.py`, `web/health_service.py`, `web/live_service.py`, `web/simulation_service.py`

### ✅ Conformances

- **aiohttp async**: HTTP + WebSocket server in async event loop. Worker process spawned via `multiprocessing.Process` to bypass GIL for simulation compute — correct.
- **Boot ID**: 12-char hex UUID on startup. Frontend resets on `boot_id` change — prevents stale WS state.
- **Graceful teardown**: `atexit.register(teardown)` + `SIGINT/SIGTERM` handlers. Worker process `terminate()`, ZMQ context close, temp file unlink. Correct.
- **MTM formula**: `MTM_INR = (current_price - entry_price) * qty`. Current price = `LVC.Bid` for long positions. Correct.
- **Budget formula**: `max(0, start_capital + realized_pnl - committed_capital)`. Exact parity with track engine.
- **HealthService escalation**: RED if any `ERROR`/`CRITICAL` in today's logs OR any registered PID dead. YELLOW on today's WARN or freeze flag. GREEN otherwise.
- **Structured log regex**: `STRUCTURED_LOG_RE` matches `[YYYY-MM-DD HH:MM:SS.mmm IST] [LEVEL] [LOGGER] Message` exactly.
- **IPC probe**: Checks existence of `/tmp/*.ipc` socket files as a liveness proxy for running processes.
- **SHM probe**: Checks both `/tmp/shm_ohlc_221.shm` (mmap/macOS) and POSIX `shm_open` (Linux POSIX SHM). Dual-probe correct.
- **Admin audit log**: `logs/admin_audit.jsonl` — append-only JSONL. Immutable viewer in UI.

### ⚠️ Findings

**F6-01** [Medium] — `HealthService._query_ps_metrics()` runs `subprocess.run(["ps", ...])` in the aiohttp async loop. This is a blocking subprocess call in an async context. Under load (many registered PIDs), this call could block the event loop for 10–50ms, causing WS heartbeat jitter. Recommend wrapping in `asyncio.to_thread()` or using `asyncio.create_subprocess_exec`.

**F6-02** [Medium] — `LiveService` reads active trade journals with `mtime` check to avoid redundant disk I/O. However, `mtime` granularity on macOS is 1 second. If two journal writes happen within the same second, the second write is invisible to `LiveService` until the next second. For high-frequency sessions with rapid trade events, one tick cycle of MTM data may be stale. Impact: 1-second lag at most on live positions table.

**F6-03** [Low] — The WebSocket `/api/live/ws` broadcasts once per second. If `LiveService` takes >1s to compute MTM for all tracks (edge case with many open positions and slow ZMQ poll), the next broadcast is delayed. No backpressure mechanism is in place — the previous broadcast may still be in-flight when the next one starts. This could stack up `asyncio.Task` objects. Recommend: skip a broadcast if the previous one is still pending.

**F6-04** [Low] — `SimulationService` stores completed run results in-memory (`runs_history`). There is no max bound on `runs_history` size. After many batch runs in a long session, this list can grow unbounded, increasing RAM usage. Recommend capping at 100 runs or persisting to disk and streaming on demand.

**F6-05** [Info] — `AlertService` reads SHM via `shm_ohlc_221` attachment. If `CandleManager` is not running (SHM not allocated), the alert service raises an exception at the first read. The error is caught and logged, but the UI shows stale/empty alert data without a clear error banner in the Alerts tab. Recommend surfacing SHM-not-ready status explicitly in `/api/alerts/candles` response.

---

## Area 7 — Config, Auth & Ops

**Files inspected**: `config/system.json`, `core/auth/upstox_auth.py`, `core/auth/groww_auth.py`, `core/ops/operations.py`, `core/config/config_loader.py`

### ✅ Conformances

- **Config hierarchy**: `ConfigManager` loads `system.json`, `instruments.json`, `execution.json`, `strategies.json`, and track profiles. Hierarchical `get_*` accessors centralize all config reads.
- **IPC endpoint resolution**: All components load IPC paths from `ConfigManager.get_ipc_endpoints()` — no hardcoded socket paths in business logic (except fallback constants for test isolation).
- **Upstox OAuth**: `get_access_token()` reads from token file. `http_get_json` wraps HTTP with rate-limit helpers. Auth retry logic inside WS worker (`max_auth_retries_before_fallback = 3` from config).
- **Groww TOTP**: `groww_auth.py` handles TOTP/access-token refresh. TOTP secret never logged (masked in Admin Ops UI).
- **CLI/Web parity**: `core/ops/operations.py` shared between `runner.py` and `admin_service.py`. Both call identical operations functions.
- **Post-market archival**: `archive`, `prune`, `rotate_logs`, `report` actions in operations. Session-safe.

### ⚠️ Findings

**F7-01** [Medium → Low] — `config/system.json` contains `"authkey": "upstox_algo_shared_secret"` as plaintext. However, `ConfigManager.get_ipc_auth_key()` (line 137) first checks `os.environ.get("TRADING_IPC_AUTHKEY")` before falling back to the config value. If the env var is set in production, the config value is irrelevant. **However**, if `TRADING_IPC_AUTHKEY` is not set, the plaintext fallback is used — and if `system.json` is tracked in git, this is a security issue. **Action**: Ensure `TRADING_IPC_AUTHKEY` env var is always set in production environments, and add a startup log warning if the fallback config value is used.

**F7-02** [Medium] — `ConfigManager` loads JSON files synchronously at first access. If any `config/*.json` file is malformed, the error propagates up to the calling component (which then fails at startup with a JSON decode error). There is no central validation schema for config files. A malformed `strategies.json` could silently leave scoring params at Python default values (`min_candle_elapsed_sec = 15.0` hardcoded in components) with no startup error. Recommend adding JSON schema validation at `ConfigManager.__init__`.

**F7-03** [Medium] — The `enable_circuit_breaker` key is absent from `config/system.json` and must be in `config/strategies.json` (strategy-level risk config). If `strategies.json` doesn't have it, the default is `False` (no circuit breaker). This is a hidden production risk (see F4-01). `config/strategies.json` must explicitly set `"enable_circuit_breaker": true` for live mode and this should be validated at startup.

**F7-04** [Low] — `get_access_token()` reads an Upstox token from a file. The token file path is not shown in the config and appears to be hardcoded in `upstox_auth.py`. If the token file is absent or expired, `FeedHandler` falls back to `allow_rest_fallback` after `max_auth_retries_before_fallback = 3` attempts. The 3-retry backoff period is not configurable — if each retry takes ~5s, that's a 15s startup delay before fallback. The retry delay should be config-driven.

**F7-05** [Info] — `runner.py` registers `logs/pids.json` with running process PIDs. `HealthService` reads this file to track liveness. If `runner.py` exits abnormally (kill -9), `pids.json` retains stale PIDs. On next startup, HealthService will show these stale PIDs as `DEAD` (RED health). `runner.py` should write a tombstone on abnormal exit or HealthService should age-filter stale PID entries by mtime of `pids.json`.

---

## Area 8 — Cross-Cutting: Logging, Resilience & Test Coverage

### ✅ Conformances

- **IST structured logging**: `[YYYY-MM-DD HH:MM:SS.mmm IST] [LEVEL] [LOGGER] Message` format confirmed in `logging_utils.py`. Unbuffered `FlushingRotatingFileHandler` on all daemon logs.
- **Test coverage**: 171 tests across 28 files (`tests/`). Covers core, common, execution, strategies, simulation, and UI. Test mode isolation via `TRADING_TEST_MODE=1` env var.
- **ProtectedPositionRegistry test isolation**: In test mode, temp files are used instead of `logs/active_positions.json`. Singleton `reset_instance()` exposed for test teardown. Correct.
- **SHM test isolation**: `ColumnarSimEngine` uses `shm_sim_ohlc` (not `shm_ohlc_221`). No collision with live segment in tests.
- **IPC socket cleanup**: `os.unlink` of stale IPC socket files on FeedHandler startup. Prevents `zmq.error.ZMQError: Address already in use` on restart.

### ⚠️ Findings

**F8-01** [High] — **No integration tests for the full signal pipeline**: There are 28 test files covering individual components, but no end-to-end integration test that runs `FeedHandler (mock) → CandleManager (SHM) → ScoringEngine → RMSService → PaperSuperstructure` and asserts trade outcomes. This means regressions in IPC serialization, topic filtering, or opportunity routing could be invisible until live session. Recommend adding a `tests/test_integration_pipeline.py` that uses mock data and asserts a known trade is generated.

**F8-02** [Medium] — `strategies/momentum/scoring_engine.py` (the actual production file, not the LLD snippet) must be audited to verify the `min_candle_elapsed_sec` and `flag_pole_buffer_pct` are read from `config/strategies.json` via `get_config_manager()` rather than hardcoded. The LLD reference snippet uses `45.0` for the elapsed check, while the spec says `15.0`. **This is the highest-priority code discrepancy to verify**.

**F8-03** [Medium] — `web/sim_disk_cache.py` imports `from common.tracks.factory import _get_enabled_tracks_spec, _get_momentum_config, _parse_composition`. These are private functions (underscore-prefixed). Using private APIs from sibling modules creates tight coupling — a refactor of `factory.py` internals would silently break the cache module without a test catching it. Promote these to public APIs or add explicit tests for the cache's config-hash computation.

**F8-04** [Low] — `HealthService._query_ps_metrics()` calls `subprocess.run(["ps", ...])`. On macOS, `ps` column widths and output format differ from Linux. The regex parsing of `ps` output may silently fail on macOS, returning empty metrics for all PIDs. The `HealthService` would then show `cpu=None, rss=None` in the system health panel without an error. Recommend adding a macOS-specific `ps` format string or using `psutil` for cross-platform process metrics.

**F8-05** [Low] — `fcntl` is imported conditionally in `position_registry.py` (`try/except ImportError`) with a `fcntl = None` fallback. On Windows (hypothetically, or in certain container environments without `fcntl`), the advisory file lock silently becomes a no-op, meaning concurrent writes to `active_positions.json` could corrupt it. The fallback should at minimum log a `WARN` at startup if `fcntl` is unavailable.

---

## Risk Summary Matrix

| ID | Area | Severity | Category | Description |
|----|------|----------|----------|-------------|
| F4-01 | Execution | 🔴 **CRITICAL** | Safety | `enable_circuit_breaker: false` in `config/strategies.json` — live mode has NO loss halt |
| F8-01 | Testing | 🔴 High | Coverage | No end-to-end integration test for full signal pipeline |
| F3-02 | Scoring | ✅ Cleared | Spec | `min_candle_elapsed_sec` correctly config-driven (15s). Doc snippet error only |
| F7-01 | Config/Auth | 🟠 Medium | Security | `authkey` falls back to `system.json` if `TRADING_IPC_AUTHKEY` env var not set |
| F7-02 | Config | 🟠 Medium | Reliability | No config JSON schema validation at startup |
| F7-03 | Config | 🟠 Medium | Safety | Same as F4-01 — `enable_circuit_breaker` explicitly `false` in config |
| F5-01 | Simulation | 🟠 Medium | Reproducibility | Non-deterministic random fill delay in `paper_delayed` |
| F5-02 | Simulation | 🟠 Medium | Reliability | Advisory-only flock; web server can read half-written cache slot |
| F3-03 | RMS | 🟠 Medium | Safety | Daily alert cap resets on RMS crash/restart mid-session |
| F5-03 | Simulation | 🟠 Medium | Reliability | Risk config changes don't invalidate partial cache hits |
| F6-01 | Web | 🟠 Medium | Performance | Blocking `ps` subprocess in async event loop |
| F8-03 | Testing | 🟠 Medium | Maintainability | Private `factory.py` APIs used in `sim_disk_cache.py` |
| F4-03 | Superstructure | ✅ Cleared | Reliability | QuotesBroker XPUB `SNDHWM = 200,000` confirmed |
| F2-02 | CandleMgr | 🟡 Low | Reliability | `CandleManager` SUB socket missing explicit `RCVHWM` |
| F2-04 | SHM | 🟡 Low | Safety | No assertion: `len(symbol_to_index) == NUM_SYMBOLS` |
| F4-04 | Tracks | 🟡 Low | Correctness | `AdaptiveRegime` moneyness switch — entry-only vs mid-trade unclear |
| F4-05 | Tracks | 🟡 Low | Correctness | Opening thrust cutoff exit — zero-bid edge case |
| F3-04 | RMS | 🟡 Low | Correctness | Expiry tag stale after 15:30 on Thursday expiry day |
| F7-04 | Auth | 🟡 Low | Reliability | Upstox auth retry delay not configurable |
| F6-02 | Web | 🟡 Low | Accuracy | macOS 1s `mtime` granularity — 1-tick MTM lag |
| F7-05 | Ops | 🟡 Low | Observability | Stale PIDs in `pids.json` cause false RED health on restart |
| F8-04 | Health | 🟡 Low | Portability | `ps` parsing may silently fail on macOS |
| F5-04 | Simulation | 🟡 Low | Concurrency | `shm_sim_ohlc` SHM name not PID-scoped (safe with sequential batch) |
| F1-01 | Feed | ℹ️ Info | Test | `ConnectionState.max_contracts` hardcoded default |
| F2-03 | CandleMgr | ℹ️ Info | Observability | Relative CSV path not logged as absolute at startup |
| F2-01 | CandleMgr | ℹ️ Info | Observability | No mtime check if volume index refreshed mid-session |
| F1-04 | Feed | ℹ️ Info | Reliability | Unknown key before manifest load may misassign to wrong WS connection |

---

## Priority Action Items

### 🚨 Immediate (Before Next Live Session)
1. **F4-01 / F7-03 [CRITICAL]**: `config/strategies.json` line 82 has `"enable_circuit_breaker": false`. **Change to `true` before any live mode execution.** Add a `CRITICAL` log in `BaseSuperstructure.__init__` if circuit breaker is off and mode is `live`.
2. **F7-01**: `TRADING_IPC_AUTHKEY` env var — verify it is set in production launch scripts. If not, the fallback `"upstox_algo_shared_secret"` from `system.json` is used. Document this in ops runbook.
3. **F3-02 Doc Fix**: Correct `SCORING_ENGINE_3_0.md` reference code snippet from `45.0` to `15.0` (the actual production value). Actual engine is correct — doc is wrong.

### 🟠 Short-Term (Next Sprint)
4. **F3-03**: Persist `RMSService._daily_symbol_counts` to `logs/rms_daily_counts_<date>.json` with process-restart reload.
5. **F8-01**: Add `tests/test_integration_pipeline.py` covering mock feed → SHM → scoring → RMS → paper trade.
6. **F5-01**: Seed `random` in `ColumnarSimEngine` from run parameters for reproducible delayed-fill results.
7. **F6-01**: Move `HealthService._query_ps_metrics()` to `asyncio.to_thread()`.
8. **F2-02**: Add `RCVHWM = 200000` to `CandleManager` ZMQ SUB socket.
9. **F2-04**: Add `assert len(self.symbol_to_index) == NUM_SYMBOLS` at CandleManager startup.

### 🟡 Backlog
10. **F5-03**: Add risk config hash to `SimDiskCache` cache key.
11. **F8-03**: Promote private `factory.py` APIs used by `sim_disk_cache.py` to public.
12. **F7-02**: Add JSON schema validation for all `config/*.json` files at `ConfigManager.__init__`.
13. **F5-02**: Add read lock in `SimulationService` before reading cache dat file slots.
14. **F3-04**: Clamp expiry tag to next week on Thursday after 15:30.

---

## Verified Green Lights (Explicitly Confirmed Sound)

| Component | Verification |
|-----------|-------------|
| Scoring Engine params | Config-driven: `min_candle_elapsed_sec=15s`, `flag_pole_buffer_pct=0.25`, `pure_3bar_expansion_pct=0.0045` ✅ |
| Spin-loop yield | `time.sleep(0.005)` at line 708 of `scoring_engine.py` ✅ |
| QuotesBroker HWMs | XPUB `SNDHWM=200000`, ROUTER `SNDHWM/RCVHWM=100000` ✅ |
| IPC auth key path | `get_ipc_auth_key()` checks env var first, config fallback second ✅ |
| Seqlock protocol | Even/odd sequence counter, up-to-10 retry reader loop ✅ |
| SHM sizing | 799,136 bytes exact match to spec ✅ |
| ZMQ publish thread-safety | `_publish_lock` serializes all `send_multipart()` ✅ |
| Feed status file | Atomic `os.replace()` write ✅ |
| Protected position guard | `keys_to_remove -= protected_keys` unconditional ✅ |
| Convexity scaling | Scale `clip([0.45, 1.25])`, propagated to breakeven/ratchet/decay ✅ |
| Cache key schema | 6-component hash includes track config and data fingerprint ✅ |
| Composite quarantine | Ambiguous legacy trades → `quarantined_legacy_trades.jsonl` ✅ |
| ModeRiskManager | `available_capital = max(0, capital + pnl - committed)` ✅ |
| Boot ID reset | Frontend WS client resets on `server_boot_id` change ✅ |

---

*Last updated: 2026-11-28 19:58 IST — Audit complete. Document will be updated if further token capacity allows.*
