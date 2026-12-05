> [!WARNING]
> **RETIRED PRODUCTION SPEC (`2026-12-05`) — Superseded by [`SCORING_ENGINE_4_0.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/sys/SCORING_ENGINE_4_0.md)**
>
> **Why `3.1` (`E10_W3_CAP3`) was retired**: Across `14` statutory-charge test days (`Nov 16 – Dec 04`, `₹250k`/track), `3.1` (`+₹2,484,373` Delayed, `10/14` green, `5.0%` DD) relied on unsigned `rVOL >= 2.0x` + strict `CLV >= 0.75` + `RoV >= 2.0x`, causing **`-₹167,966` chop bleed on blind `Dec 03`** while missing flow-backed `Dec 04` breakouts (`+₹699k` vs `4.0`'s `+₹919k`). Its static equity `ATR/Spread` shortcut assumed `Delta = 0.50` blindly regardless of contract DTE or premium. **Preserved Baseline**: `3.1` (`"scoring_mode": "e10"`) stays toggleable in config & `ColumnarSimEngine` for future Dec 16 A–Z comparison runs.

# Alpha Scoring Engine 3.1: High-Performance Shared Memory Price Action Engine

> **Document Type**: Quantitative Strategy & System Specification *(ARCHIVED)*  
> **Version**: 3.1 (`E10_W3_CAP3` Production Calibration, Tick-Level Parity & Signal-Resilient SHM)  
> **Supersedes**: [`2026-11-26_SCORING_ENGINE_3_0.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/audits_and_architecture/2026-11-26_SCORING_ENGINE_3_0.md)  
> **Superseded By**: [`SCORING_ENGINE_4_0.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/sys/SCORING_ENGINE_4_0.md)  
> **Status**: **Retired / Archived Baseline (`e10`)**  
> **System Specs**: [`HIGH_LEVEL_DESIGN_2_0.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/sys/HIGH_LEVEL_DESIGN_2_0.md) | [`LOW_LEVEL_DESIGN_2_0.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/sys/LOW_LEVEL_DESIGN_2_0.md) | [`EXECUTION_TRACKS.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/sys/EXECUTION_TRACKS.md)  
> **Empirical Studies**: [`EXPERIMENT_45_51_LEGACY_SUMMARY.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/pre_cycle1_45_51/2026-12-02_EXPERIMENT_45_51_LEGACY_SUMMARY.md) | [`SIMULATION_HYPOTHESIS_REPORT.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/pre_cycle1_45_51/2026-12-02_SIMULATION_HYPOTHESIS_REPORT.md) | [`SCORING_FALSE_POSITIVE_ANALYSIS.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/pre_cycle1_45_51/2026-11-25_SCORING_FALSE_POSITIVE_ANALYSIS.md)  
> **Source Code**: [`strategies/momentum/scoring_engine.py`](file:///Users/yorha/Documents/Trading%20Stuff/strategies/momentum/scoring_engine.py) | [`strategies/momentum/opportunity_pool.py`](file:///Users/yorha/Documents/Trading%20Stuff/strategies/momentum/opportunity_pool.py) | [`core/rms/rms_service.py`](file:///Users/yorha/Documents/Trading%20Stuff/core/rms/rms_service.py) | [`config/strategies.json`](file:///Users/yorha/Documents/Trading%20Stuff/config/strategies.json)  
> **Last Updated**: 2026-12-02

---

## 1. Executive Summary & What Changed from 3.0 to 3.1

**Alpha Scoring Engine 3.1** keeps the binary physical-invariant core of 3.0—zero linear 0–100 composite scores, zero intraday regime multipliers, and strict price-action + volume invariants—while codifying the empirically validated **`E10_W3_CAP3`** production calibration discovered across the 45/51-experiment suite (`Nov 16 – Dec 01, 2026`).

### 3.0 → 3.1 Delta Summary
1. **Dwell Stabilization (`min_candle_elapsed_sec = 15.0`)**: Replaces uncalibrated instant intrabar triggers (and premature 30s/45s drafts) with a `15s` active-candle dwell guard inside `evaluate_universe()`.
2. **Tighter Flag Breakout Zone (`flag_pole_buffer_pct = 0.25`)**: Floors/caps the OLS regression trigger line so Bull breakouts must occur in the **top 25% of pole height** (`max(proj_trigger, pole_high - 0.25 * pole_height)`) and Bear breakdowns in the **bottom 25%** (`min(proj_trigger, pole_low + 0.25 * pole_height)`).
3. **Structural Multi-Bar Impulse Expansion (`pure_3bar_expansion_pct = 0.0045`)**: Requires Pure 3-Candle Impulses to travel at least `0.45%` from the 3-bar opposite extreme before firing, filtering narrow-range wick pokes.
4. **Pole Amplitude Invariant (`min_pole_pct = 0.005`)**: Enforces a minimum `0.50%` low-to-high pole expansion in both `_check_flag_breakout` and `_has_recent_pole`.
5. **Tick-Level Selective Sim/Live Parity (`symbol_indices`)**: `evaluate_universe(now_ts, symbol_indices)` evaluates specific symbols on every tick boundary as well as full 221-symbol sweeps (200 Hz `5ms` sleep in Live SHM spin-loop; per-tick + `250ms` sweeps in `ColumnarSimEngine`).
6. **SHM Detach / Reattach Signal Lifecycle (`SIGUSR1` / `SIGUSR2`)**: `ScoringEngine3` registers `SHM_SIGNAL_DETACH` and `SHM_SIGNAL_REATTACH` handlers so `CandleManager` restarts or orphan cleanups recreate `shm_ohlc_221` without crashing the scoring daemon.
7. **Downstream RMS Governance (`max_alerts_per_symbol_per_day = 3` + ATR/Spread Gate)**: [`RMSService`](file:///Users/yorha/Documents/Trading%20Stuff/core/rms/rms_service.py) pairs 3.1 alerts with a 3-alert/symbol/day churn cap, `max_spread_pct = 0.03`, and `passes_atr_spread_gate(..., min_move_to_spread_mult = 2.0)`.

---

## 2. Production Parameters (`config/strategies.json`)

All active thresholds live under `strategies.momentum` in [`config/strategies.json`](file:///Users/yorha/Documents/Trading%20Stuff/config/strategies.json):

### 2.1 `scoring_engine_3_0` (Engine Key Preserved for Backwards Config Compatibility)
| Parameter | Active Value | Constructor Override | Role |
|---|---:|---|---|
| `enabled` | `true` | — | Enables `ScoringEngine3` pipeline |
| `min_volume_thrust_mult` | `2.0` | Class attr | Minimum `rvol` and `curr_rov / avg_rov` thrust multiple |
| `min_clv` | `0.75` | Class attr | Minimum Close Location Value (`BULL` near high / `BEAR` near low) |
| `invalidation_retrace_pct` | `0.50` | Class attr | Max allowed contraction retracement of pole height (`<= 50%`) |
| `min_pole_pct` | `0.005` | `min_pole_pct` | Minimum `0.50%` pole height (`(high - low) / low`) |
| `max_consolidation_candles` | `5` | Class attr | Maximum contraction bars after pole (`[2..5]` bars) |
| `quarantine_cooldown_sec` | `5.0` | Class attr | Engine quarantine cooldown setting |
| `min_candle_elapsed_sec` | `15.0` | `min_candle_elapsed_sec` | Minimum seconds elapsed in active bar (`Gate 2b`) |
| `flag_pole_buffer_pct` | `0.25` | `flag_pole_buffer_pct` | Top/Bottom 25% pole-height zone floor for OLS breakout |
| `pure_3bar_expansion_pct` | `0.0045` | `pure_3bar_expansion_pct` | Minimum `0.45%` 3-bar range expansion for Pure Impulse |
| `priority_sort` | `"rvol_descending"` | — | `actionable.sort(key=lambda a: a.rvol, reverse=True)` |

### 2.2 Coupled Downstream RMS & Strategy Gates (`E10_W3_CAP3` Envelope)
| Section | Parameter | Active Value | Enforcement Point |
|---|---|---:|---|
| `scoring_engine_3_0` | `max_alerts_per_symbol_per_day` | `3` | `RMSService` & `ColumnarSimEngine` |
| `risk` | `max_spread_pct` | `0.03` | `passes_spread_gate()` (`3.0%` option bid-ask cap) |
| `risk` | `atr_spread_gate_enabled` | `true` | `passes_atr_spread_gate()` |
| `risk` | `atr_spread_gate_mult` | `2.0` | Expected `0.5 * ATR` option move `>= 2.0 * spread_pct` |
| `midday_freeze` | `enabled` | `false` | Kept disabled (`11:30–13:30` and `12:00–13:00` tested negative overall) |
| `momentum` | `entry_freeze_time` / `eod_squareoff_time` | `"15:00"` / `"15:15"` | Execution superstructures & `ColumnarSimEngine` |

---

## 3. Shared Memory Architecture & Spin-Loop Cadence

[`ScoringEngine3`](file:///Users/yorha/Documents/Trading%20Stuff/strategies/momentum/scoring_engine.py#L73) reads lock-free shared memory (`shm_ohlc_221`, defined in [`core/candles/shm_layout.py`](file:///Users/yorha/Documents/Trading%20Stuff/core/candles/shm_layout.py)) across `221` universe symbols × `75` 5-minute bars (`09:15–15:30 IST`):

1. **Seqlock Read (`_read_candle_seqlock`)**: Retries up to `10` times while `sequence_id & 1` (odd = writer active) or `seq1 != seq2`, yielding atomic active-bar structs (`open`, `high`, `low`, `close`, `volume`, `timestamp`, `rvol`, `atr`) in microseconds. In ZeroMQ-disabled simulation mode (`enable_zmq=False`), reads directly from the process-local slice without seqlock contention.
2. **200 Hz Spin-Loop (`run_spin_loop`)**: Calls `evaluate_universe()` followed by `time.sleep(0.005)` (`5 ms` yield). If `_shm_detached` or `self.candles is None`, sleeps `0.05 s` while awaiting `SHM_SIGNAL_REATTACH`.
3. **Fast Per-Bar Guards in `evaluate_universe`**:
   - **Per-bar deduplication**: Skips symbols where `m.status is not None and m.status_bar_idx == bar_idx` (at most 1 breakout alert per symbol per 5-minute bar).
   - **Timestamp activity guard (`Gate 1`)**: Skips when `c["timestamp"] == 0.0` or `c["timestamp"] == m.last_evaluated_ts`.
   - **Candle dwell guard (`Gate 2b`)**: If `min_candle_elapsed_sec > 0.0` (`15.0s`) and `(now_ts - c_ts) < min_candle_elapsed_sec`, defers evaluation until 15 seconds into the active 5m bar.
   - **Institutional `rVOL` gate (`Gate 3`)**: Computes `rvol = float(candle["rvol"])` directly from SHM (populated by `CandleManager`) and skips when `rvol < min_volume_thrust_mult` (`2.0`).
   - **ATR fallback**: Uses `candle["atr"]` if `> 0.0`, otherwise `max(1.0, float(candle["high"] - candle["low"]))`.

```mermaid
flowchart TD
    A["Poll SHM Candle[idx, bar_idx]"] --> B{"Same bar already alerted\nOR c_ts == 0 / stale?"}
    B -- Yes --> Z["Skip"]
    B -- No --> C{"now_ts - c_ts >= 15.0s\nAND rVOL >= 2.0x?"}
    C -- No --> Z
    C -- Yes --> D["Archetype 1:\n_check_flag_breakout()"]
    D -- SetupAlert --> OUT["Collect Alert + mark bar\n& record_breakout(bar_idx)"]
    D -- None --> E{"Recent breakout < 3 bars\nOR recent pole < 5 bars?"}
    E -- Yes --> Z
    E -- No --> F["Archetype 2:\n_check_pure_breakout()"]
    F -- SetupAlert --> OUT
    F -- None --> Z
    OUT --> G["Sort by rVOL descending\n→ OpportunityPool → ZMQ PUB"]
```

---

## 4. Archetype 1: Bull / Bear Flag Breakout (`_check_flag_breakout`)

Evaluated **before** Archetype 2 whenever `bar_idx >= 3` and at least `3` populated historical bars exist inside the lookback window (`lookback = min(7, bar_idx)` closed bars).

### 4.1 Dynamic Pole Search & Boundary Refinement
Searching backwards (`p_start` from `n_hist - 3` down to `0`, trying `pole_len` in `(3, 2, 1)` so the most recent pole is found first and constrained by `p_end <= n_hist - 2` to leave `>= 2` contraction bars):
1. **Directional Unanimity & Amplitude**: All pole candles must be uniformly green (`close >= open` for `BULL`) or red (`close <= open` for `BEAR`), with `init_height > 0.01`, `init_low > 0.0`, and `init_height / init_low >= min_pole_pct` (`0.005`).
2. **Refinement 1 (Backward Extension, max 3 bars)**: Extends `cur_p_start - 1` while `< 3` candles if the earlier candle shares direction, expands pole height by `>= 33%` (`height_increase_pct >= 0.33`), and preserves average volume (`test_avg_vol >= 0.90 * cur_avg_vol`).
3. **Refinement 2 (Trailing Trim)**: Trims the latest candle (`cur_p_end - 1`) while `> 1` candle if the remaining pole still satisfies `trimmed_pct >= min_pole_pct` (`0.005`) and removing it **strictly increases** average pole volume per candle (`trimmed_avg_vol > cur_avg_vol`).

### 4.2 Contraction & Volume Dry-Up Invariants
Let `pole = hist_candles[cur_p_start:cur_p_end]` and `contraction = hist_candles[cur_p_end:]`:
- **Contraction Length**: `2 <= len(contraction) <= max_consolidation_candles` (`5`).
- **Volume Dry-Up**: `mean(pole volume) >= 2.0 * mean(contraction volume)`. Once satisfied, `self.meta[symbol].record_pole(pole_end_bar)` records the actual `pole_end_bar` index.
- **Anti-Reversal Retracement (Evaluated BEFORE OLS)**:
  - **Bull Flag**: `retracement = (pole_high - contr_low) / pole_height <= 0.50` AND `contr_low >= pole_low`.
  - **Bear Flag**: `bear_retracement = (contr_high - pole_low) / pole_height <= 0.50` AND `contr_high <= pole_high`.

### 4.3 Flag Trigger & Breakout Execution Thresholds
1. **OLS Projection + 3.1 Top-25% Pole Zone Buffer**:
   - Fits a degree-1 OLS line `np.polyfit(xs, ys, 1)` across contraction highs (`BULL`) or contraction lows (`BEAR`), projecting `proj_trigger = m * len(contraction) + c_val`.
   - Applies `flag_pole_buffer_pct = 0.25`:
     - **Bull**: `req_trig = max(proj_trigger, pole_high - 0.25 * pole_height)`
     - **Bear**: `req_trig = min(proj_trigger, pole_low + 0.25 * pole_height)`
2. **Rate-of-Volume Thrust (`RoV`)**:
   - `avg_contr_rov = mean(b["volume"] / 300.0 for b in contraction)`
   - `curr_rov = c["volume"] / max(1.0, now_ts - float(c["timestamp"]))`
   - Requires `curr_rov >= 2.0 * avg_contr_rov` (paired with active bar SHM `rvol >= 2.0` from Gate 3).
3. **Close Location Value (`CLV`) & Price Trigger**:
   - **Bull**: `close >= req_trig` AND `(close - low) / max(0.01, high - low) >= 0.75` → emits `FLAG_BULL_BREAKOUT` (`flag_high = pole_high`, `flag_low = contr_low`).
   - **Bear**: `close <= req_trig` AND `(high - close) / max(0.01, high - low) >= 0.75` → emits `FLAG_BEAR_BREAKDOWN` (`flag_high = contr_high`, `flag_low = pole_low`).

---

## 5. Archetype 2: Pure 3-Candle Impulse (`_check_pure_breakout`)

Evaluated only if Archetype 1 returns `None`, `bar_idx >= 3`, and **all anti-chop guards pass**:
- No breakout recorded in the last `3` bars (`m.has_breakout_in_last_n_bars(3, bar_idx)`).
- No pole detected in the last `5` bars (`m.has_pole_in_last_n_bars(5, bar_idx)` or `_has_recent_pole(idx, bar_idx, 5)`, preventing premature entry while a symbol is inside flag contraction).

Using the previous `3` closed bars (`prev = candles[idx, bar_idx - 3 : bar_idx]`, all populated with `open > 0`):
- `combined_high = max(prev["high"])`, `combined_low = min(prev["low"])`
- `avg_thrust = mean(|b["close"] - b["open"]|)`, `baseline_thrust = max(avg_thrust, 0.35 * atr)`
- `avg_rov = mean(b["volume"] / 300.0)`, `curr_rov = c["volume"] / max(1.0, now_ts - float(c["timestamp"]))`

### Direction Checks (`min_volume_thrust_mult = 2.0`, `min_clv = 0.75`, `pure_3bar_expansion_pct = 0.0045`)
- **Pure Bull Impulse (`PURE_BULL_BREAKOUT`)**:
  1. `c["close"] > combined_high`
  2. `((c["close"] - combined_low) / combined_low) >= 0.0045` *(3.1 expansion guard)*
  3. `(c["close"] - c["open"]) >= 2.0 * baseline_thrust`
  4. `curr_rov >= 2.0 * avg_rov`
  5. `(c["close"] - c["low"]) / max(0.01, c["high"] - c["low"]) >= 0.75`
- **Pure Bear Impulse (`PURE_BEAR_BREAKDOWN`)**:
  1. `c["close"] < combined_low`
  2. `((combined_high - c["close"]) / combined_high) >= 0.0045` *(3.1 expansion guard)*
  3. `(c["open"] - c["close"]) >= 2.0 * baseline_thrust`
  4. `curr_rov >= 2.0 * avg_rov`
  5. `(c["high"] - c["close"]) / max(0.01, c["high"] - c["low"]) >= 0.75`

---

## 6. Downstream Priority Dispatch & RMS Contract Resolution

1. **Priority Sort & Alert Stream (`OpportunityPool`)**:
   - Actionable alerts within an evaluation pass are sorted by `rvol` descending and published over ZeroMQ `ipc:///tmp/scoring_alerts_pub.ipc` and persisted to daily JSONL (`logs/alerts/alerts_YYYY-MM-DD.jsonl`).
2. **RMS Strike & Liquidity Filtering ([`core/rms/rms_service.py`](file:///Users/yorha/Documents/Trading%20Stuff/core/rms/rms_service.py))**:
   - Resolves dynamic strike ladder (`ITM2`, `ITM1`, `ATM`, `OTM1`, `OTM2`) via live `QuotesBroker` `REQ/REP` snapshots (`no zero-fabrication fallback`).
   - Enforces [`passes_spread_gate`](file:///Users/yorha/Documents/Trading%20Stuff/core/rms/rms_service.py#L54-L58) (`(ask - bid) / ask <= 0.03`).
   - Enforces [`passes_atr_spread_gate`](file:///Users/yorha/Documents/Trading%20Stuff/core/rms/rms_service.py#L61-L76): `((0.5 * atr / spot) / (ask / spot)) >= 2.0 * ((ask - bid) / ask)`.
   - Enforces `max_alerts_per_symbol_per_day = 3` (tracked per `(symbol, direction)` or symbol key in `RMSService` and identically in `ColumnarSimEngine`) before publishing `OPP.momentum.<symbol>` to execution tracks.

---

## 7. Research Note: `E15` (`Body >= 0.35%` Pure Impulse Filter) Candidate for Next Architecture

In the final 11-session statutory-charge + runner suite (`Nov 16 – Dec 01, 2026`), adding an active-candle body expansion floor on Pure Impulse setups (**`E15_15S_FLAG25_BODY035_SCALED`**: `15s` + `Flag 0.25` + `Pure Body >= 0.35%` + `OptScale + ATR/Spread`) slightly outperformed production **`E10_W3_CAP3`** during Post-Expiry choppy/high-tax sessions (`+₹918,174` vs `+₹765,482` Paper; `₹52,979` vs `₹192,955` DD; `+₹305,740` vs `+₹213,429` Delayed) while trading `11.1%` less (`21,933` vs `24,676`). However, **`E10_W3_CAP3`** retained superior Pre-Expiry convexity (`+₹1,749,389` vs `+₹1,528,123` Paper, `6/6` green, `₹0` DD) and slightly higher 11-day totals (`+₹2,514,872` vs `+₹2,446,297` Paper). With the 45/51-experiment track now formally retired (see [`EXPERIMENT_45_51_LEGACY_SUMMARY.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/experiments/pre_cycle1_45_51/2026-12-02_EXPERIMENT_45_51_LEGACY_SUMMARY.md)), **Scoring Engine 3.1** remains frozen at `E10_W3_CAP3` as the clean baseline for future strategy R&D.
