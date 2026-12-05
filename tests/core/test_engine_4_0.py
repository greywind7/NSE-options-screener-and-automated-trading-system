"""
Unit Tests for Engine 4.0 Pipeline:
- CANDLE_DTYPE 48-byte buy_share & CandleManager Lee-Ready tick flow
- ScoringEngine4 Effort-vs-Result Flag/Pure gates & deferred ATR (no equity ATR filter)
- QuotesBroker snapshot-only Greeks vs lean QUOTE.* XPUB stream
- RMSService Dynamic Greeks ATR_min gate, Thursday post-15:30 rollover, daily cap persistence
- AlertService consuming RMS ActionableOpportunity JSONL with individual contract metadata
"""
from datetime import datetime
import json
import os
import tempfile
import threading
import time
import unittest
import zmq

from common.utils.greeks import PRE_GREEKS_CUTOFF_DATE, compute_assumed_delta, is_pre_greeks_date, solve_dynamic_atr_min
from core.candles.candle_manager import CandleManager
from core.candles.shm_layout import CANDLE_DTYPE, create_or_attach_shm, get_shm_views, unlink_shm
from core.common.ipc_schemas import SetupAlert, unpack_message
from core.common.time_utils import IST
from core.quotes.quotes_broker import QuotesBroker, QuotesBrokerClient
from core.rms.rms_service import RMSService, get_current_expiry_tag
from strategies.momentum.scoring_engine import ScoringEngine4
from web.alert_service import AlertService


class TestEngine4Components(unittest.TestCase):
    def test_candle_dtype_and_lee_ready_flow(self):
        self.assertEqual(CANDLE_DTYPE.itemsize, 48)
        self.assertIn("buy_share", CANDLE_DTYPE.names)

        shm_name = "test_e4_cm_shm"
        cm = CandleManager(
            sub_ipc="inproc://unused_cm_feed",
            shm_name=shm_name,
            enable_zmq=False,
            manage_consumer_signals=False,
        )
        try:
            sym = cm.index_to_symbol[0]
            ts0 = datetime(2026, 12, 1, 9, 20, 10, tzinfo=IST).timestamp()
            # Initial tick establishes baseline price 100.0
            cm.on_tick(token=sym, ltp=100.0, vol=1000, ts=ts0, recv_ns=111_000_000)
            # Uptick (+2.0 price, +300 vol -> buy bucket)
            cm.on_tick(token=sym, ltp=102.0, vol=1300, ts=ts0 + 5, recv_ns=222_000_000)
            # Downtick (-0.5 price, +100 vol -> sell bucket)
            cm.on_tick(token=sym, ltp=101.5, vol=1400, ts=ts0 + 10, recv_ns=333_000_000)

            bar_idx, _, _ = cm._get_bar_index(ts0 + 10)
            bar = cm.candles[0, bar_idx]
            self.assertAlmostEqual(float(bar["buy_share"]), 300.0 / 400.0, places=4)
            self.assertEqual(int(cm.headers[0]["last_update_ns"]), 333_000_000)
        finally:
            cm.stop()
            unlink_shm(shm_name)

    def test_scoring_engine_4_effort_res_and_no_atr_gate(self):
        shm_name = "test_e4_se_shm"
        shm = create_or_attach_shm(name=shm_name, create=True)
        headers, candles = get_shm_views(shm)
        headers[:] = 0
        candles[:] = 0
        candles["buy_share"] = 0.5

        engine = ScoringEngine4(
            shm_name=shm_name,
            pool=None,
            universe_csv="data/filtered.csv",
            enable_zmq=False,
            persist_alerts=False,
            scoring_version="4.0",
            scoring_mode="effort_res",
        )
        try:
            dt_base = datetime(2026, 12, 1, 9, 15, 0, tzinfo=IST).timestamp()
            bar_idx = 4
            now_ts = dt_base + bar_idx * 300.0 + 30.0  # 30s elapsed (>= 15s)

            # Build pole bar 0 and contractions bars 1..3
            def set_bar(b_idx, ts, o, h, l, c, vol, rvol=1.0, atr=1.0, bs=0.5, closed=True):
                b = candles[0, b_idx]
                b["timestamp"] = int(ts)
                b["open"] = o
                b["high"] = h
                b["low"] = l
                b["close"] = c
                b["volume"] = vol
                b["rvol"] = rvol
                b["atr"] = atr
                b["buy_share"] = bs
                b["is_closed"] = closed

            # Very small equity ATR% (1.0 on 1000 = 0.10%) must NOT be dropped by ScoringEngine4 (deferred to RMS!)
            set_bar(0, dt_base, 1000.0, 1010.0, 1000.0, 1009.0, 10000, rvol=2.6, atr=1.0)
            set_bar(1, dt_base + 300, 1009.0, 1009.5, 1006.0, 1007.0, 2000, rvol=1.0, atr=1.0)
            set_bar(2, dt_base + 600, 1007.0, 1008.0, 1005.5, 1006.5, 1800, rvol=1.0, atr=1.0)
            set_bar(3, dt_base + 900, 1006.5, 1007.5, 1006.0, 1007.0, 1500, rvol=1.0, atr=1.0)

            headers[0]["last_update_ns"] = 987_654_321
            # Low money flow (0.45) must fail ER check even with CLV=0.90 & rVOL=3.0
            set_bar(4, dt_base + 1200, 1007.0, 1012.0, 1007.0, 1011.5, 3000, rvol=3.0, atr=1.0, bs=0.45, closed=False)
            self.assertEqual(len(engine.evaluate_universe(now_ts=now_ts)), 0)

            # Now set institutional buyer flow (buy_share=0.72, body=4.5, atr=1.0 -> ER large, CLV=0.90 >= 0.55)
            candles[0, 4]["buy_share"] = 0.72
            engine.meta[engine.index_to_symbol[0]].last_evaluated_ts = 0.0
            alerts = engine.evaluate_universe(now_ts=now_ts)
            self.assertEqual(len(alerts), 1)
            self.assertEqual(alerts[0].archetype, "FLAG_BULL_BREAKOUT")
            self.assertAlmostEqual(alerts[0].atr, 1.0, places=4)
            self.assertAlmostEqual(alerts[0].buy_share, 0.72, places=3)
            self.assertGreaterEqual(alerts[0].effort_res, 1.10)
            self.assertEqual(alerts[0].tick_received_ns, 987_654_321)
        finally:
            engine.stop()
            shm.close()
            unlink_shm(shm_name)

    def test_snapshot_greeks_rms_dynamic_atr_and_alert_service(self):
        ctx = zmq.Context()
        broker = QuotesBroker(
            feed_ipc="inproc://t4_feed",
            router_ipc="inproc://t4_router",
            stream_ipc="inproc://t4_stream",
            heartbeat_ipc="inproc://t4_hb",
            ctx=ctx,
            feed_equity_ipc=None,
        )
        t = threading.Thread(target=broker.start, daemon=True)
        t.start()
        time.sleep(0.05)

        stream_sub = ctx.socket(zmq.SUB)
        stream_sub.setsockopt(zmq.LINGER, 0)
        stream_sub.setsockopt(zmq.RCVTIMEO, 500)
        stream_sub.setsockopt(zmq.SUBSCRIBE, b"QUOTE")
        stream_sub.connect("inproc://t4_stream")

        client = QuotesBrokerClient(router_ipc="inproc://t4_router", ctx=ctx)
        tmp_dir = tempfile.mkdtemp(prefix="e4_rms_")
        rms = RMSService(
            alerts_ipc="inproc://t4_alerts",
            rms_pub_ipc="inproc://t4_rms_pub",
            quotes_router_ipc="inproc://t4_router",
            ctx=ctx,
            default_expiry_tag="03DEC",
            persist_opportunities=True,
            logs_dir=tmp_dir,
        )
        try:
            tok = "NSE:TCS03DEC3500CE"
            client.subscribe([tok], client_id="paper")
            broker.on_tick({
                "token": tok,
                "symbol": "TCS",
                "ltp": 35.0,
                "bid": 34.8,
                "ask": 35.2,
                "bid_qty": 100,
                "ask_qty": 100,
                "delta": 0.52,
                "gamma": 0.004,
                "theta": -3.5,
                "iv": 24.5,
                "oi": 150000,
                "exchange_timestamp": 1796115000.0,
            })

            # 1. XPUB stream MUST NOT include Greeks
            _topic, raw = stream_sub.recv_multipart()
            stream_msg = unpack_message(raw)
            self.assertNotIn("delta", stream_msg)
            self.assertNotIn("gamma", stream_msg)

            # 2. ROUTER snapshot MUST include Greeks when requested, and omit on legacy default GET_QUOTES
            legacy_q = client.get_quote(tok)
            self.assertIsNotNone(legacy_q)
            self.assertNotIn("delta", legacy_q)
            snap = client.get_quote(tok, include_greeks=True)
            self.assertIsNotNone(snap)
            self.assertAlmostEqual(snap["delta"], 0.52, places=4)
            self.assertAlmostEqual(snap["gamma"], 0.004, places=5)

            # 3. Weak ATR (below dyn_atr_min) rejected by RMS; strong ATR passes & persists
            req_atr = solve_dynamic_atr_min(
                spot=3500.0, ask=35.2, spread_pct=0.4 / 35.2, delta=0.52, gamma=0.004, theta_daily=-3.5
            )
            weak_alert = SetupAlert(
                alert_id="ALT_WEAK",
                symbol="TCS",
                direction="BULL",
                archetype="FLAG_BULL_BREAKOUT",
                trigger_price=3500.0,
                rvol=3.0,
                clv=0.8,
                atr=3500.0 * (req_atr * 0.5),
                flag_high=3505.0,
                flag_low=3490.0,
                timestamp=1796115010.0,
            )
            self.assertIsNone(rms.process_alert(weak_alert))

            strong_alert = SetupAlert(
                alert_id="ALT_OK",
                symbol="TCS",
                direction="BULL",
                archetype="FLAG_BULL_BREAKOUT",
                trigger_price=3500.0,
                rvol=3.1,
                clv=0.82,
                atr=3500.0 * max(req_atr * 1.25, 0.0030),
                flag_high=3505.0,
                flag_low=3490.0,
                timestamp=1796115010.0,
                buy_share=0.68,
                effort_res=2.1,
            )
            opp = rms.process_alert(strong_alert)
            self.assertIsNotNone(opp)
            self.assertIn("ATM", opp.strikes)
            self.assertGreater(opp.strikes["ATM"]["dyn_atr_min"], 0.0)

            # 4. AlertService reads RMS opportunities JSONL cleanly with qualifying strikes
            date_str = datetime.fromtimestamp(1796115010.0, tz=IST).strftime("%Y-%m-%d")
            svc = AlertService(logs_dir=tmp_dir)
            ui_data = svc.get_alerts(target_date=date_str)
            self.assertEqual(ui_data["total_count"], 1)
            self.assertEqual(ui_data["alerts"][0]["source"], "RMS")
            self.assertTrue(len(ui_data["alerts"][0]["qualifying_strikes"]) >= 1)

            # 5. Thursday post-15:30 expiry tag rollover & pre-Greeks date check
            self.assertEqual(get_current_expiry_tag(now_dt=datetime(2026, 11, 26, 15, 29, tzinfo=IST)), "26NOV")
            self.assertEqual(get_current_expiry_tag(now_dt=datetime(2026, 11, 26, 15, 30, tzinfo=IST)), "03DEC")
            self.assertTrue(is_pre_greeks_date("2026-11-27"))
            self.assertFalse(is_pre_greeks_date(PRE_GREEKS_CUTOFF_DATE))
            self.assertGreater(compute_assumed_delta(3500.0, 3500.0, "CE", 5.0, 40.0), 0.30)
        finally:
            stream_sub.close(linger=0)
            client.close()
            rms.stop()
            broker.stop()
            ctx.term()


if __name__ == "__main__":
    unittest.main()
