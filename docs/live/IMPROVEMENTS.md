# Platform Enhancements & Non-Critical Backlog (`IMPROVEMENTS.md`)

**Last Cleaned / Pruned**: `2026-12-05` *(Prior P0/P1 live, RMS, Sim, UI & Latency items promoted into [`IMPLEMENTATION_MANIFEST_4_0.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/IMPLEMENTATION_MANIFEST_4_0.md); completed/superseded items archived in [`2026-12-05_TASKS_DONE.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/daily_logs/2026-12-05_TASKS_DONE.md))*

> **Rule of This File**: Only **non-blocking enhancements (P2+)** and future research hooks live here. All mission-critical **P0/P1** work for Scoring Engine 4.0 and live readiness is tracked cleanly inside [`IMPLEMENTATION_MANIFEST_4_0.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/IMPLEMENTATION_MANIFEST_4_0.md).

---

## 1. Architecture, Config & Recording Enhancements (Post-Launch)

1. **Modular Multi-Strategy Plugin Architecture (`BaseStrategy`, `strategies/registry.py`)**:
   - Generalize strategy lifecycle above the decoupled Core `RMSService` (`OPP.<strategy_id>.<symbol>`) once an additional orthogonal strategy (e.g., future `Dec 16` validated strategies) justifies multi-strategy hosting.
2. **Web UI Config Manager with Immutable Presets (`base`, `live`, `simulation`) & Derived Profiles**:
   - Store versioned read-only root presets under `config/presets/` with sparse user overrides under `config/profiles/*.json`, inspectable and schema-validated from UI Admin.
3. **Parameter Optimization Layer (LP/MILP Allocation + Surrogate Exit Search)**:
   - After `Dec 16` Stage B (30-day dataset) establishes the optimal `1`-lot frontier and multi-lot scaling rules ([`FUTURE_PLAN_DYNAMIC_SCORING_DEC16.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/FUTURE_PLAN_DYNAMIC_SCORING_DEC16.md)), expose walk-forward constrained parameter neighborhood validation from Batch Analytics.
4. **Lock-Free Staged $\to$ Master Trade Journal Pipeline (`recordings/YYYY-MM-DD/journal/.staging/`)**:
   - Stage per-process JSONL files lock-free during market hours and atomically collate into `master_trades.jsonl` + summary Parquet on exit / `post-market`.
5. **Fast Shard-Based `MarketRecorder` & Explicit Collation CLI (`MED-04`)**:
   - Replace periodic `read_parquet + pl.concat + rewrite` in [`MarketRecorder`](file:///Users/yorha/Documents/Trading%20Stuff/core/recorder/market_recorder.py) with `<5ms` immutable part-file shards collated on exit / `runner.py collate`.
6. **Hot-Path Micro-Optimizations Beyond Core Sim Index**:
   - Precompute `CandleManager` `(221, 75)` 5m baseline volume sums at `__init__` and integer IST epoch math.
   - `ScoringEngine` `last_seen_seq[idx]` skip check for unchanged SHM symbols.
   - `BaseTrack` `O(1)` `trades_by_token` / `trades_by_underlying` maps & `LiveService` byte-offset incremental journal tailing + `state_version` WebSocket broadcast skipping.
7. **Signal-Anchored Delayed Targets & Stale-Chase Guard**:
   - Keep `paper_delayed` / `live` `trade.target_price` anchored strictly to signal-time `entry_ask` while anchoring `stop_loss` to realized `fill_price` (alongside aborting chases where remaining upside fails fee buffer). *(Requires re-checking against `81%–88%` delayed parity once implemented.)*
8. **Forward `Nifty 50` & `India VIX` Overlay + `cli/` Subpackage Split**:
   - Verify `NSE_INDEX:Nifty 50` / VIX flow in `equity_ticks.parquet` and modularize `runner.py` commands under `cli/` alongside optional `/api/health/topology` SVG diagram (`S6-02`).

---

## 2. Alpha R&D Backlog (Queued for [`FUTURE_PLAN_DYNAMIC_SCORING_DEC16.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/FUTURE_PLAN_DYNAMIC_SCORING_DEC16.md))

1. **5-Bar `recent_pole` Flow Bypass (`EXP-B1-POLE-UNLOCK`) & ML Exits (`Hybrid Greeks` / `SL_ONLY`)**: Re-test across `15` blind December days including `<= 7 DTE` Live Gamma before promoting over Zero-ML Engine 4.0.
2. **Additional Pattern Archetypes (`Part 3 B`)**: Opening Range Compression (`ORB_COIL`), Cross-Sectional Leader/Laggard Dispersion, and 5-Level Orderbook Depth Imbalance (`bids`/`asks`).
3. **Configurable Candle Timeframes (`3m / 5m / 15m` via `BAR_DURATION_SEC`) & Opening Bar Gap Guard (`bar_idx == 0`)**: Separate 09:15–09:20 auction volume distortions cleanly after core 5m Engine 4.0 validation.

---

## 3. Low-Priority / Residual Cleanup Items

| ID | Component | Location | Residual Action |
|---|---|---|---|
| **Mock Gateway** | Live Dev Harness | `runner.py mock-broker` | Dedicated `MockGrowwGateway` fault-injection simulator against `quotes_stream.ipc`. |
| **MED-09 (rem)** | `CandleService` & `LiveService` | [`candle_service.py:55`](file:///Users/yorha/Documents/Trading%20Stuff/web/candle_service.py#L55), [`live_service.py:49`](file:///Users/yorha/Documents/Trading%20Stuff/web/live_service.py#L49) | Tighten `token` precedence before `symbol` fallback and make `LiveService.start()` idempotent if called twice. |
| **DEAD-002..003** | `FeedHandler` | [`core/feed/feed_handler.py`](file:///Users/yorha/Documents/Trading%20Stuff/core/feed/feed_handler.py) | Prune residual unused imports left after dual-WS migration. |

---

## Pruned / Promoted Disposition (`2026-12-05`)
- **Promoted to Active P0/P1 Manifest ([`IMPLEMENTATION_MANIFEST_4_0.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/IMPLEMENTATION_MANIFEST_4_0.md))**: Live Circuit Breaker & Null-Client Guards (`F4-01/S1-01/S1-04`), Multi-Process Live State Partitioning & Groww SL Tick Rounding/Recovery (`Part 2 #1, #4–7`), `RMSService` Restart Persistence & Post-15:30 Thursday Rollover (`F3-03/F3-04`), `ConfigManager.validate()` (`S1-03`), `QuotesBroker` Stale LVC Pruning (`MED-03`), `live_tab.js:149` Current Budget Falsy-Zero Fix (`#9`), Async `ps` Health Probe (`F6-01`), `/api/live/ws` Overlap Guard (`F6-03`), `SimDiskCache` Read Locks (`F5-02/F8-03`), `ColumnarSimEngine` Flat Options Index (`Part 4 #2`), and Test Suite SHM/IPC Sandbox Hardening (`Part 1 #6`).
- **Removed / No Longer Required**: Legacy `ScoringEngine3` OLS-clamping / `E15` body-035 tweaks *(superseded by Scoring Engine 4.0)*, plus all `CLAUDE_AUDIT` false alarms & previously resolved items already migrated into [`2026-11-30_TASKS_DONE.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/daily_logs/2026-11-30_TASKS_DONE.md) and [`2026-12-05_TASKS_DONE.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/daily_logs/2026-12-05_TASKS_DONE.md).

