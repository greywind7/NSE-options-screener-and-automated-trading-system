"""
Live Service: Real-time telemetry, options socket listener, MTM tracker, and intraday indexer.
"""
from __future__ import annotations

import asyncio
from datetime import datetime
import json
import os
import time
from typing import Any, Dict, List, Optional, Set, Tuple
import polars as pl
import zmq
import zmq.asyncio

from core.common.charges import resolve_open_trade_charges, resolve_trade_charges
from core.common.ipc_schemas import unpack_message
from core.common.symbol_utils import normalize_instrument_token
from core.common.time_utils import IST, get_market_date_str

DEFAULT_FEED_IPC = "ipc:///tmp/feed_options.ipc"
DEFAULT_STREAM_IPC = "ipc:///tmp/quotes_stream.ipc"


class LiveService:
    def __init__(
        self,
        recordings_dir: str = "recordings",
        feed_ipc: str = DEFAULT_FEED_IPC,
        stream_ipc: str = DEFAULT_STREAM_IPC,
    ):
        self.recordings_dir = recordings_dir
        self.feed_ipc = feed_ipc
        self.stream_ipc = stream_ipc
        self.running = False

        # Latest Value Cache for options quotes: normalized_token -> {bid, ask, ltp, ts}
        self.lvc: Dict[str, Dict[str, Any]] = {}
        self.active_open_tokens: Set[str] = set()

        self._zmq_ctx: Optional[zmq.asyncio.Context] = None
        self._listener_task: Optional[asyncio.Task] = None
        self._cache_date: str = ""
        self._last_scan_ts: float = 0.0

        # Cached parsed state
        self._cached_trades_by_mode_track: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
        self._latency_by_mode: Dict[str, List[Dict[str, Any]]] = {}
        self._journal_mtimes: Dict[str, float] = {}

    async def start(self) -> None:
        """Start async background listener for active options ZeroMQ sockets."""
        if self.running:
            return
        self.running = True
        self._zmq_ctx = zmq.asyncio.Context()
        self._listener_task = asyncio.create_task(self._listen_options_stream())

    async def stop(self) -> None:
        """Stop background tasks and clean up sockets."""
        self.running = False
        if self._listener_task and not self._listener_task.done():
            self._listener_task.cancel()
            try:
                await self._listener_task
            except asyncio.CancelledError:
                pass
        if self._zmq_ctx:
            self._zmq_ctx.term()

    async def _listen_options_stream(self) -> None:
        """Subscribe to live option depth from feed_options.ipc or quotes_stream.ipc."""
        sub = self._zmq_ctx.socket(zmq.SUB)
        sub.setsockopt(zmq.LINGER, 0)
        sub.setsockopt(zmq.RCVHWM, 50000)

        connected_feed = False
        connected_stream = False

        while self.running:
            # Check and connect to available IPC sockets dynamically
            if not connected_feed and os.path.exists(self.feed_ipc.replace("ipc://", "")):
                try:
                    sub.connect(self.feed_ipc)
                    sub.setsockopt(zmq.SUBSCRIBE, b"TICK.OPT")
                    connected_feed = True
                except Exception:
                    pass

            if not connected_stream and os.path.exists(self.stream_ipc.replace("ipc://", "")):
                try:
                    sub.connect(self.stream_ipc)
                    sub.setsockopt(zmq.SUBSCRIBE, b"QUOTE.")
                    connected_stream = True
                except Exception:
                    pass

            if not (connected_feed or connected_stream):
                await asyncio.sleep(1.0)
                continue

            try:
                frames = await asyncio.wait_for(sub.recv_multipart(), timeout=1.0)
                raw_bytes = None
                if len(frames) >= 2:
                    raw_bytes = frames[1]
                elif len(frames) == 1 and len(frames[0]) > 8:
                    raw_bytes = frames[0][8:]

                if raw_bytes:
                    try:
                        data = unpack_message(raw_bytes)
                        token = normalize_instrument_token(data.get("token") or data.get("symbol", ""))
                        if token:
                            ltp = float(data.get("ltp") or 0.0)
                            bid = float(data["bid"]) if data.get("bid") is not None else 0.0
                            ask = float(data["ask"]) if data.get("ask") is not None else 0.0
                            ts = float(data.get("exchange_timestamp") or data.get("received_timestamp") or time.time())
                            self.lvc[token] = {
                                "token": token,
                                "symbol": data.get("symbol", ""),
                                "ltp": ltp,
                                "bid": bid,
                                "ask": ask,
                                "timestamp": ts,
                            }
                    except Exception:
                        pass
            except asyncio.TimeoutError:
                # Idle heartbeat check
                pass
            except asyncio.CancelledError:
                break
            except Exception:
                await asyncio.sleep(0.5)

        try:
            sub.close()
        except Exception:
            pass

    def get_today_date_str(self) -> str:
        """Get formatted session date for today."""
        # Find latest date directory in recordings
        today = get_market_date_str()
        rec_today = os.path.join(self.recordings_dir, today)
        if os.path.exists(rec_today):
            return today

        # Look for most recent date in recordings
        if os.path.exists(self.recordings_dir):
            dates = sorted([
                d for d in os.listdir(self.recordings_dir)
                if os.path.isdir(os.path.join(self.recordings_dir, d)) and ("-" in d or len(d) == 8)
            ], reverse=True)
            if dates:
                return dates[0]
        return today

    def scan_live_journals(self, force: bool = False) -> Dict[str, Any]:
        """
        Scan live journal files for the current session date.
        Reconstructs all open and closed trades and groups performance by mode and track.
        Caches parsed state using file mtimes to prevent disk polling on every click.
        """
        now = time.time()
        date_str = self.get_today_date_str()
        session_dir = os.path.join(self.recordings_dir, date_str)
        if not os.path.exists(session_dir):
            # Try non-hyphenated variant
            alt_dir = os.path.join(self.recordings_dir, date_str.replace("-", ""))
            if os.path.exists(alt_dir):
                session_dir = alt_dir

        if not os.path.exists(session_dir):
            return {"date": date_str, "modes": {}, "overall": self._empty_overall()}

        scan_dirs: List[str] = []
        journal_sub = os.path.join(session_dir, "journal")
        if os.path.isdir(journal_sub):
            scan_dirs.append(journal_sub)
        scan_dirs.append(session_dir)

        # Check file mtimes across journal subdir & legacy session_dir
        current_mtimes: Dict[str, float] = {}
        discovered_files: List[Tuple[str, str]] = []
        seen_names: Set[str] = set()
        for sdir in scan_dirs:
            for fname in sorted(os.listdir(sdir)):
                if fname in seen_names:
                    continue
                if fname.startswith("journal_") and fname.endswith(".jsonl"):
                    seen_names.add(fname)
                    fpath = os.path.join(sdir, fname)
                    discovered_files.append((fname, fpath))
                    try:
                        current_mtimes[fname] = os.path.getmtime(fpath)
                    except OSError:
                        pass

        # If cache exists and mtimes haven't changed and date matches, reuse cached parsed trades
        if (
            not force
            and self._cached_trades_by_mode_track
            and self._cache_date == date_str
            and current_mtimes == self._journal_mtimes
        ):
            # Fast in-memory recalculation for live MTM quotes
            self._sync_lvc_from_flushed_parquet(session_dir, self.active_open_tokens)
            return self._build_live_summary()

        modes = ["paper", "paper_delayed", "live", "sim"]
        trades_by_mode_track: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
        latency_by_mode: Dict[str, List[Dict[str, Any]]] = {}
        all_open_tokens: Set[str] = set()

        # Read journal files in resolved directories
        for fname, fpath in discovered_files:
            stem = fname[len("journal_"):-len(".jsonl")]
            matched_mode = None
            matched_track = None
            for cand in sorted(modes, key=len, reverse=True):
                if stem.startswith(cand + "_"):
                    matched_mode = cand
                    matched_track = stem[len(cand) + 1:]
                    break

            if not matched_mode:
                matched_mode = "paper"
                matched_track = stem

            trades, lat_samples = self._read_journal_trades(fpath, matched_mode, matched_track, include_latency=True)
            key = (matched_mode, matched_track)
            trades_by_mode_track[key] = trades
            if lat_samples:
                latency_by_mode.setdefault(matched_mode, []).extend(lat_samples)

            for tr in trades:
                if tr.get("status") == "OPEN":
                    tok = normalize_instrument_token(tr.get("token", ""))
                    if tok:
                        all_open_tokens.add(tok)

        self.active_open_tokens = all_open_tokens
        self._cached_trades_by_mode_track = trades_by_mode_track
        self._latency_by_mode = latency_by_mode
        self._journal_mtimes = current_mtimes
        self._cache_date = date_str
        self._last_scan_ts = now

        # Also populate LVC from latest flushed parquet if token not yet present in LVC
        self._sync_lvc_from_flushed_parquet(session_dir, all_open_tokens)

        return self._build_live_summary()

    def _sync_lvc_from_flushed_parquet(self, session_dir: str, open_tokens: Set[str]) -> None:
        """Ingest the latest quotes from flushed option_depth.parquet for tokens missing from LVC."""
        missing = [tok for tok in open_tokens if tok not in self.lvc]
        if not missing:
            return

        pq_path = os.path.join(session_dir, "option_depth.parquet")
        if not os.path.exists(pq_path):
            return

        try:
            # Selective filter using Polars for high speed
            df = pl.scan_parquet(pq_path).filter(pl.col("token").is_in(missing)).collect()
            if len(df) > 0:
                for tok in missing:
                    sub_df = df.filter(pl.col("token") == tok)
                    if len(sub_df) > 0:
                        last_row = sub_df.row(-1, named=True)
                        ltp = float(last_row.get("ltp") or 0.0)
                        bid = float(last_row["bid"]) if last_row.get("bid") is not None else 0.0
                        ask = float(last_row["ask"]) if last_row.get("ask") is not None else 0.0
                        ts = float(last_row.get("exchange_timestamp") or last_row.get("received_timestamp") or 0.0)
                        self.lvc[tok] = {
                            "token": tok,
                            "symbol": last_row.get("symbol", ""),
                            "ltp": ltp,
                            "bid": bid,
                            "ask": ask,
                            "timestamp": ts,
                        }
        except Exception:
            pass

    def _read_journal_trades(
        self, filepath: str, mode: str, track: str, include_latency: bool = False
    ) -> Any:
        """Parse journal JSONL and reconstruct complete trade lifecycle (plus optional SYSTEM_LATENCY)."""
        trades_map: Dict[str, Dict[str, Any]] = {}
        lat_samples: List[Dict[str, Any]] = []

        try:
            with open(filepath, "r", encoding="utf-8") as f:
                for line in f:
                    if not line.strip():
                        continue
                    try:
                        record = json.loads(line)
                        event = record.get("event")
                        data = record.get("data", {})
                        if event == "SYSTEM_LATENCY":
                            if include_latency:
                                lat_samples.append({
                                    "transaction_type": str(data.get("transaction_type") or "UNKNOWN").upper(),
                                    "internal_system_ms": float(data.get("internal_system_ms") or 0.0),
                                    "broker_rtt_ms": float(data.get("broker_rtt_ms") or 0.0),
                                    "total_latency_ms": float(data.get("total_latency_ms") or 0.0),
                                    "timestamp": float(data.get("timestamp") or record.get("timestamp") or 0.0),
                                })
                            continue
                        trade_id = data.get("trade_id")
                        if not trade_id:
                            continue

                        if trade_id not in trades_map:
                            trades_map[trade_id] = {
                                "trade_id": trade_id,
                                "mode": mode,
                                "track": track,
                                "symbol": data.get("symbol", ""),
                                "token": normalize_instrument_token(data.get("token", "")),
                                "option_type": data.get("option_type", ""),
                                "strike": float(data.get("strike", 0.0)),
                                "lot_size": int(data.get("lot_size", 0)),
                                "quantity": int(data.get("quantity", 0)),
                                "entry_price": float(data.get("entry_price", 0.0) or data.get("entry_ask", 0.0)),
                                "entry_time": float(data.get("entry_time", 0.0) or record.get("timestamp", 0.0)),
                                "target_price": float(data.get("target_price", 0.0)),
                                "stop_loss": float(data.get("stop_loss", 0.0)),
                                "highest_price": float(data.get("highest_price", 0.0)),
                                "current_bid": float(data.get("current_bid", 0.0)),
                                "status": data.get("status", "OPEN"),
                                "entry_reason": data.get("entry_reason") or data.get("metadata", {}).get("entry_reason") or data.get("metadata", {}).get("archetype") or "-",
                                "origin_track": data.get("origin_track") or data.get("metadata", {}).get("origin_track") or data.get("metadata", {}).get("sub_track") or track,
                                "sub_track_rule": data.get("sub_track_rule") or data.get("metadata", {}).get("sub_track_rule") or "",
                                "exit_price": data.get("exit_price"),
                                "exit_time": data.get("exit_time"),
                                "exit_reason": data.get("exit_reason"),
                                "realized_pnl": float(data.get("realized_pnl", 0.0)),
                                "ratchet_level": int(data.get("ratchet_level", 0)),
                                "metadata": data.get("metadata", {}),
                            }
                        else:
                            IMMUTABLE_FIELDS = {
                                "trade_id", "mode", "track", "symbol", "token",
                                "option_type", "strike", "lot_size", "quantity",
                                "entry_ask", "entry_time", "entry_reason", "origin_track", "sub_track_rule",
                            }
                            tr = trades_map[trade_id]
                            for k, v in data.items():
                                if v is None:
                                    continue
                                if k == "token":
                                    tr[k] = normalize_instrument_token(v)
                                elif k == "metadata" and isinstance(v, dict):
                                    merged_meta = dict(tr.get("metadata") or {})
                                    merged_meta.update(v)
                                    tr["metadata"] = merged_meta
                                elif k == "entry_price":
                                    if event == "TRADE_FILLED" and float(v) > 0.0:
                                        tr["entry_price"] = float(v)
                                elif k == "entry_time":
                                    if event == "TRADE_FILLED" and float(v) > 0.0:
                                        tr["entry_time"] = float(v)
                                elif k not in IMMUTABLE_FIELDS:
                                    tr[k] = v

                        if event == "TRADE_EXIT" or data.get("status") == "CLOSED":
                            trades_map[trade_id]["status"] = "CLOSED"
                            if data.get("exit_price") is not None:
                                trades_map[trade_id]["exit_price"] = float(data["exit_price"])
                            if data.get("exit_time") is not None:
                                trades_map[trade_id]["exit_time"] = float(data["exit_time"])
                            if data.get("exit_reason"):
                                trades_map[trade_id]["exit_reason"] = data["exit_reason"]
                            if data.get("realized_pnl") is not None:
                                trades_map[trade_id]["realized_pnl"] = float(data["realized_pnl"])
                    except Exception:
                        pass
        except Exception:
            pass

        if include_latency:
            return list(trades_map.values()), lat_samples
        return list(trades_map.values())

    @staticmethod
    def _summarize_latency(samples: List[Dict[str, Any]]) -> Dict[str, Any]:
        if not samples:
            return {
                "sample_count": 0,
                "avg_system_latency_ms": None,
                "p95_system_latency_ms": None,
                "max_system_latency_ms": None,
                "avg_broker_rtt_ms": None,
                "by_tx_type": {},
            }
        sys_vals = sorted(float(s["internal_system_ms"]) for s in samples)
        brk_vals = [float(s["broker_rtt_ms"]) for s in samples if float(s["broker_rtt_ms"]) > 0.0]
        p95_idx = min(len(sys_vals) - 1, int(0.95 * (len(sys_vals) - 1)))
        by_tx: Dict[str, List[float]] = {}
        for s in samples:
            by_tx.setdefault(s["transaction_type"], []).append(float(s["internal_system_ms"]))
        return {
            "sample_count": len(samples),
            "avg_system_latency_ms": round(sum(sys_vals) / len(sys_vals), 3),
            "p95_system_latency_ms": round(sys_vals[p95_idx], 3),
            "max_system_latency_ms": round(sys_vals[-1], 3),
            "avg_broker_rtt_ms": round(sum(brk_vals) / len(brk_vals), 3) if brk_vals else 0.0,
            "by_tx_type": {k: round(sum(v) / len(v), 3) for k, v in sorted(by_tx.items())},
        }

    def _build_live_summary(self) -> Dict[str, Any]:
        """Aggregate current trades into live summary grouped by mode and track."""
        modes_dict: Dict[str, Dict[str, Any]] = {}
        tot_trades = 0
        tot_open = 0
        tot_wins = 0
        tot_be = 0
        tot_losses = 0
        tot_gross = 0.0
        tot_brokerage = 0.0
        tot_mtm = 0.0
        tot_net = 0.0

        for (mode, track), trades in sorted(self._cached_trades_by_mode_track.items()):
            if mode not in modes_dict:
                modes_dict[mode] = {"tracks": {}, "summary": self._empty_track_stat(mode, "ALL")}

            # Compute stats for this track
            stats = self._compute_track_stats(mode, track, trades)
            modes_dict[mode]["tracks"][track] = stats

            # Aggregate to mode summary
            m_sum = modes_dict[mode]["summary"]
            m_sum["trades"] += stats["trades"]
            m_sum["open"] += stats["open"]
            m_sum["closed"] += stats["closed"]
            m_sum["wins"] += stats["wins"]
            m_sum["breakevens"] += stats["breakevens"]
            m_sum["losses"] += stats["losses"]
            m_sum["gross_pnl"] += stats["gross_pnl"]
            m_sum["brokerage"] += stats["brokerage"]
            m_sum["mtm_pnl"] += stats["mtm_pnl"]
            m_sum["net_pnl"] += stats["net_pnl"]
            m_sum["win_rate"] = (m_sum["wins"] / m_sum["closed"] * 100.0) if m_sum["closed"] > 0 else 0.0

            # Overall
            tot_trades += stats["trades"]
            tot_open += stats["open"]
            tot_wins += stats["wins"]
            tot_be += stats["breakevens"]
            tot_losses += stats["losses"]
            tot_gross += stats["gross_pnl"]
            tot_brokerage += stats["brokerage"]
            tot_mtm += stats["mtm_pnl"]
            tot_net += stats["net_pnl"]

        for m_name, m_data in modes_dict.items():
            m_tr_cnt = max(1, len(m_data["tracks"]))
            m_sum = m_data["summary"]
            m_sum["avg_track_gross_pnl"] = round(m_sum["gross_pnl"] / m_tr_cnt, 2)
            m_sum["avg_track_mtm_pnl"] = round(m_sum["mtm_pnl"] / m_tr_cnt, 2)
            m_sum["avg_track_net_pnl"] = round(m_sum["net_pnl"] / m_tr_cnt, 2)
            m_sum["latency_telemetry"] = self._summarize_latency(self._latency_by_mode.get(m_name, []))

        all_lat_samples: List[Dict[str, Any]] = []
        for s_list in self._latency_by_mode.values():
            all_lat_samples.extend(s_list)
        overall_latency = self._summarize_latency(all_lat_samples)

        tot_closed = tot_trades - tot_open
        active_track_names = set(track for (mode, track) in self._cached_trades_by_mode_track.keys())
        n_active = len(active_track_names) if active_track_names else 1
        n_mode_track_entries = max(1, len(self._cached_trades_by_mode_track))

        overall = {
            "trades": tot_trades,
            "open": tot_open,
            "closed": tot_closed,
            "wins": tot_wins,
            "breakevens": tot_be,
            "losses": tot_losses,
            "win_rate": (tot_wins / tot_closed * 100.0) if tot_closed > 0 else 0.0,
            "gross_pnl": round(tot_gross, 2),
            "brokerage": round(tot_brokerage, 2),
            "mtm_pnl": round(tot_mtm, 2),
            "net_pnl": round(tot_net, 2),
            "avg_track_gross_pnl": round(tot_gross / n_mode_track_entries, 2),
            "avg_track_mtm_pnl": round(tot_mtm / n_mode_track_entries, 2),
            "avg_track_net_pnl": round(tot_net / n_mode_track_entries, 2),
            "raw_total_net": round(tot_net, 2),
            "active_tracks_count": n_active,
            "mode_track_entries_count": n_mode_track_entries,
            "latency_telemetry": overall_latency,
        }

        return {
            "date": self._cache_date,
            "timestamp": time.time(),
            "time_ist": datetime.now(IST).strftime("%H:%M:%S"),
            "modes": modes_dict,
            "overall": overall,
        }

    def _compute_track_stats(self, mode: str, track: str, trades: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Compute real-time PnL, MTM, and win rate for a track."""
        trades_count = len(trades)
        open_count = 0
        closed_count = 0
        wins = 0
        breakevens = 0
        losses = 0
        gross_pnl = 0.0
        brokerage = 0.0
        mtm_pnl = 0.0

        open_committed = 0.0
        for tr in trades:
            meta = tr.get("metadata") if isinstance(tr.get("metadata"), dict) else {}
            if tr.get("status") == "OPEN":
                open_count += 1
                tok = tr.get("token", "")
                quote = self.lvc.get(tok, {})
                current_bid = float(
                    quote["bid"] if quote.get("bid") is not None
                    else (tr["current_bid"] if tr.get("current_bid") is not None else 0.0)
                )
                entry_p = float(tr.get("entry_price", 0.0))
                qty = int(tr.get("quantity", 0))

                unrealized = (current_bid - entry_p) * qty
                tr["current_bid"] = current_bid
                tr["mtm"] = round(unrealized, 2)
                mtm_pnl += unrealized
                if meta.get("entry_charges") is not None:
                    brokerage += float(meta["entry_charges"])
                elif meta.get("brokerage") is not None:
                    brokerage += float(meta["brokerage"]) / 2.0
                else:
                    brokerage += resolve_open_trade_charges(tr)
                # Premium paid for open position
                open_committed += (entry_p * qty)
            else:
                closed_count += 1
                entry_p = float(tr.get("entry_price", 0.0))
                exit_p = float(tr["exit_price"]) if tr.get("exit_price") is not None else 0.0
                realized = float(tr.get("realized_pnl", 0.0))
                gross_pnl += realized
                brokerage += resolve_trade_charges(tr)

                ret_pct = (exit_p - entry_p) / entry_p if entry_p > 0 else 0.0
                if ret_pct > 0.025:
                    wins += 1
                elif ret_pct >= -1e-6:
                    breakevens += 1
                else:
                    losses += 1

        win_rate = (wins / closed_count * 100.0) if closed_count > 0 else 0.0
        net_pnl = (gross_pnl - brokerage) + mtm_pnl
        try:
            from core.config.config_loader import get_config_manager
            start_budget = float(get_config_manager().get_execution_mode_config(mode).get("starting_capital_per_sim", 250000.0))
        except Exception:
            start_budget = 250000.0
        # Available Cash = starting budget + realized cash pnl - premium paid for open positions
        current_budget = round(max(0.0, start_budget + (gross_pnl - brokerage) - open_committed), 2)
        total_equity = round(start_budget + net_pnl, 2)

        return {
            "mode": mode,
            "track": track,
            "trades": trades_count,
            "open": open_count,
            "closed": closed_count,
            "wins": wins,
            "breakevens": breakevens,
            "losses": losses,
            "win_rate": round(win_rate, 1),
            "gross_pnl": round(gross_pnl, 2),
            "brokerage": round(brokerage, 2),
            "mtm_pnl": round(mtm_pnl, 2),
            "net_pnl": round(net_pnl, 2),
            "start_budget": start_budget,
            "current_budget": current_budget,
            "total_equity": total_equity,
            "committed_capital": round(open_committed, 2),
        }

    def get_track_detail(self, mode: str, track: str) -> Dict[str, Any]:
        """
        Return all trades and the cumulative intraday performance curve for a specific track.
        """
        self.scan_live_journals(force=False)
        key = (mode, track)
        trades = self._cached_trades_by_mode_track.get(key, [])
        stats = self._compute_track_stats(mode, track, trades)

        # Build chronological trade list with formatted times
        formatted_trades = []
        for tr in sorted(trades, key=lambda t: float(t.get("entry_time") or 0.0)):
            tr_copy = dict(tr)
            e_ts = float(tr.get("entry_time") or 0.0)
            x_ts = float(tr.get("exit_time") or 0.0)
            tr_copy["entry_time_str"] = datetime.fromtimestamp(e_ts, tz=IST).strftime("%H:%M:%S") if e_ts > 0 else "-"
            tr_copy["exit_time_str"] = datetime.fromtimestamp(x_ts, tz=IST).strftime("%H:%M:%S") if x_ts > 0 else "-"
            tr_copy["date"] = self._cache_date

            entry_p = float(tr.get("entry_price", 0.0))
            if tr.get("status") == "OPEN":
                tok = tr.get("token", "")
                quote = self.lvc.get(tok, {})
                q_ts = float(quote.get("timestamp") or 0.0)
                if q_ts > 0:
                    tr_copy["last_quote_time_str"] = datetime.fromtimestamp(q_ts, tz=IST).strftime("%H:%M:%S")
                    tr_copy["last_quote_age_sec"] = max(0, round(time.time() - q_ts, 1))
                else:
                    tr_copy["last_quote_time_str"] = "-"
                    tr_copy["last_quote_age_sec"] = None

                cur_p = float(
                    quote["bid"] if quote.get("bid") is not None
                    else (tr["current_bid"] if tr.get("current_bid") is not None else 0.0)
                )
                pnl = float(tr.get("mtm", 0.0))
                ret_pct = (cur_p - entry_p) / entry_p if entry_p > 0 else 0.0
            else:
                cur_p = float(tr["exit_price"]) if tr.get("exit_price") is not None else 0.0
                pnl = float(tr.get("realized_pnl", 0.0))
                ret_pct = (cur_p - entry_p) / entry_p if entry_p > 0 else 0.0
                tr_copy["last_quote_time_str"] = "-"
                tr_copy["last_quote_age_sec"] = None

            tr_copy["pnl"] = round(pnl, 2)
            tr_copy["return_pct"] = round(ret_pct * 100.0, 2)
            meta = tr.get("metadata") if isinstance(tr.get("metadata"), dict) else {}
            if tr.get("status") == "CLOSED":
                tr_brok = resolve_trade_charges(tr)
                tr_copy["brokerage"] = tr_brok
                tr_copy["net_pnl"] = round(pnl - tr_brok, 2)
            else:
                if meta.get("entry_charges") is not None:
                    open_fee = float(meta["entry_charges"])
                elif meta.get("brokerage") is not None:
                    open_fee = float(meta["brokerage"]) / 2.0
                else:
                    open_fee = resolve_open_trade_charges(tr)
                tr_copy["brokerage"] = round(open_fee, 2)
                tr_copy["net_pnl"] = round(pnl - open_fee, 2)
            formatted_trades.append(tr_copy)

        # Build intraday cumulative performance curve
        curve = self._build_intraday_curve(trades)

        return {
            "mode": mode,
            "track": track,
            "stats": stats,
            "trades": formatted_trades,
            "performance_curve": curve,
        }

    def _build_intraday_curve(self, trades: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Generate time-indexed points for cumulative PnL across the trading day.
        Sampling at trade lifecycle events and 3-minute intervals.
        Provides both net_pnl (including brokerage) and gross_pnl.
        """
        if not trades:
            return []

        # Collect event timestamps
        ts_points: Set[float] = set()
        for tr in trades:
            e_ts = float(tr.get("entry_time") or 0.0)
            x_ts = float(tr.get("exit_time") or 0.0)
            if e_ts > 0:
                ts_points.add(e_ts)
            if x_ts > 0:
                ts_points.add(x_ts)

        # Include start of day (09:15) and current time
        sorted_ts = sorted(ts_points)
        if not sorted_ts:
            return []

        min_ts = sorted_ts[0]
        max_ts = max(sorted_ts[-1], time.time())

        # Build 3 minute interval ticks
        step = 180.0
        t = min_ts
        while t <= max_ts:
            ts_points.add(t)
            t += step
        ts_points.add(max_ts)

        eval_times = sorted(ts_points)
        closed_events = sorted(
            (
                (float(tr.get("exit_time") or 0.0), float(tr.get("realized_pnl", 0.0)), resolve_trade_charges(tr))
                for tr in trades
                if tr.get("status") == "CLOSED"
            ),
            key=lambda item: item[0],
        )
        open_entries = sorted(
            (
                (float(tr.get("entry_time") or 0.0), float(tr.get("mtm", 0.0)))
                for tr in trades
                if tr.get("status") == "OPEN"
            ),
            key=lambda item: item[0],
        )

        curve = []
        cum_closed_net = 0.0
        cum_closed_gross = 0.0
        cur_mtm = 0.0
        c_idx = 0
        o_idx = 0
        n_closed = len(closed_events)
        n_open = len(open_entries)

        for cur_t in eval_times:
            while c_idx < n_closed and closed_events[c_idx][0] <= cur_t:
                _, pnl, fee = closed_events[c_idx]
                cum_closed_net += (pnl - fee)
                cum_closed_gross += pnl
                c_idx += 1
            while o_idx < n_open and open_entries[o_idx][0] <= cur_t:
                cur_mtm += open_entries[o_idx][1]
                o_idx += 1

            total_net = cum_closed_net + cur_mtm
            total_gross = cum_closed_gross + cur_mtm
            dt_str = datetime.fromtimestamp(cur_t, tz=IST).strftime("%H:%M:%S")
            curve.append({
                "time": dt_str,
                "timestamp": round(cur_t, 1),
                "net_pnl": round(total_net, 2),
                "gross_pnl": round(total_gross, 2),
                "pnl": round(total_net, 2),
            })

        return curve

    def _empty_track_stat(self, mode: str, track: str) -> Dict[str, Any]:
        return {
            "mode": mode,
            "track": track,
            "trades": 0,
            "open": 0,
            "closed": 0,
            "wins": 0,
            "breakevens": 0,
            "losses": 0,
            "win_rate": 0.0,
            "gross_pnl": 0.0,
            "brokerage": 0.0,
            "mtm_pnl": 0.0,
            "net_pnl": 0.0,
        }

    def _empty_overall(self) -> Dict[str, Any]:
        return {
            "trades": 0,
            "open": 0,
            "closed": 0,
            "wins": 0,
            "breakevens": 0,
            "losses": 0,
            "win_rate": 0.0,
            "gross_pnl": 0.0,
            "brokerage": 0.0,
            "mtm_pnl": 0.0,
            "net_pnl": 0.0,
        }
