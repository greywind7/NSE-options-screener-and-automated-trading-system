"""
Unit Tests for Phase 2 Engine 4.0 Simulation & MODIFY Queue Mechanics:
- DelayedSuperstructure & ColumnarSimEngine SL MODIFY queuing + journal events
- Race condition: Old SL hit BEFORE delayed MODIFY releases -> TRADE_MODIFY_FAILED (MODIFY_FAILED_SL_HIT_EARLIER)
- ColumnarSimEngine Pre-Greeks (< 2026-11-30) vs Live-Greeks (>= 2026-11-30) strict date safeguard
"""
from datetime import datetime
import threading
import time
import unittest
import polars as pl
import zmq

from common.interfaces import TradeState
from common.tracks.fast_momentum import FastMomentumTrack
from core.common.ipc_schemas import ActionableOpportunity, OrderResult
from core.common.time_utils import IST
from core.quotes.quotes_broker import QuotesBroker
from execution.superstructures.delayed import DelayedSuperstructure
from simulation.columnar_sim_engine import ColumnarSimEngine, SimDelayedExecutionContext


class TestDelayedModifyAndPreGreeksSafeguard(unittest.TestCase):
    def test_delayed_modify_race_fails_when_sl_hit_earlier(self):
        ctx = SimDelayedExecutionContext(min_delay_ms=5000.0, max_delay_ms=5000.0)
        track = FastMomentumTrack(
            track_name="fast_momentum_ATM",
            context=ctx,
            target_pct=0.20,
            sl_pct=0.05,
            breakeven_trigger_pct=0.025,
            preferred_mode="ATM",
            allocated_capital=250000.0,
        )
        t0 = 1796115000.0
        opp = ActionableOpportunity(
            opp_id="OPP_1",
            alert_id="ALT_1",
            symbol="TCS",
            direction="BULL",
            archetype="FLAG_BULL_BREAKOUT",
            trigger_price=3500.0,
            strikes={
                "ATM": {
                    "token": "NSE:TCS03DEC3500CE",
                    "strike": 3500.0,
                    "option_type": "CE",
                    "bid": 99.5,
                    "ask": 100.0,
                    "bid_qty": 500,
                    "ask_qty": 500,
                    "lot_size": 100,
                }
            },
            timestamp=t0,
        )
        trade = track.on_opportunity(opp)
        self.assertIsNotNone(trade)
        # Clear pending BUY immediately as filled at 100.0
        _rel_buy, buy_req = ctx.pending_orders.pop(0)
        track.on_order_result(
            OrderResult(order_id=buy_req.order_id, status="FILLED", fill_price=100.0, fill_quantity=100, fill_timestamp=t0)
        )
        self.assertAlmostEqual(trade.stop_loss, 95.0, places=2)

        # Tick 1 (t0 + 1s): Price spikes to 104.0 (>= +2.5% breakeven trigger) -> queues MODIFY SL to 100.0,
        # while active confirmed trade.stop_loss stays at 95.0!
        track.on_tick("NSE:TCS03DEC3500CE", ltp=104.0, bid=104.0, ask=104.5, ts=t0 + 1.0)
        self.assertAlmostEqual(trade.stop_loss, 95.0, places=2)
        self.assertEqual(ctx.modify_stats["submitted"], 1)
        self.assertEqual(len(ctx.pending_orders), 1)
        rel_mod_ts, mod_req = ctx.pending_orders.pop(0)
        self.assertEqual(mod_req.transaction_type, "MODIFY")
        self.assertAlmostEqual(mod_req.trigger_price, 100.0, places=2)

        # Tick 2 (t0 + 2s, BEFORE 5s delayed MODIFY release): crash to 94.0 -> hits confirmed old SL (95.0)!
        track.on_tick("NSE:TCS03DEC3500CE", ltp=94.0, bid=94.0, ask=94.5, ts=t0 + 2.0)
        self.assertEqual(trade.status, "CLOSED")
        self.assertEqual(trade.exit_reason, "SL_HIT")

        # Tick 3 (rel_mod_ts = t0 + 6s): MODIFY releases -> MUST fail with MODIFY_FAILED_SL_HIT_EARLIER!
        track.on_order_result(
            OrderResult(
                order_id=mod_req.order_id,
                status="REJECTED",
                fill_price=0.0,
                fill_quantity=0,
                fill_timestamp=rel_mod_ts,
                error_message="MODIFY_FAILED_SL_HIT_EARLIER",
            )
        )
        self.assertEqual(ctx.modify_stats["failed"], 1)
        self.assertEqual(ctx.modify_events[-1]["data"]["reason"], "MODIFY_FAILED_SL_HIT_EARLIER")

    def test_delayed_modify_succeeds_after_delay(self):
        ctx = SimDelayedExecutionContext(min_delay_ms=2000.0, max_delay_ms=2000.0)
        track = FastMomentumTrack(
            track_name="fast_momentum_ATM",
            context=ctx,
            target_pct=0.20,
            sl_pct=0.05,
            breakeven_trigger_pct=0.025,
            preferred_mode="ATM",
            allocated_capital=250000.0,
        )
        t0 = 1796115000.0
        opp = ActionableOpportunity(
            opp_id="OPP_2",
            alert_id="ALT_2",
            symbol="TCS",
            direction="BULL",
            archetype="FLAG_BULL_BREAKOUT",
            trigger_price=3500.0,
            strikes={
                "ATM": {
                    "token": "NSE:TCS03DEC3500CE",
                    "strike": 3500.0,
                    "option_type": "CE",
                    "bid": 99.5,
                    "ask": 100.0,
                    "bid_qty": 500,
                    "ask_qty": 500,
                    "lot_size": 100,
                }
            },
            timestamp=t0,
        )
        trade = track.on_opportunity(opp)
        _rb, buy_req = ctx.pending_orders.pop(0)
        track.on_order_result(
            OrderResult(order_id=buy_req.order_id, status="FILLED", fill_price=100.0, fill_quantity=100, fill_timestamp=t0)
        )
        track.on_tick("NSE:TCS03DEC3500CE", ltp=104.0, bid=104.0, ask=104.5, ts=t0 + 1.0)
        rel_ts, mod_req = ctx.pending_orders.pop(0)
        track.on_order_result(
            OrderResult(order_id=mod_req.order_id, status="FILLED", fill_price=mod_req.trigger_price, fill_quantity=100, fill_timestamp=rel_ts)
        )
        self.assertEqual(ctx.modify_stats["filled"], 1)
        self.assertAlmostEqual(trade.stop_loss, 100.0, places=2)

    def test_pre_greeks_vs_post_greeks_safeguard(self):
        # Pre-Greeks (< 2026-11-30) WITHOUT delta/gamma -> assumed delta allowed
        pre_ts = datetime(2026, 11, 20, 10, 0, tzinfo=IST).timestamp()
        df_pre_opt = pl.DataFrame({
            "token": ["NSE:SIMTESTX26NOV3500CE"],
            "symbol": ["SIMTESTX26NOV3500CE"],
            "exchange_timestamp": [pre_ts],
            "bid": [49.5],
            "ask": [50.0],
            "ltp": [49.8],
            "bid_qty": [500],
            "ask_qty": [500],
        })
        eng_pre = ColumnarSimEngine(
            data_path=".",
            modes=["paper"],
            tracks=["fast_momentum_ATM"],
            session_date="2026-11-20",
            cached_equity_df=pl.DataFrame(),
            cached_options_df=df_pre_opt,
        )
        eng_pre.load_data()
        strikes_pre = eng_pre.resolve_sim_strikes("SIMTESTX", "BULL", 3500.0, pre_ts, atr=10.5, session_date="2026-11-20")
        self.assertIn("ATM", strikes_pre)
        self.assertGreater(eng_pre._assumed_greeks_uses, 0)
        self.assertEqual(eng_pre._missing_greeks_warnings, 0)

        # Post-Greeks (>= 2026-11-30) WITHOUT delta -> MUST warn & refuse assumed delta!
        post_ts = datetime(2026, 12, 3, 10, 0, tzinfo=IST).timestamp()
        df_post_missing = pl.DataFrame({
            "token": ["NSE:SIMTESTX29DEC3500CE"],
            "symbol": ["SIMTESTX29DEC3500CE"],
            "exchange_timestamp": [post_ts],
            "bid": [49.5],
            "ask": [50.0],
            "ltp": [49.8],
            "bid_qty": [500],
            "ask_qty": [500],
        })
        eng_post = ColumnarSimEngine(
            data_path=".",
            modes=["paper"],
            tracks=["fast_momentum_ATM"],
            session_date="2026-12-03",
            cached_equity_df=pl.DataFrame(),
            cached_options_df=df_post_missing,
        )
        eng_post.load_data()
        eng_post.resolve_sim_strikes("SIMTESTX", "BULL", 3500.0, post_ts, atr=10.5, session_date="2026-12-03")
        self.assertEqual(eng_post._assumed_greeks_uses, 0)
        self.assertGreater(eng_post._missing_greeks_warnings, 0)


if __name__ == "__main__":
    unittest.main()
