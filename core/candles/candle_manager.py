"""
CandleManager: Single Writer & Owner of Fixed Shared Memory Segment (shm_ohlc_221).
Aggregates live 5-minute OHLCV bars for 221 F&O equities aligned to wall-clock boundaries (09:15-15:30 IST).
Computes incremental Wilder's ATR-14 on bar closes.
Calculates strict current candle rVOL with linear intra-minute extrapolation against 30-day baseline.
Synchronizes updates via 16-byte Seqlock headers for microsecond lock-free reader access.
"""
import argparse
import csv
import json
import math
import os
import signal
import sys
import time
from datetime import datetime
from typing import Dict, List, Optional, Tuple
import numpy as np
import zmq

from core.candles.shm_layout import (
    CANDLE_DTYPE,
    SEQLOCK_DTYPE,
    NUM_SYMBOLS,
    NUM_BARS,
    SHM_NAME,
    SHM_SIGNAL_DETACH,
    SHM_SIGNAL_REATTACH,
    create_or_attach_shm,
    get_shm_views,
    shm_exists,
    signal_shm_consumers,
    unlink_shm,
)
from core.common.logging_utils import get_logger
from core.common.symbol_utils import normalize_instrument_token
from core.common.ipc_schemas import unpack_message
from core.common.time_utils import IST
from core.config.trading_schedule import get_trading_schedule, NSE_SCHEDULE

logger = get_logger("CANDLE_MANAGER")
DEFAULT_FEED_SUB_IPC = "ipc:///tmp/feed_equity.ipc"


class CandleManager:
    def __init__(
        self,
        sub_ipc: Optional[str] = None,
        shm_name: str = SHM_NAME,
        universe_csv: str = "data/filtered.csv",
        baseline_file: str = "data/index/index.json",
        exchange: str = "NSE",
        enable_zmq: bool = True,
        pids_file: str = os.path.join("logs", "pids.json"),
        manage_consumer_signals: bool = True,
    ):
        from core.config.config_loader import get_config_manager
        cfg = get_config_manager()
        ipc_endpoints = cfg.get_ipc_endpoints()
        self.sub_ipc = sub_ipc or ipc_endpoints.get("feed_equity_ipc", DEFAULT_FEED_SUB_IPC)
        self.shm_name = shm_name
        self.universe_csv = universe_csv
        self.baseline_file = baseline_file
        self.schedule = get_trading_schedule(exchange)
        self.running = False
        self.enable_zmq = enable_zmq
        self.pids_file = pids_file
        self.manage_consumer_signals = bool(manage_consumer_signals)

        # Load 221 Universe symbols
        self.symbol_to_index: Dict[str, int] = {}
        self.index_to_symbol: List[str] = []
        self._load_universe()

        # Load 30-Day 1-minute volume baseline table (221, 375)
        self.volume_baseline = np.zeros((NUM_SYMBOLS, 375), dtype=np.float64)
        self._load_volume_baseline()

        # Handle existing stale/active SHM cleanly: notify consumers -> unlink -> create fresh -> reattach
        had_existing_shm = shm_exists(self.shm_name)
        if had_existing_shm:
            if self.manage_consumer_signals:
                detached_pids = signal_shm_consumers(SHM_SIGNAL_DETACH, pids_file=self.pids_file)
                if detached_pids:
                    logger.warning(
                        f"Existing SHM '{self.shm_name}' detected on startup; signaled consumers {detached_pids} to detach."
                    )
                    time.sleep(0.05)
            unlink_shm(self.shm_name)

        # Allocate and own Shared Memory (Single Writer)
        logger.info(f"Initializing Shared Memory segment '{self.shm_name}' (777 KB)...")
        self.shm = create_or_attach_shm(name=self.shm_name, create=True)
        self.headers, self.candles = get_shm_views(self.shm)

        # Initialize memory with zeros (and neutral 0.50 buy_share)
        self.headers[:] = 0
        self.candles[:] = 0
        self.candles["buy_share"] = 0.5

        if self.manage_consumer_signals:
            reattached_pids = signal_shm_consumers(SHM_SIGNAL_REATTACH, pids_file=self.pids_file)
            if reattached_pids:
                logger.info(
                    f"Signaled SHM consumers {reattached_pids} to reattach to fresh SHM '{self.shm_name}'."
                )

        # In-memory incremental calculation state per symbol
        self.atr14 = np.zeros(NUM_SYMBOLS, dtype=np.float64)
        self.prev_close = np.zeros(NUM_SYMBOLS, dtype=np.float64)
        self.prev_cum_vol = np.zeros(NUM_SYMBOLS, dtype=np.int64)
        self.bar_start_vol = np.zeros(NUM_SYMBOLS, dtype=np.int64)
        self.min_start_vol = np.zeros(NUM_SYMBOLS, dtype=np.int64)
        self.vol_at_min_edges = np.zeros((NUM_SYMBOLS, 5), dtype=np.int64)
        self.current_bar_idx = np.full(NUM_SYMBOLS, -1, dtype=np.int32)
        self.current_min_idx = np.zeros(NUM_SYMBOLS, dtype=np.int32)
        self._has_recorded_vol = np.zeros(NUM_SYMBOLS, dtype=bool)
        # Engine 4.0 Lee-Ready uptick/downtick money-flow accumulators (RAM-only)
        self.last_ltp_sym = np.zeros(NUM_SYMBOLS, dtype=np.float64)
        self.last_tick_sign_sym = np.ones(NUM_SYMBOLS, dtype=np.int8)
        self.bar_buy_vol = np.zeros(NUM_SYMBOLS, dtype=np.float64)
        self.bar_sell_vol = np.zeros(NUM_SYMBOLS, dtype=np.float64)

        # ZeroMQ Subscriber (only when enable_zmq is True)
        if self.enable_zmq:
            self.ctx = zmq.Context()
            self.sub = self.ctx.socket(zmq.SUB)
            self.sub.setsockopt(zmq.LINGER, 0)
            self.sub.setsockopt(zmq.RCVHWM, 200000)
            self.sub.setsockopt(zmq.SUBSCRIBE, b"TICK.EQ")
            self.sub.connect(self.sub_ipc)
        else:
            self.ctx = None
            self.sub = None

    def _load_universe(self) -> None:
        """Load exactly active 221 symbols from data/filtered.csv and build token mapping."""
        symbols = []
        extra_keys: Dict[str, int] = {}

        if os.path.exists(self.universe_csv):
            with open(self.universe_csv, "r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    sym = (
                        row.get("trading_symbol")
                        or row.get("tradingsymbol")
                        or row.get("symbol")
                        or row.get("display_name")
                    )
                    if sym:
                        sym = sym.strip().upper()
                        idx = len(symbols)
                        symbols.append(sym)
                        # Also map instrument key if present
                        ik = row.get("upstox_instrument_key") or row.get("instrument_key")
                        if ik:
                            extra_keys[ik.strip()] = idx
                            extra_keys[normalize_instrument_token(ik.strip())] = idx
        else:
            logger.warning(f"{self.universe_csv} not found. Generating default slot index.")
            symbols = [f"STOCK_{i}" for i in range(NUM_SYMBOLS)]

        # Clamp/pad to NUM_SYMBOLS (221) with explicit mismatch warning (F2-04)
        if len(symbols) > NUM_SYMBOLS:
            logger.warning(
                f"{self.universe_csv} contains {len(symbols)} symbols > SHM capacity {NUM_SYMBOLS}; "
                f"truncating excess symbols."
            )
        elif os.path.exists(self.universe_csv) and len(symbols) == 0:
            logger.error(f"{self.universe_csv} loaded 0 symbols! Equity SHM slots will be unmapped.")
        symbols = symbols[:NUM_SYMBOLS]
        while len(symbols) < NUM_SYMBOLS:
            symbols.append(f"RESERVED_{len(symbols)}")

        self.index_to_symbol = symbols
        self.symbol_to_index = {}
        for idx, sym in enumerate(symbols):
            self.symbol_to_index[sym] = idx
            self.symbol_to_index[f"NSE:{sym}"] = idx

        # Merge instrument key mappings
        for k, idx in extra_keys.items():
            if idx < len(symbols):
                self.symbol_to_index[k] = idx

        logger.info(f"Loaded universe: {len(symbols)} symbols mapped to SHM rows 0..{len(symbols)-1}")

    def _load_volume_baseline(self) -> None:
        """Load 30-day 1-minute historical median volume profile."""
        # 1. Initialize default uniform baseline first (1,000 shares/min)
        self.volume_baseline.fill(1000.0)

        npy_path = "data/volume_profile_221.npy"
        if os.path.exists(npy_path):
            arr = np.load(npy_path)
            if arr.shape == (NUM_SYMBOLS, 375):
                self.volume_baseline = arr
                logger.info(f"Loaded 30-day volume baseline from {npy_path}")
                return

        # 2. Parse data/index/index.json if present (fallback to legacy flat path)
        b_path = self.baseline_file
        if not os.path.exists(b_path) and b_path == "data/index/index.json" and os.path.exists("data/index.json"):
            b_path = "data/index.json"
        if os.path.exists(b_path):
            try:
                with open(b_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    loaded_count = 0
                    for inst_key, rec in data.items():
                        if not isinstance(rec, dict):
                            continue
                        sym = rec.get("symbol")
                        idx = None
                        if sym and sym in self.symbol_to_index:
                            idx = self.symbol_to_index[sym]
                        elif inst_key in self.symbol_to_index:
                            idx = self.symbol_to_index[inst_key]
                        elif normalize_instrument_token(inst_key) in self.symbol_to_index:
                            idx = self.symbol_to_index[normalize_instrument_token(inst_key)]

                        if idx is not None and 0 <= idx < NUM_SYMBOLS:
                            slots = rec.get("time_slot_avg_volume", {})
                            if len(slots) >= 375:
                                vals = [float(v) for v in slots.values()]
                                self.volume_baseline[idx, :] = np.array(vals[:375], dtype=np.float64)
                                loaded_count += 1
                            elif len(slots) > 0:
                                vals = [float(v) for v in slots.values()]
                                tile = np.resize(np.array(vals, dtype=np.float64), 375)
                                self.volume_baseline[idx, :] = tile
                                loaded_count += 1
                            elif float(rec.get("avg_1m_volume", 0.0)) > 0.0:
                                self.volume_baseline[idx, :].fill(float(rec["avg_1m_volume"]))
                                loaded_count += 1
                logger.info(f"Initialized baseline profile from {self.baseline_file} ({loaded_count} symbols mapped)")
                return
            except Exception as e:
                logger.warning(f"Error reading {self.baseline_file}: {e}")

    def _get_bar_index(self, ts: float) -> Tuple[int, int, int]:
        """
        Calculate bar index (0..74), minute offset within bar (0..4), and second in minute (0..59).
        Aligned to 09:15 IST opening.
        """
        dt = datetime.fromtimestamp(ts, tz=IST)
        market_start_sec = (9 * 3600) + (15 * 60)
        curr_sec = (dt.hour * 3600) + (dt.minute * 60) + dt.second
        elapsed = curr_sec - market_start_sec

        if elapsed < 0:
            return 0, 0, 0
        bar_idx = min(NUM_BARS - 1, elapsed // 300)
        sec_in_bar = elapsed % 300
        min_offset = min(4, sec_in_bar // 60)
        sec_in_min = sec_in_bar % 60
        return int(bar_idx), int(min_offset), int(sec_in_min)

    def on_tick(self, token: str, ltp: float, vol: int, ts: float, recv_ns: Optional[int] = None) -> None:
        """Process an underlying equity tick and update Shared Memory atomically."""
        sym_key = normalize_instrument_token(token)
        if sym_key not in self.symbol_to_index:
            # Fallback check symbol without prefix
            _, raw_sym = sym_key.split(":", 1) if ":" in sym_key else ("", sym_key)
            if raw_sym not in self.symbol_to_index:
                return
            idx = self.symbol_to_index[raw_sym]
        else:
            idx = self.symbol_to_index[sym_key]

        bar_idx, min_offset, sec_in_min = self._get_bar_index(ts)

        # Read current Seqlock sequence
        seq = int(self.headers[idx]["sequence_id"])

        # 1. Acquire Seqlock (odd sequence indicates write in progress)
        self.headers[idx]["sequence_id"] = seq + 1
        self.headers[idx]["last_update_ns"] = int(recv_ns) if recv_ns else time.time_ns()

        # Compute delta volume since last received tick
        prev_v = int(self.prev_cum_vol[idx])
        if self._has_recorded_vol[idx] and vol >= prev_v:
            delta_vol = vol - prev_v
        else:
            delta_vol = 0

        if vol > 0 or not self._has_recorded_vol[idx]:
            self.prev_cum_vol[idx] = vol
            self._has_recorded_vol[idx] = True

        # Lee-Ready tick-rule flow sign updated on every price movement
        prev_p = float(self.last_ltp_sym[idx])
        if prev_p > 0.0:
            if ltp > prev_p:
                self.last_tick_sign_sym[idx] = 1
            elif ltp < prev_p:
                self.last_tick_sign_sym[idx] = -1
        self.last_ltp_sym[idx] = ltp
        tick_sign = int(self.last_tick_sign_sym[idx])

        # Bar transition check
        active_bar = self.candles[idx, bar_idx]
        is_new_bar = (bar_idx != self.current_bar_idx[idx])

        if is_new_bar:
            # Finalize previous bar ATR-14 and close status
            prev_bar_idx = self.current_bar_idx[idx]
            if prev_bar_idx >= 0:
                prev_b = self.candles[idx, prev_bar_idx]
                prev_b["is_closed"] = True
                if prev_b["close"] > 0:
                    high_val = prev_b["high"]
                    low_val = prev_b["low"]
                    c_prev = self.prev_close[idx] if self.prev_close[idx] > 0 else prev_b["open"]
                    tr = max(high_val - low_val, abs(high_val - c_prev), abs(low_val - c_prev))
                    if self.atr14[idx] == 0:
                        self.atr14[idx] = tr
                    else:
                        self.atr14[idx] = (self.atr14[idx] * 13.0 + tr) / 14.0
                    self.prev_close[idx] = prev_b["close"]
                    prev_b["atr"] = float(self.atr14[idx])

            # Reset new bar metrics & Lee-Ready volume accumulators
            self.current_bar_idx[idx] = bar_idx
            self.bar_start_vol[idx] = vol
            self.vol_at_min_edges[idx, :] = 0
            self.bar_buy_vol[idx] = 0.0
            self.bar_sell_vol[idx] = 0.0
            active_bar["timestamp"] = int(ts)
            active_bar["open"] = ltp
            active_bar["high"] = ltp
            active_bar["low"] = ltp
            active_bar["close"] = ltp
            active_bar["volume"] = delta_vol
            active_bar["is_closed"] = False
        else:
            active_bar["high"] = max(active_bar["high"], ltp)
            active_bar["low"] = min(active_bar["low"], ltp) if active_bar["low"] > 0 else ltp
            active_bar["close"] = ltp
            active_bar["volume"] += delta_vol

        if delta_vol > 0:
            if tick_sign > 0:
                self.bar_buy_vol[idx] += float(delta_vol)
            else:
                self.bar_sell_vol[idx] += float(delta_vol)

        bar_vol = int(active_bar["volume"])
        tot_flow = float(self.bar_buy_vol[idx] + self.bar_sell_vol[idx])
        active_bar["buy_share"] = float(self.bar_buy_vol[idx] / tot_flow) if tot_flow > 0.0 else 0.5

        # Minute edge tracking & linear extrapolation (backfill skipped quiet minutes)
        if min_offset != self.current_min_idx[idx]:
            prev_min = int(self.current_min_idx[idx])
            if 0 <= prev_min < min_offset:
                for m_edge in range(prev_min, min(5, min_offset)):
                    self.vol_at_min_edges[idx, m_edge] = bar_vol
            elif 0 <= prev_min < 5:
                self.vol_at_min_edges[idx, prev_min] = bar_vol
            self.current_min_idx[idx] = min_offset

        # Strict current candle rVOL & ATR write directly to Shared Memory
        active_bar["rvol"] = self.calculate_rvol(idx, ts)
        active_bar["atr"] = float(self.atr14[idx]) if self.atr14[idx] > 0 else max(1.0, float(active_bar["high"] - active_bar["low"]))
        active_bar["is_closed"] = False

        # Release Seqlock (even sequence indicates write complete)
        self.headers[idx]["sequence_id"] = seq + 2

    def calculate_rvol(self, idx: int, ts: float) -> float:
        """
        Calculate strict current-candle rVOL with linear extrapolation.
        Called lock-free or by reader.
        """
        bar_idx, min_offset, sec_in_min = self._get_bar_index(ts)
        bar = self.candles[idx, bar_idx]
        bar_vol = bar["volume"]

        # Baseline volume for 5-minute candle
        m0 = bar_idx * 5
        m_end = min(375, m0 + 5)
        baseline_5m = float(np.sum(self.volume_baseline[idx, m0:m_end]))
        if baseline_5m <= 0:
            return 1.0

        # Exact minute edge evaluation
        if sec_in_min < 5:
            completed_mins = max(1, min_offset)
            expected_fraction = completed_mins / 5.0
            return float(bar_vol) / max(1.0, baseline_5m * expected_fraction)

        # Intra-minute linear extrapolation
        vol_at_prev_edge = self.vol_at_min_edges[idx, min_offset - 1] if min_offset > 0 else 0
        cur_min_vol = max(0, bar_vol - vol_at_prev_edge)
        extrap_min_vol = cur_min_vol * (60.0 / max(5.0, float(sec_in_min)))
        total_extrap_vol = vol_at_prev_edge + extrap_min_vol

        expected_fraction = (min_offset + 1) / 5.0
        expected_vol = baseline_5m * expected_fraction
        return float(total_extrap_vol) / max(1.0, expected_vol)

    def warmup_from_parquet(self, session_date: Optional[str] = None, recordings_dir: str = "recordings") -> int:
        """
        Seamless state recovery: rebuild intraday 1m/3m/5m/15m OHLC and SHM baseline
        by chronologically replaying flushed equity ticks from today's recording partition.
        """
        from datetime import datetime
        import polars as pl
        from core.common.time_utils import get_market_date_str

        date_str = session_date or get_market_date_str()
        cand_paths = [
            os.path.join(recordings_dir, date_str, "equity_ticks.parquet"),
            os.path.join(recordings_dir, date_str.replace("-", ""), "equity_ticks.parquet"),
        ]

        pq_file = None
        for p in cand_paths:
            if os.path.exists(p) and os.path.getsize(p) > 0:
                pq_file = p
                break

        if not pq_file:
            return 0

        logger.info(f"Warmup: Restoring state from '{pq_file}'...")
        try:
            df = pl.read_parquet(pq_file)
            if len(df) == 0:
                return 0

            ts_col = "exchange_timestamp" if "exchange_timestamp" in df.columns else "received_timestamp"
            df = df.sort(ts_col)

            tokens = df["token"].to_list() if "token" in df.columns else []
            ltps = df["ltp"].to_numpy() if "ltp" in df.columns else []
            vols = df["volume"].to_numpy() if "volume" in df.columns else []
            tss = df[ts_col].to_numpy()

            replayed = 0
            for i in range(len(tss)):
                tok = tokens[i]
                if tok in self.symbol_to_index or normalize_instrument_token(tok) in self.symbol_to_index:
                    ltp = float(ltps[i])
                    vol = int(vols[i])
                    ts = float(tss[i])
                    self.on_tick(token=tok, ltp=ltp, vol=vol, ts=ts)
                    replayed += 1

            logger.info(f"Warmup completed: Replayed {replayed:,} ticks. State restored.")
            return replayed
        except Exception as e:
            logger.error(f"Warmup error: {e}")
            return 0

    def start(self) -> None:
        """Run the main event loop listening to ZeroMQ ticks."""
        self.running = True
        self.warmup_from_parquet()
        logger.info(f"Active | Listening on {self.sub_ipc} | SHM: {self.shm_name}")
        while self.running:
            try:
                topic, payload = self.sub.recv_multipart()
                tick = unpack_message(payload)
                recv_ts = tick.get("received_timestamp")
                recv_ns = int(tick.get("recv_ns") or (int(float(recv_ts) * 1_000_000_000) if recv_ts else 0))
                self.on_tick(
                    token=tick.get("token", ""),
                    ltp=float(tick.get("ltp", 0.0)),
                    vol=int(tick.get("volume", 0)),
                    ts=float(tick.get("exchange_timestamp") or recv_ts or time.time()),
                    recv_ns=recv_ns or None,
                )
            except zmq.ZMQError:
                break
            except Exception as e:
                logger.error(f"Error processing tick: {e}")

    def stop(self) -> None:
        self.running = False
        if self.manage_consumer_signals:
            detached_pids = signal_shm_consumers(SHM_SIGNAL_DETACH, pids_file=self.pids_file)
            if detached_pids:
                logger.info(
                    f"Signaled SHM consumers {detached_pids} to detach before stopping SHM '{self.shm_name}'."
                )
        if self.sub:
            try:
                self.sub.close(linger=0)
            except Exception:
                pass
        if self.ctx:
            try:
                self.ctx.term()
            except Exception:
                pass
        if self.shm:
            try:
                self.shm.close()
            except Exception:
                pass
            self.shm = None
        unlink_shm(self.shm_name)
        logger.info("Stopped cleanly.")


def main():
    parser = argparse.ArgumentParser(description="CandleManager Single Writer & SHM Owner")
    parser.add_argument("--ipc", default=DEFAULT_FEED_SUB_IPC, help="ZeroMQ feed address")
    parser.add_argument("--shm", default=SHM_NAME, help="Shared Memory name")
    args = parser.parse_args()

    manager = CandleManager(sub_ipc=args.ipc, shm_name=args.shm)

    def sig_handler(sig, frame):
        manager.stop()
        sys.exit(0)

    signal.signal(signal.SIGINT, sig_handler)
    signal.signal(signal.SIGTERM, sig_handler)

    manager.start()


if __name__ == "__main__":
    main()
