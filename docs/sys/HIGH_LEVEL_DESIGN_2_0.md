# High-Level Design (HLD) Specification 2.0: Modular Distributed Trading Engine

> **Document Type**: High-Level System Architecture & Operational Guide  
> **Version**: 2.2 (Scoring Engine 4.0 Money-Flow + Deferred RMS Dynamic Greeks ATR, Snapshot-Only Greeks, UI Review/Batch/Health Upgrades)  
> **Last Updated**: 2026-12-05 | **Status**: Active Target Specification (`IMPLEMENTATION_MANIFEST_4_0.md`)  
> **Companion Specs**: [`LOW_LEVEL_DESIGN_2_0.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/sys/LOW_LEVEL_DESIGN_2_0.md) | [`SCORING_ENGINE_4_0.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/sys/SCORING_ENGINE_4_0.md) *(Supersedes [`2026-12-02_SCORING_ENGINE_3_1.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/audits_and_architecture/2026-12-02_SCORING_ENGINE_3_1.md))* | [`EXECUTION_TRACKS.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/sys/EXECUTION_TRACKS.md) | [`WEB_VIEW_FLOW.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/sys/WEB_VIEW_FLOW.md)  
> **Archived ADRs**: [`2026-11-28_ADR_SPEC_2_0.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/audits_and_architecture/2026-11-28_ADR_SPEC_2_0.md) | **Roadmap / Done**: [`IMPROVEMENTS.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/IMPROVEMENTS.md), [`TASKS_DONE.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/TASKS_DONE.md)

---

## Executive Overview

This platform is an event-driven, multi-process algorithmic trading system engineered for Indian NSE equities and F&O derivatives (`Upstox API v2/v3` for market ingestion and `Groww Trading SDK` for live execution), paired with a tick-accurate historical backtester and an institutional browser command center.

The architecture eliminates single-process GIL contention and option-tick flood by separating market data ingestion, 5-minute candle aggregation, option quote caching, breakout detection, strike/risk qualification, trade execution, and web telemetry into **independent OS processes** communicating over **MessagePack ZeroMQ IPC sockets** and **lock-free Seqlock Shared Memory (`shm_ohlc_221`)**.

---

## 1. High-Level System Architecture

```mermaid
flowchart TB
    OP["Operator: runner.py CLI / Web Admin Control Plane"]

    subgraph PRE["1. Pre-Market Preparation Pipeline"]
        IM["Instrument Master Fetcher\n(core/instruments/master_fetcher.py)"]
        FIL["F&O Universe Filter\n(core/instruments/instrument_filter.py)"]
        VOL["30-Day 1m Volume Indexer\n(core/volume/volume_index.py)"]
        MAN["Subscription Manifest Builder\n(core/instruments/subscription_manifest.py)"]
        CLEAN["Maintenance Cleanup\n(core/instruments/cleanup.py)"]
        IM --> FIL --> MAN
        FIL --> VOL --> MAN
        MAN --> CLEAN
    end

    subgraph CORE["2. Core Data & RMS Tier (Decoupled from Strategy Lifecycle)"]
        FH["FeedHandler (Dual-WS Sharding / REST / Mock)\ncore/feed/feed_handler.py"]
        MR["MarketRecorder (Dual Parquet)\ncore/recorder/market_recorder.py"]
        CM["CandleManager (SHM Owner + Signal Lifecycle)\ncore/candles/candle_manager.py"]
        QB["QuotesBroker (LVC + Heartbeat + EQ/OPT)\ncore/quotes/quotes_broker.py"]
        RMS["RMSService (Strikes, Spread/ATR Gates, Cap)\ncore/rms/rms_service.py"]

        FH -->|"ZMQ PUB: feed_equity.ipc (TICK.EQ)"| CM
        FH -->|"ZMQ PUB: feed_options.ipc (TICK.OPT)"| QB
        FH -->|"TICK.EQ & TICK.OPT"| MR
        MR --> REC[("recordings/YYYY-MM-DD/\nequity_ticks & option_depth")]
        CM -->|"Single Writer: 16B Seqlock + 48B Bars"| SHM[("shm_ohlc_221\n221 × 75 Bars (~781 KB)")]
        QB <-->|"ROUTER/REQ: quotes_router.ipc"| RMS
    end

    subgraph ALPHA["3. Signal & Opportunity Tier"]
        SE["ScoringEngine4 (200Hz Spin Loop, Money-Flow ER)\nstrategies/momentum/scoring_engine.py"]
        SHM -.->|"Lock-Free Seqlock Read (< 2 us)"| SE
        SE -->|"ZMQ PUB: scoring_alerts_pub.ipc"| RMS
        RMS -->|"ZMQ PUB: rms_strike_pub.ipc\n(OPP.<strategy_id>.<symbol>)"| EXEC
    end

    subgraph EXEC["4. Execution Tier (Process per Mode × Track)"]
        PAPER["PaperSuperstructure\nexecution/superstructures/paper.py"]
        DELAY["DelayedSuperstructure\nexecution/superstructures/delayed.py"]
        LIVE["LiveSuperstructure + Groww\nexecution/superstructures/live.py"]
        QB -->|"XPUB: quotes_stream.ipc\n(Option Ticks + EQ LTP + Heartbeat)"| PAPER & DELAY & LIVE
        LIVE --> GROWW["GrowwAPI SDK (Resting SL & Reconcile)"]
        PAPER & DELAY & LIVE --> JRNL[("recordings/YYYY-MM-DD/journal/\njournal_<mode>_<track>.jsonl")]
    end

    subgraph WEB_SIM["5. Web UI, Observability & Historical Simulation"]
        WSRV["AnalyticsWebServer (web/server.py:8080)"]
        LS["LiveService (WS /api/live/ws)"]
        ADM["AdminService + HealthService\n(Controls + IST Log Inspector)"]
        SIMS["SimulationService + ColumnarSimEngine\n(Worker Process + Polars + Min-Heap)"]
        CACHE[("cache/simulations/\nYYYY-MM-DD.dat & .idx.json")]

        RMS & QB --> WSRV
        JRNL -.-> WSRV
        SHM -.-> WSRV
        WSRV --> LS & ADM & SIMS
        SIMS <--> CACHE
        REC -.-> SIMS
    end

    OP --> PRE
    OP --> CORE
    OP --> ALPHA
    OP --> EXEC
    OP --> WEB_SIM
```

---

## 2. Repository Structure & Runtime Artifacts

```text
Trading Stuff/
├── runner.py                             # Unified CLI entrypoint (prepare, core, start, web, sim, replay, status, stop, test)
├── config/
│   ├── system.json                       # IPC socket URLs, buffer sizes, SHM parameters, log thresholds
│   ├── instruments.json                  # Exchange filters, WS shard caps, manifest/filtered paths
│   ├── execution.json                    # paper, paper_delayed, sim, live (Groww) parameters & freeze times
│   ├── strategies.json                   # Scoring Engine 4.0 (ER + Dyn ATR, 3.1 'e10' baseline preserved), OptScale, risk gates
│   └── tracks/
│       ├── default.json                  # Active 23-track ensemble (9 v1 + 14 v2 tracks incl. 7 *_runner twins)
│       ├── v1.json                       # 9 active v1 tracks (fast_momentum, trend_pullback, trend_pullback_runner)
│       └── v2.json                       # 14 active multi-regime v2 tracks (incl. 6 *_runner uncapped tracks)
├── core/
│   ├── auth/                             # Upstox OAuth & Groww TOTP token generators
│   ├── candles/                          # CandleManager (Lee-Ready buy/sell vol) & SHM layout/lifecycle (shm_layout.py)
│   ├── common/                           # ipc_schemas.py, logging_utils.py (IST), symbol_utils.py, time_utils.py
│   ├── config/                           # ConfigManager & trading calendar/schedule helpers
│   ├── feed/                             # Dual-WS FeedHandler, Upstox protobuf parser, ProtectedPositionRegistry, Replay
│   ├── instruments/                      # Instrument master sync, F&O filter, subscription manifest, cleanup
│   ├── ops/                              # Canonical operational helpers shared between runner.py & Web Admin
│   ├── quotes/                           # QuotesBroker (LVC w/ Greeks for snapshots, XPUB stream quotes-only, 1s HB)
│   ├── recorder/                         # Lossless dual-stream Parquet MarketRecorder
│   ├── rms/                              # Decoupled RMSService (strike resolution, Dynamic Greeks ATR_min, cap) & ModeRiskManager
│   └── volume/                           # 30-day 1m baseline volume indexer
├── strategies/
│   └── momentum/                         # ScoringEngine4 (ER 4.0 + 3.1 e10 baseline switch) & OpportunityPool
├── common/
│   ├── interfaces.py                     # ExecutionContext, OrderRequest/Result (w/ tick latency ts), TradeState
│   └── tracks/                           # BaseTrack, CompositeTrack, v1/v2 tracks + VolatilityExpansionRatchet & AdaptiveRegimeRatchet
├── execution/
│   └── superstructures/                  # BaseSuperstructure (--continue recovery & quarantine), Paper, Delayed, Live
├── simulation/
│   └── columnar_sim_engine.py            # Event-driven min-heap backtester (Polars + SHM + date-gated Pre-Greeks fallback)
├── web/
│   ├── server.py                         # aiohttp HTTP + WebSocket API server
│   ├── live_service.py                   # Live MTM, per-mode Net Avg P&L, latency telemetry & journal aggregator
│   ├── historical_service.py             # Past-session journal reader & mode-safe overview API
│   ├── alert_service.py                  # RMS-qualified ActionableOpportunity feed & SHM candle overlay
│   ├── candle_service.py                 # 5m OHLCV aggregation for UI modals
│   ├── simulation_service.py             # Multiprocess simulation orchestration, multi-capital batches & disk cache clear
│   ├── sim_disk_cache.py                 # Per-(date, mode, track) fixed-slot binary disk cache & index
│   ├── batch_analytics.py                # Cross-session Avg Rank, 2nd-Order Cum Rank, DD, Calmar & CSV/MD export
│   ├── regime_classifier.py              # Session market regime classifier & cache
│   ├── admin_service.py                  # Operational UI control plane & audit log
│   ├── health_service.py                 # Split Core/Strategy health probes, Ack reset & IST log inspector
│   └── static/                           # Hamburger-collapsible sidebar SPA & charts
├── ui/                                   # Legacy curses dashboard (retired in favor of Web UI)
├── scripts/                              # Distributed process launcher (run_distributed.py) & experiment runners
├── data/
│   ├── index/                            # 30-day volume indices (index.json, index_YYYYMMDD.json)
│   └── manifest/                         # Generated WS/poll subscription manifests
├── logs/
│   ├── alerts/                           # Setup alerts & RMS ActionableOpportunity archives
│   ├── exec_logs/                        # Service logs (*.log in standardized IST format)
│   ├── trade_journals/                   # Execution CSV/JSONL archives
│   ├── pids.json                         # Live distributed process registry
│   └── active_positions.json             # ProtectedPositionRegistry persistence
├── recordings/YYYY-MM-DD/
│   ├── equity_ticks.parquet              # Lossless cash equity ticks
│   ├── option_depth.parquet              # Lossless 5-level option order book ticks + Live Greeks
│   └── journal/                          # Session trade journals (journal_<mode>_<track>.jsonl + quarantined_legacy_trades.jsonl)
├── cache/simulations/                    # Per-date append-only fixed-slot binary caches (*.dat & *.idx.json)
├── docs/
│   ├── sys/                              # Source-of-truth HLD, LLD, Scoring 4.0, Execution Tracks, Web View Flow
│   ├── live/                             # Implementation Manifest, TASKS_DONE.md, pruned IMPROVEMENTS.md & journals
│   └── archive/                          # ADRs, historical evolution docs, retired 3.1 spec & daily logs
└── tests/                                # Automated unittest suites across 28+ test files
```

---

## 3. Core Data Tier, IPC & Shared Memory

### 3.1 Dual-WebSocket Sharded Ingestion (`core/feed/`)
- **Hard Strike Cap Compliance**: Upstox v3 limits each WebSocket connection to 2,000 subscribed keys. `FeedHandler` runs **two parallel WebSocket connections**, deterministically sharding the ~215 NSE F&O equities (plus pinned `NIFTY` / `NIFTY 50` on Connection 0) via `zlib.crc32(symbol) % num_connections` alongside their dynamic ATM $\pm 3$ CE/PE chains.
- **Strict Stream Split**: Underlying cash equity ticks emit on `ipc:///tmp/feed_equity.ipc` (`TICK.EQ`); 5-level option book updates emit on `ipc:///tmp/feed_options.ipc` (`TICK.OPT`). Analytical candle/scoring components never process raw option noise.
- **Protected Position Guard**: [`ProtectedPositionRegistry`](file:///Users/yorha/Documents/Trading%20Stuff/core/feed/position_registry.py) tracks active contracts in `logs/active_positions.json` across `live`, `paper`, and `paper_delayed`, preventing dynamic ATM shifting from unsubscribing open trades and refreshing subscriptions on every WebSocket reconnect.
- **Half-Open Socket Watchdog & Stale Telemetry**: WebSocket workers enforce protocol keepalives (`ping_interval=20s`, `ping_timeout=10s`), market-hours-aware `ws.recv()` watchdogs (`30s` active session / `120s` off-hours), non-fatal startup auth retries inside worker loops, unbuffered `FlushingRotatingFileHandler` IST logging (`logs/exec_logs/feed_handler.log`), and atomic `logs/feed_status.json` health reporting to [`HealthService`](file:///Users/yorha/Documents/Trading%20Stuff/web/health_service.py).

### 3.2 Shared Memory Layout & Signal Lifecycle (`core/candles/`)
- **Deterministic Buffer**: `CandleManager` owns `shm_ohlc_221` across `221` F&O symbols × `75` five-minute bars/day (`09:15–15:30 IST`). Each symbol begins with a 16-byte `SEQLOCK_DTYPE` header followed by `75 × 48B` `CANDLE_DTYPE` structs (**`799,136` bytes total ≈ `780 KB`**, L2-cache resident on Linux with `FORCE_POSIX_SHM=1` under `/dev/shm`, and backed by mmap `/tmp/shm_ohlc_221.shm` via `MmapSharedMemoryAdapter` on macOS/sandboxes).
- **Lock-Free Reads**: `ScoringEngine3` and `AlertService` validate matching odd/even sequence counters before and after reading structs in under $2\ \mu\text{s}$.
- **Explicit Consumer Signaling**: `SHM_CONSUMER_ROLES` (`scoring_engine`, `web_server`) handle `SHM_SIGNAL_DETACH` (`SIGUSR1`) and `SHM_SIGNAL_REATTACH` (`SIGUSR2`). When `CandleManager` starts/restarts or stops, or when health checks clean an orphaned SHM while `CandleManager` is offline, live consumers cleanly release and reattach handles without interfering with `exec_*` processes (where `SIGUSR1`/`SIGUSR2` control freeze/unfreeze).

### 3.3 Ticker Plant & Core-Decoupled RMS (`core/quotes/`, `core/rms/`)
- **`QuotesBroker`**: Maintains an in-memory Last Value Cache (`LVC`) retaining live `bid`/`ask`/depth **plus option Greeks** (`delta`, `gamma`, `theta`, `vega`, `iv`, `oi`). Synchronous `ROUTER` snapshots (`GET_QUOTES` / `GET_SNAPSHOT` on `ipc:///tmp/quotes_router.ipc`) transmit Greeks cleanly to `RMSService`; streaming `XPUB` updates (`QUOTE.*` on `ipc:///tmp/quotes_stream.ipc`) omit Greeks fields so execution tracks incur zero extra payload overhead.
- **Decoupled `RMSService`**: Runs independently in the Core tier (`runner.py core --rms` or standalone `rmsservice`), resolves `ITM2..OTM2` contracts against `QuotesBroker` snapshots, enforces `max_spread_pct = 0.03`, **deferred Dynamic Greeks `ATR_min` gating (`solve_dynamic_atr_min`, `DYN_ATR_TIGHT`)**, `passes_atr_spread_gate`, zero synthetic quote fabrication, and daily alert cap (`max_alerts_per_symbol_per_day = 3`), publishing `ActionableOpportunity` packets (with individual qualifying option contracts!) on `OPP.<strategy_id>.<symbol>` for both execution tracks and Web UI Alerts.

---

## 4. Alpha Detection, Execution Tracks & Risk Governance

### 4.1 Scoring Engine 4.0 (`ER_RV25 + Deferred RMS Dynamic ATR_min`)
- Full mathematical equations & non-quant walkthrough live in [`SCORING_ENGINE_4_0.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/sys/SCORING_ENGINE_4_0.md) (while retired `3.1` [`2026-12-02_SCORING_ENGINE_3_1.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/audits_and_architecture/2026-12-02_SCORING_ENGINE_3_1.md) stays toggleable as `"scoring_mode": "e10"` for comparative A–Z testing).
- Operates a 200 Hz lock-free spin-loop over `shm_ohlc_221` evaluating directional money-flow (`buy_volume`/`sell_volume` Lee-Ready uptick/downtick tracking in `CandleManager`), `rVOL >= 2.5x`, `CLV >= 0.55`, `RoV >= 1.5x`, and body-normalized `effort_res` (`>= 1.10` Flag / `>= 1.25` Pure) **without** an equity ATR gate, delegating per-contract Dynamic ATR qualification cleanly to `RMSService`.

### 4.2 Execution Tracks, Composite Determinism & Convexity Scaling
- Full catalog lives in [`EXECUTION_TRACKS.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/sys/EXECUTION_TRACKS.md).
- **23 Active Default Tracks** (`config/tracks/default.json`):
  - **v1 (`9` tracks)**: `fast_momentum_{ITM,ATM,OTM}`, `trend_pullback_{ITM,ATM,OTM}`, and `trend_pullback_runner_{ITM,ATM,OTM}` (uncapped runner).
  - **v2 (`14` tracks)**: `structural_convexity_ATM` (+ `_runner`), `opening_thrust_convex_ATM` (+ `_runner`), `micro_chandelier_ITM1` (+ `_runner`), `volatility_expansion_ATM`, `volatility_expansion_ratchet_ATM` (+ `_runner`), `adaptive_regime_ATM`, `adaptive_regime_ratchet_ATM` (+ `_runner`), and `trend_pullback_v2_ITM1` (+ `_runner`).
  - **Uncapped Ratchet Runners & 600s Stale-Ratchet Timer**: All `7` ratcheting tracks have `*_runner` twins (`disable_target=True`, `target_price=0.0`, `ratchet_stale_timeout_sec=600.0` -> `RATCHET_STALE_TIMEOUT`, continuous convexity-scaled `+2%` steps above `+3%` on `micro_chandelier_runner`) to keep capital in strong winners and curb high-churn fee drag.
  - **Retired From Defaults (Preserved for Experiments)**: `gamma_runner_OTM2` (`2026-11-26`), `fixed_target_{ITM,ATM,OTM}`, `delta_scalp_ITM2`, and `composite_shared_{ITM,ATM,OTM}` (`2026-11-29`, retired due to high-churn fee erosion / 2-archetype composite redundancy; still instantiable via explicit `track_filter` or custom `strategy_cfg`).
- **Proportional Option Convexity Scaling**: On every entry, `BaseTrack` computes `convexity_scale = clip(reference_premium_pct / prem_pct, min_scale=0.45, max_scale=1.25)` and scales **not only targets and spread-floored stop-losses**, but also `breakeven_trigger_pct`, `trailing_step_pct`, tiered ratchets, `FastMomentum` decay slopes, and stagnation/velocity profit floors so pre-expiry and post-expiry sessions maintain consistent exit geometry.
- **Composite `origin_track` Determinism**: Every `TradeState` persists `origin_track` and `sub_track_rule` across journals (`recordings/<date>/journal/`). During `--continue` recovery, `CompositeTrack.add_recovered_trade()` strictly validates attribution and quarantines ambiguous legacy records into `quarantined_legacy_trades.jsonl`.
- **Mode Isolation & Live Groww Guardrails**: Every `(mode, track)` executes in its own child process (`execution/superstructures/`). Live execution uses `GrowwAPI` with resting broker SL orders, automatic replace-before-25 modifications, broker position reconciliation (`reconcile`), and universal disk + ZMQ freeze controls (`runner.py freeze / stop-live`).
- **Canonical Transaction Charges (`core/common/charges.py`)**: All live, execution-track, simulation, and web reporting flows compute round-trip charges uniformly as `((2 * 20) + 0.23% * (sell_price * qty)) * 1.18` (`₹20` entry + `₹20` exit + `0.23%` sell premium + `18%` GST; `₹23.60` open entry leg).

---

## 5. Columnar Backtesting & Fixed-Slot Disk Cache

- **`ColumnarSimEngine` (`simulation/columnar_sim_engine.py`)**: Loads recorded Parquet streams once per worker job and runs an event-driven chronological min-heap interleaving every equity tick, option depth tick, delayed order fill, and 1.0s heartbeat with production scoring/RMS/track code parity.
- **Append-Only Fixed-Slot Cache (`web/sim_disk_cache.py`)**: Persists both `paper` and `paper_delayed` track outputs under `cache/simulations/<YYYY-MM-DD>.dat` + `<YYYY-MM-DD>.idx.json`, keyed by `(date, mode, track_name, track_config, mode_global_settings, data_fingerprint)` (`cache_schema = 3`).
- Each slot uses a fixed 256-byte binary header (`HEADER_STRUCT`, CRC32-verified) and fixed `262,144`-byte aligned frames so partial track subsets reuse unchanged tracks from disk, new tracks append cleanly to EOF, and Cold Runs (`cold_run_modes`) overwrite matching slots in-place without shifting neighbors.

---

## 6. Operational Plane, Structured IST Logging & Verification

- **CLI & Web Control Plane parity (`core/ops/operations.py`)**: Both `runner.py` and the Web UI **Admin Control Plane** share canonical operations for Pre-Market steps, selective Core launches, granular per-`(mode, track)` Strategy starts/stops, Groww TOTP auth refresh, Freeze/Unfreeze, REST-fallback toggle, Broker Reconciliation, and Post-Market archival/pruning.
- **IST Structured Logging & System Health**: [`core/common/logging_utils.py`](file:///Users/yorha/Documents/Trading%20Stuff/core/common/logging_utils.py) formats all daemon and web logs as `[YYYY-MM-DD HH:MM:SS.mmm IST] [LEVEL] [LOGGER] Message` under `logs/exec_logs/`. [`HealthService`](file:///Users/yorha/Documents/Trading%20Stuff/web/health_service.py) surfaces process/IPC/SHM liveness and triggers immediate **RED** banners on logged `ERROR`/`CRITICAL` entries.
- **Automated Verification**: `.venv/bin/python runner.py test` runs **`171` unit/integration tests** across **`28` test files** in `tests/` (`core`, `common`, `execution`, `strategies`, `simulation`, `ui`).
