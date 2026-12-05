"""
Integration and regression verification suite for Engine 4.0 implementation manifest:
- Phase 1/2: CandleManager Lee-Ready buy_share -> 48B SHM -> ScoringEngine4 -> RMSService Greeks Dyn ATR
- Phase 3: SimDiskCache clear_all + multi-capital separate batches + avg_track_net_pnl fix
- Phase 4: System latency profiling (BUY / SELL / MODIFY, delayed excludes random wait) & HealthService tier/ack
- Phase 5: LiveSuperstructure fail-loud, circuit breaker, single-track isolation, 0.05 tick rounding, SL retry/emergency square-off
"""
import asyncio
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime
from unittest.mock import patch

import numpy as np
import polars as pl
import zmq

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))
os.environ.setdefault("TRADING_TEST_MODE", "1")

from common.utils.greeks import solve_dynamic_atr_min
from core.candles.candle_manager import CandleManager
from core.candles.shm_layout import CANDLE_DTYPE, create_or_attach_shm
from core.common.ipc_schemas import ActionableOpportunity, SetupAlert, pack_message, unpack_message
from core.common.time_utils import IST
from core.common.symbol_utils import normalize_instrument_token
from core.rms.rms_service import RMSService
from execution.superstructures.delayed import DelayedSuperstructure
from execution.superstructures.live import LiveSuperstructure
from execution.superstructures.paper import PaperSuperstructure
from strategies.momentum.scoring_engine import ScoringEngine4
from web.health_service import HealthService, infer_log_tier
from web.live_service import LiveService
from web.simulation_service import SimulationService


class _FailingSLBrokerClient:
    """Mock broker whose BUY entry fills but resting SL placement fails every attempt."""

    SEGMENT_FNO = "FNO"
    SEGMENT_CASH = "CASH"
    PRODUCT_NRML = "NRML"
    PRODUCT_MIS = "MIS"
    VALIDITY_DAY = "DAY"
    EXCHANGE_NSE = "NSE"
    ORDER_TYPE_LIMIT = "LIMIT"
    ORDER_TYPE_MARKET = "MARKET"
    ORDER_TYPE_STOP_LOSS = "SL"
    TRANSACTION_TYPE_BUY = "BUY"
    TRANSACTION_TYPE_SELL = "SELL"

    def __init__(self):
        self.calls = []
        self._seq = 0

    def place_order(self, **kwargs):
        self.calls.append(kwargs)
        self._seq += 1
        ot = str(kwargs.get("order_type", ""))
        tt = str(kwargs.get("transaction_type", ""))
        if ot == "SL":
            return {"status": "ERROR", "error": "Broker SL placement temporarily unavailable"}
        return {
            "status": "SUCCESS",
            "payload": {
                "groww_order_id": f"GW-MOCK-{self._seq}",
                "order_status": "COMPLETE" if (ot == "MARKET" or tt == "SELL") else "COMPLETE",
            },
        }


class TestEngine4Pipeline(unittest.TestCase):
    def setUp(self):
        os.environ["TRADING_TEST_MODE"] = "1"

    def test_01_live_safety_fail_loud_circuit_breaker_and_emergency_squareoff(self):
        """Verify Phase 5 live safety invariants on LiveSuperstructure."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # 1. Fail loudly when live_confirmed=True and Groww client cannot be built
            with self.assertRaises(RuntimeError):
                LiveSuperstructure(
                    track_names=["fixed_target"],
                    access_token="",
                    groww_client=None,
                    live_confirmed=True,
                    enable_polling=False,
                    recordings_dir=tmpdir,
                )

            # 2. Single-track isolation, enforced circuit breaker, 0.05 tick rounding, 3x SL retry + emergency square-off
            broker = _FailingSLBrokerClient()
            with patch.object(LiveSuperstructure, "__init__", LiveSuperstructure.__init__):
                live = LiveSuperstructure(
                    track_names=["fixed_target"],
                    access_token="dummy-token",
                    groww_client=broker,
                    live_confirmed=True,
                    enable_polling=False,
                    recordings_dir=tmpdir,
                )
            self.assertTrue(live.risk_mgr.enable_circuit_breaker)
            self.assertEqual(live.output_csv, "logs/trade_journals/live_trades_fixed_target.csv")
            self.assertEqual(live.state_file, "logs/live_positions_state_fixed_target.json")
            self.assertEqual(live._round_nse_tick(101.23), 101.25)
            self.assertEqual(live._round_nse_tick(45.12), 45.10)

            res = live.place_order(
                symbol="TCS",
                instrument_token="NSE_FO|TCS26DEC3500CE",
                quantity=150,
                transaction_type="BUY",
                order_type="LIMIT",
                price=50.13,
                stop_loss_price=44.87,
                market_quote={"bid": 50.0, "ask": 50.15, "ltp": 50.10, "timestamp": time.time()},
            )
            self.assertEqual(res["status"], "EMERGENCY_SQUARED_OFF_NO_SL")
            # 1 initial BUY + 3 SL retry attempts + 1 emergency MARKET SELL = 5 broker place_order calls
            self.assertEqual(len(broker.calls), 5)
            self.assertEqual(broker.calls[0]["price"], 50.15)  # rounded to 0.05 NSE tick
            self.assertEqual(broker.calls[1]["trigger_price"], 44.85)  # rounded to 0.05 NSE tick
            self.assertEqual(broker.calls[-1]["transaction_type"], "SELL")
            self.assertEqual(broker.calls[-1]["order_type"], "MARKET")

    def test_02_candle_shm_scoring4_and_rms_dyn_atr_pipeline(self):
        """Verify CandleManager buy_share in 48B SHM -> ScoringEngine4 -> RMSService Greeks Dyn ATR gate."""
        self.assertEqual(CANDLE_DTYPE.itemsize, 48)
        with tempfile.TemporaryDirectory() as tmpdir:
            shm_name = f"test_e4_shm_{os.getpid()}"
            univ_csv = os.path.join(tmpdir, "filtered.csv")
            pl.DataFrame([
                {"symbol": "RELIANCE", "instrument_key": "NSE_EQ|RELIANCE", "lot_size": 250, "tick_size": 0.05}
            ]).write_csv(univ_csv)

            manifest_json = os.path.join(tmpdir, "subscription_manifest.json")
            with open(manifest_json, "w", encoding="utf-8") as f:
                json.dump({
                    "options_map": {
                        "RELIANCE": {
                            "strikes": {
                                "1300": {"CE": "NSE_FO|RELIANCE26DEC1300CE"}
                            }
                        }
                    }
                }, f)

            ctx = zmq.Context()
            # 1. Start CandleManager with isolated SHM
            cm = CandleManager(
                shm_name=shm_name,
                universe_csv=univ_csv,
                enable_zmq=False,
                manage_consumer_signals=False,
            )
            scoring = None
            try:
                base_ts = float(int(datetime(2026, 12, 3, 9, 30, 0, tzinfo=IST).timestamp()))
                # Feed initial bars for baseline
                for m in range(5):
                    ts = base_ts + m * 60.0
                    cm.on_tick("NSE_EQ|RELIANCE", 1300.0 + m * 0.2, 1000 * (m + 1), ts, recv_ns=time.time_ns())
                # Bullish bar with aggressive upward ticks (buy_share should exceed 0.5)
                b_ts = base_ts + 5 * 60.0
                cm.on_tick("NSE_EQ|RELIANCE", 1301.0, 6000, b_ts + 1.0, recv_ns=time.time_ns())
                cm.on_tick("NSE_EQ|RELIANCE", 1302.5, 11000, b_ts + 10.0, recv_ns=time.time_ns())
                cm.on_tick("NSE_EQ|RELIANCE", 1304.0, 18000, b_ts + 25.0, recv_ns=time.time_ns())
                cm.on_tick("NSE_EQ|RELIANCE", 1304.5, 22000, b_ts + 61.0, recv_ns=time.time_ns())

                idx = cm.symbol_to_index["RELIANCE"]
                b_idx = int(cm.current_bar_idx[idx])
                self.assertGreaterEqual(b_idx, 1)
                prev_closed = cm.candles[idx, b_idx - 1]
                self.assertGreater(float(prev_closed["buy_share"]), 0.7)

                # 2. ScoringEngine4 reads the same SHM & produces SetupAlerts
                scoring = ScoringEngine4(
                    shm_name=shm_name,
                    universe_csv=univ_csv,
                    enable_zmq=False,
                    persist_alerts=False,
                    scoring_version="4.0",
                )
                scoring.min_volume_thrust_mult = 1.0
                scoring.min_clv = 0.50
                scoring.min_rov_mult = 0.5
                scoring.pure_3bar_expansion_pct = 0.0010
                scoring.flag_min_flow_share = 0.55
                scoring.flag_min_effort_res = 0.1
                scoring.pure_min_flow_share = 0.55
                scoring.pure_min_thrust_mult = 1.0
                scoring.pure_min_effort_res = 0.1
                # Direct confirmation check on the closed bar proves ER + buy_share flow reads SHM accurately
                c_struct, _upd_ns = scoring._read_candle_seqlock(idx, b_idx - 1)
                alert = scoring._confirm_pure_bar(
                    symbol="RELIANCE",
                    direction="BULL",
                    c=c_struct,
                    rvol=2.5,
                    atr=3.0,
                    clv=0.80,
                    curr_dir_thrust=3.5,
                    baseline_thrust=1.0,
                    curr_rov=2.0,
                    avg_rov=1.0,
                    combined_high=1305.0,
                    combined_low=1300.0,
                    now_ts=b_ts + 61.0,
                )
                self.assertIsNotNone(alert)
                self.assertGreater(alert.buy_share, 0.7)
                self.assertGreater(alert.effort_res, 0.1)
                self.assertGreater(alert.scoring_emit_ns, 0)
            finally:
                if scoring is not None:
                    scoring._detach_shm()
                cm.shm.close()
                cm.shm.unlink()

            # 3. RMSService with local inproc ROUTER quotes server returning Greeks (matches QuotesBrokerClient DEALER)
            router_ipc = f"inproc://e4_quotes_router_{os.getpid()}"
            rms_pub_ipc = f"inproc://e4_rms_pub_{os.getpid()}"
            alerts_ipc = f"inproc://e4_alerts_{os.getpid()}"
            rep_sock = ctx.socket(zmq.ROUTER)
            rep_sock.bind(router_ipc)

            quote_state = {
                "ask": 40.0,
                "bid": 39.2,
                "spread": 0.8,
                "delta": 0.52,
                "gamma": 0.002,
                "theta": -2.0,
            }
            stop_rep = threading.Event()

            def _rep_loop():
                while not stop_rep.is_set():
                    if rep_sock.poll(50):
                        frames = rep_sock.recv_multipart()
                        ident = frames[0]
                        req = unpack_message(frames[-1])
                        assert req.get("include_greeks") is True
                        sp = round((quote_state["ask"] - quote_state["bid"]) / quote_state["ask"], 4)
                        q_payload = {
                            "bid": quote_state["bid"],
                            "ask": quote_state["ask"],
                            "ltp": (quote_state["bid"] + quote_state["ask"]) / 2.0,
                            "spread_pct": sp,
                            "timestamp": time.time(),
                            "delta": quote_state["delta"],
                            "gamma": quote_state["gamma"],
                            "theta": quote_state["theta"],
                            "vega": 1.2,
                            "iv": 0.22,
                            "oi": 500000,
                        }
                        norm_ce = normalize_instrument_token("NSE_FO|RELIANCE26DEC1300CE")
                        rep_sock.send_multipart([
                            ident,
                            b"",
                            pack_message({
                                "quotes": {
                                    norm_ce: q_payload,
                                    "NSE_FO|RELIANCE26DEC1300CE": q_payload,
                                }
                            }),
                        ])

            rep_thread = threading.Thread(target=_rep_loop, daemon=True)
            rep_thread.start()
            rms = None
            try:
                rms = RMSService(
                    alerts_ipc=alerts_ipc,
                    rms_pub_ipc=rms_pub_ipc,
                    quotes_router_ipc=router_ipc,
                    universe_csv=univ_csv,
                    manifest_path=manifest_json,
                    ctx=ctx,
                    persist_opportunities=False,
                    logs_dir=tmpdir,
                    default_expiry_tag="26DEC",
                    max_alerts_per_symbol_per_day=5,
                )
                # Case A: low ATR fails Dyn ATR gate even with valid Greeks & <3% spread
                req_min = solve_dynamic_atr_min(
                    spot=1300.0, ask=40.0, spread_pct=0.02, delta=0.52, gamma=0.002, theta_daily=-2.0
                )
                low_alert = SetupAlert(
                    alert_id="AL_LOW",
                    symbol="RELIANCE",
                    direction="BULL",
                    archetype="FLAG_BREAKOUT",
                    trigger_price=1300.0,
                    timestamp=time.time(),
                    flag_high=1300.0,
                    flag_low=1295.0,
                    atr=0.5,  # atr_pct ~ 0.00038 < floor 0.0010 & dyn_atr_min
                    rvol=2.5,
                    clv=0.80,
                    buy_share=0.72,
                    effort_res=1.35,
                    tick_received_ns=time.time_ns() - 2_000_000,
                    scoring_emit_ns=time.time_ns(),
                )
                self.assertIsNone(rms.process_alert(low_alert))

                # Case B: sufficient ATR passes Dyn ATR gate and carries latency/flow telemetry
                ok_alert = SetupAlert(
                    alert_id="AL_OK",
                    symbol="RELIANCE",
                    direction="BULL",
                    archetype="FLAG_BREAKOUT",
                    trigger_price=1300.0,
                    timestamp=time.time(),
                    flag_high=1300.0,
                    flag_low=1295.0,
                    atr=max(5.0, req_min * 1300.0 * 1.5),
                    rvol=2.8,
                    clv=0.82,
                    buy_share=0.74,
                    effort_res=1.40,
                    tick_received_ns=time.time_ns() - 2_500_000,
                    scoring_emit_ns=time.time_ns() - 500_000,
                )
                opp = rms.process_alert(ok_alert)
                self.assertIsNotNone(opp)
                self.assertIn("ATM", opp.strikes)
                self.assertAlmostEqual(opp.buy_share, 0.74)
                self.assertGreater(opp.dyn_atr_min, 0.0)
                self.assertGreater(opp.rms_emit_ns, ok_alert.tick_received_ns)
            finally:
                stop_rep.set()
                rep_thread.join(timeout=1.0)
                if rms is not None:
                    rms.sub.close(0)
                    rms.pub.close(0)
                    rms.quotes_client.close()
                rep_sock.close(0)
                ctx.term()

    def test_03_system_latency_buy_sell_modify_delayed_exclusion_and_live_service_pnl(self):
        """
        Verify:
        1. Paper & Delayed superstructures emit SYSTEM_LATENCY on BUY, MODIFY, SELL.
        2. DelayedSuperstructure latency is measured before _DELAY_RNG wait (<500ms even with 30s delay).
        3. Failed delayed MODIFY when SL hit before release logs TRADE_MODIFY_FAILED.
        4. LiveService aggregates latency_telemetry + avg_track_net_pnl without double counting modes.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            today_str = datetime.now(IST).strftime("%Y-%m-%d")
            paper = PaperSuperstructure(
                track_names=["trend_pullback"],
                recordings_dir=tmpdir,
                starting_capital=250000.0,
            )
            delayed = DelayedSuperstructure(
                track_names=["trend_pullback"],
                recordings_dir=tmpdir,
                starting_capital=250000.0,
                min_delay_ms=30000.0,
                max_delay_ms=30000.0,
            )
            # Close ZMQ DEALER sockets cleanly in standalone superstructure unit test
            for ss in (paper, delayed):
                if getattr(ss, "quotes_client", None):
                    ss.quotes_client.close()
                    ss.quotes_client = None

            now_ts = float(int(datetime(2026, 12, 3, 10, 30, 0, tzinfo=IST).timestamp()))
            opp_payload = {
                "opp_id": "OPP_INFY_1",
                "alert_id": "AL_INFY_1",
                "symbol": "INFY",
                "direction": "BULL",
                "archetype": "FLAG_BREAKOUT",
                "trigger_price": 1500.0,
                "strategy_id": "momentum",
                "flag_high": 1500.0,
                "flag_low": 1495.0,
                "atr": 4.0,
                "rvol": 2.5,
                "clv": 0.80,
                "timestamp": now_ts,
                "tick_received_ns": time.time_ns() - 1_500_000,
                "rms_emit_ns": time.time_ns() - 500_000,
                "strikes": {
                    "ATM": {
                        "token": "NSE_FO|INFY26DEC1500CE",
                        "symbol": "INFY26DEC1500CE",
                        "strike": 1500.0,
                        "lot_size": 400,
                        "bid": 49.5,
                        "ask": 50.0,
                        "ltp": 49.8,
                        "timestamp": now_ts,
                    }
                },
            }

            try:
                # BUY in both modes
                opp_obj = ActionableOpportunity(**opp_payload)
                paper.on_opportunity(opp_obj)
                delayed.on_opportunity(opp_obj)

                # Delayed releases BUY after +30s
                t1 = now_ts + 31.0
                delayed.on_tick("NSE_FO|INFY26DEC1500CE", 50.2, 50.0, 50.5, t1, tick_recv_ns=time.time_ns())

                # Price moves up +8% (below target, past breakeven +2.5%) -> queues SL MODIFY in delayed without hitting target
                t2 = t1 + 2.0
                paper.on_tick("NSE_FO|INFY26DEC1500CE", 54.2, 54.0, 54.5, t2, tick_recv_ns=time.time_ns())
                delayed.on_tick("NSE_FO|INFY26DEC1500CE", 54.2, 54.0, 54.5, t2, tick_recv_ns=time.time_ns())

                # Delayed SL drops BEFORE +30s modify release -> old SL (~47.5) hits -> SELL queued + TRADE_MODIFY_FAILED!
                t3 = t2 + 10.0
                delayed.on_tick("NSE_FO|INFY26DEC1500CE", 45.2, 45.0, 45.5, t3, tick_recv_ns=time.time_ns())
                # Flush past BOTH delayed MODIFY (t2+30) and delayed SELL (t3+30)
                delayed.on_tick("NSE_FO|INFY26DEC1500CE", 45.2, 45.0, 45.5, t3 + 35.0, tick_recv_ns=time.time_ns())

                # Close Paper position cleanly at profit
                paper.on_tick("NSE_FO|INFY26DEC1500CE", 56.2, 56.0, 56.5, t3 + 36.0, tick_recv_ns=time.time_ns())
                for tr in paper.tracks.values():
                    for tid in list(tr.active_trades.keys()):
                        tr.exit_trade(tid, exit_price=56.0, reason="TARGET_HIT", timestamp=t3 + 37.0, tick_recv_ns=time.time_ns())
            finally:
                for ss in (paper, delayed):
                    for jf in ss._journal_files.values():
                        try:
                            jf.close()
                        except Exception:
                            pass

            # Inspect journals
            j_dir = os.path.join(tmpdir, today_str, "journal")
            with open(os.path.join(j_dir, "journal_paper_trend_pullback.jsonl"), "r", encoding="utf-8") as jf:
                p_events = [json.loads(line) for line in jf if line.strip()]
            with open(os.path.join(j_dir, "journal_paper_delayed_trend_pullback.jsonl"), "r", encoding="utf-8") as jf:
                d_events = [json.loads(line) for line in jf if line.strip()]

            p_lat = [e["data"] for e in p_events if e.get("event") == "SYSTEM_LATENCY"]
            d_lat = [e["data"] for e in d_events if e.get("event") == "SYSTEM_LATENCY"]
            self.assertEqual({x["transaction_type"] for x in p_lat}, {"BUY", "SELL"})
            self.assertEqual({x["transaction_type"] for x in d_lat}, {"BUY", "MODIFY", "SELL"})
            # Critical requirement: delayed latency must NOT include 30,000ms random wait!
            for sample in d_lat:
                self.assertLess(float(sample["internal_system_ms"]), 500.0)
            self.assertTrue(any(e.get("event") == "TRADE_MODIFY_FAILED" for e in d_events))

            # Verify LiveService summary aggregation & avg_track_net_pnl
            live_svc = LiveService(recordings_dir=tmpdir)
            summary = live_svc.scan_live_journals(force=True)
            overall = summary["overall"]
            p_net = summary["modes"]["paper"]["summary"]["net_pnl"]
            d_net = summary["modes"]["paper_delayed"]["summary"]["net_pnl"]
            # avg_track_net_pnl averages across mode-track entries (1 paper + 1 delayed = 2), NOT sum!
            self.assertAlmostEqual(overall["avg_track_net_pnl"], round((p_net + d_net) / 2.0, 2), places=2)
            tel = overall["latency_telemetry"]
            self.assertEqual(tel["sample_count"], len(p_lat) + len(d_lat))
            self.assertLess(tel["avg_system_latency_ms"], 500.0)
            self.assertIn("BUY", tel["by_tx_type"])
            self.assertIn("MODIFY", tel["by_tx_type"])
            self.assertIn("SELL", tel["by_tx_type"])

    def test_04_health_tier_separation_and_alert_ack(self):
        """Verify HealthService separates Core vs Strategy tabs and Acknowledge resets banner to GREEN."""
        self.assertEqual(infer_log_tier("feed_handler.log"), "CORE")
        self.assertEqual(infer_log_tier("quotes_broker.log"), "CORE")
        self.assertEqual(infer_log_tier("rms_service.log"), "CORE")
        self.assertEqual(infer_log_tier("live_runner.log"), "STRATEGY")

        with tempfile.TemporaryDirectory() as tmpdir:
            logs_dir = os.path.join(tmpdir, "logs")
            exec_dir = os.path.join(logs_dir, "exec_logs")
            os.makedirs(exec_dir, exist_ok=True)
            today_str = datetime.now(IST).strftime("%Y-%m-%d")

            with open(os.path.join(exec_dir, "feed_handler.log"), "w", encoding="utf-8") as f:
                f.write(f"[{today_str} 09:20:00.100 IST] [ERROR] [FEED] WebSocket dropped\n")
            with open(os.path.join(exec_dir, "live_runner.log"), "w", encoding="utf-8") as f:
                f.write(f"[{today_str} 09:21:00.200 IST] [WARN] [RMS] Minor slippage warning\n")

            pids_file = os.path.join(tmpdir, "pids.json")
            with open(pids_file, "w", encoding="utf-8") as f:
                json.dump({}, f)

            hs = HealthService(logs_dir=logs_dir, pids_file=pids_file)
            core_st = hs.get_status(target_date=today_str, tier="CORE", ps_metrics={})
            strat_st = hs.get_status(target_date=today_str, tier="STRATEGY", ps_metrics={})
            self.assertEqual(core_st["overall_status"], "RED")
            self.assertEqual(strat_st["overall_status"], "YELLOW")
            self.assertEqual(hs.get_logs(date_str=today_str, tier="CORE")["counts"]["matched"], 1)
            self.assertEqual(hs.get_logs(date_str=today_str, tier="STRATEGY")["counts"]["matched"], 1)

            hs.acknowledge_alerts(target_date=today_str)
            post_ack = hs.get_status(target_date=today_str, tier="ALL", ps_metrics={})
            self.assertEqual(post_ack["overall_status"], "GREEN")
            self.assertIsNotNone(post_ack["acknowledged_at"])
            self.assertEqual(post_ack["summary"]["today_errors"], 0)
            self.assertEqual(post_ack["summary"]["today_warns"], 0)

            # New error emitted after ack timestamp flips banner back to RED
            future_hms = "23:59:59.000"
            with open(os.path.join(exec_dir, "live_runner.log"), "a", encoding="utf-8") as f:
                f.write(f"[{today_str} {future_hms} IST] [ERROR] [LIVE] Fresh post-ack failure\n")
            after_err = hs.get_status(target_date=today_str, tier="ALL", ps_metrics={})
            self.assertEqual(after_err["overall_status"], "RED")
            self.assertEqual(after_err["summary"]["today_errors"], 1)

    def test_05_multi_capital_sim_and_clear_cache(self):
        """Verify multi-capital job produces separate batch runs & SimDiskCache.clear_all invalidates v2 cache."""
        with tempfile.TemporaryDirectory() as tmpdir:
            rec_dir = os.path.join(tmpdir, "recordings")
            cache_dir = os.path.join(tmpdir, "cache")
            day_dir = os.path.join(rec_dir, "2026-12-01")
            os.makedirs(day_dir, exist_ok=True)

            # Build minimal valid equity & options parquet for 2026-12-01 using standard ColumnarSimEngine names
            ts0 = float(int(datetime(2026, 12, 1, 9, 15, 0, tzinfo=IST).timestamp()))
            eq_rows = [
                {
                    "token": "NSE:TCS",
                    "symbol": "TCS",
                    "ltp": 3500.0 + i * 2.0,
                    "volume": 1000 * (i + 1),
                    "exchange_timestamp": ts0 + i * 60.0,
                }
                for i in range(6)
            ]
            pl.DataFrame(eq_rows).write_parquet(os.path.join(day_dir, "equity_ticks_0.parquet"))

            opt_rows = [
                {
                    "token": "NSE:TCS26DEC3500CE",
                    "symbol": "TCS26DEC3500CE",
                    "bid": 45.0,
                    "ask": 45.5,
                    "ltp": 45.2,
                    "bid_qty": 500,
                    "ask_qty": 500,
                    "delta": 0.50,
                    "gamma": 0.002,
                    "theta": -2.0,
                    "exchange_timestamp": ts0 + i * 60.0,
                }
                for i in range(6)
            ]
            pl.DataFrame(opt_rows).write_parquet(os.path.join(day_dir, "option_depth_0.parquet"))

            sim = SimulationService(recordings_dir=rec_dir, cache_dir=cache_dir)
            payload = {
                "date": "2026-12-01",
                "capitals": [250000, 500000],
                "run_ids_by_capital": {"250000": "RUN-C250", "500000": "RUN-C500"},
                "batch_ids_by_capital": {"250000": "BATCH-C250", "500000": "BATCH-C500"},
                "batch_labels_by_capital": {"250000": "Cap ₹2.5L", "500000": "Cap ₹5.0L"},
                "global_settings": {"modes": ["paper", "paper_delayed"], "scoring_version": "4.0"},
            }

            async def _run_twice():
                r1 = await sim.run_multi_capital_day_job(payload)
                r2 = await sim.run_multi_capital_day_job({
                    **payload,
                    "run_ids_by_capital": {"250000": "RUN-C250-B", "500000": "RUN-C500-B"},
                })
                return r1, r2

            with patch("web.simulation_service.os.path.exists", wraps=os.path.exists):
                # Force synchronous worker execution inside our temp cache_dir via patched _simulation_worker_process
                def _local_worker(q, res_file, t_date, plan, r_dir, pre_candles):
                    import pickle
                    local_sim = SimulationService(recordings_dir=r_dir, cache_dir=cache_dir)
                    out = local_sim._execute_worker_plan(t_date, plan, progress_cb=None, precompute_candles=pre_candles)
                    with open(res_file, "wb") as pf:
                        pickle.dump(out, pf)
                    q.put({"type": "done", "file": res_file})

                class _FakeThreadProc:
                    def __init__(self, target, args, daemon=True):
                        self._t = threading.Thread(target=target, args=args, daemon=daemon)
                        self.exitcode = 0
                    def start(self):
                        self._t.start()
                    def is_alive(self):
                        return self._t.is_alive()
                    def join(self, timeout=None):
                        self._t.join(timeout=timeout)
                    def terminate(self):
                        pass

                class _FakeQueue:
                    def __init__(self):
                        import queue
                        self._q = queue.Queue()
                    def put(self, item, timeout=None):
                        self._q.put(item, timeout=timeout)
                    def get_nowait(self):
                        return self._q.get_nowait()
                    def empty(self):
                        return self._q.empty()
                    def close(self):
                        pass

                class _FakeCtx:
                    def Queue(self):
                        return _FakeQueue()
                    def Process(self, target, args, daemon=True):
                        return _FakeThreadProc(_local_worker, args, daemon=daemon)

                with patch("web.simulation_service.mp.get_context", return_value=_FakeCtx()):
                    r1, r2 = asyncio.run(_run_twice())
            c_stats = sim.clear_disk_cache()

            self.assertEqual(r1["status"], "completed", msg=str(r1))
            self.assertEqual(len(r1["runs"]), 2)
            self.assertEqual({x["batch_id"] for x in r1["runs"]}, {"BATCH-C250", "BATCH-C500"})
            self.assertEqual({x["capital"] for x in r1["runs"]}, {250000.0, 500000.0})
            # Second run hits SimDiskCache v2 cleanly with 0 misses!
            self.assertEqual(r2["status"], "completed", msg=str(r2))
            for cap_run in r2["runs"]:
                self.assertTrue(cap_run["cached"])
            self.assertGreaterEqual(c_stats["removed_files"], 1)


if __name__ == "__main__":
    unittest.main()
