"""
Unit tests verifying the canonical transaction charges formula across Live, Tracks,
Simulation, Web services, and CLI reporting:
    Total Charges = (20 entry + 20 exit + 0.23% * sell_price * qty) * 118% GST.
"""
import json
import os
import tempfile
import time
import unittest

from common.interfaces import ExecutionContext, OrderRequest
from common.tracks.factory import create_tracks
from common.tracks.fast_momentum import FastMomentumTrack
from core.common.charges import (
    DEFAULT_BROKERAGE_PER_ORDER,
    DEFAULT_GST_PCT,
    DEFAULT_SELL_PREMIUM_CHARGE_PCT,
    calculate_entry_charges,
    calculate_round_trip_charges,
    resolve_open_trade_charges,
    resolve_trade_charges,
)
from core.common.ipc_schemas import ActionableOpportunity
from core.config.config_loader import get_config_manager
from web.historical_service import HistoricalService
from web.live_service import LiveService


class _DummyCtx(ExecutionContext):
    def __init__(self, mode="paper"):
        self._mode = mode
        self.events = []

    @property
    def mode(self) -> str:
        return self._mode

    def is_frozen(self) -> bool:
        return False

    def submit_order(self, request: OrderRequest) -> None:
        pass

    def cancel_order(self, order_id: str) -> None:
        pass

    def record_trade_event(self, event_type: str, data: dict) -> None:
        self.events.append((event_type, data))


class TestChargesFormula(unittest.TestCase):
    def test_canonical_formula_and_config_defaults(self):
        cfg = get_config_manager()
        exec_root = cfg.execution.get("execution", {})
        mom_cfg = cfg.strategy.get("strategies", {}).get("momentum", {})
        self.assertEqual(exec_root.get("brokerage_per_order"), 20.0)
        self.assertEqual(mom_cfg.get("brokerage_per_order"), 20.0)
        self.assertAlmostEqual(float(exec_root.get("sell_premium_charge_pct", 0.0)), 0.0023)
        self.assertAlmostEqual(float(mom_cfg.get("sell_premium_charge_pct", 0.0)), 0.0023)
        self.assertAlmostEqual(float(exec_root.get("gst_pct", 0.0)), 0.18)
        self.assertAlmostEqual(float(mom_cfg.get("gst_pct", 0.0)), 0.18)

        # (20 + 20 + 0.0023 * (100 * 100)) * 1.18 = (40 + 23) * 1.18 = 74.34
        self.assertAlmostEqual(calculate_round_trip_charges(sell_price=100.0, quantity=100), 74.34, places=2)
        # Open leg = 20 * 1.18 = 23.60
        self.assertAlmostEqual(calculate_entry_charges(), 23.60, places=2)
        self.assertEqual(DEFAULT_BROKERAGE_PER_ORDER, 20.0)
        self.assertAlmostEqual(DEFAULT_SELL_PREMIUM_CHARGE_PCT, 0.0023)
        self.assertAlmostEqual(DEFAULT_GST_PCT, 0.18)

    def test_base_track_and_factory_compute_charges_and_net_pnl(self):
        ctx = _DummyCtx(mode="paper")
        tracks = create_tracks(ctx, track_filter=["fast_momentum_ATM"])
        track = tracks["fast_momentum_ATM"]
        self.assertIsInstance(track, FastMomentumTrack)
        self.assertEqual(track.brokerage_per_order, 20.0)
        self.assertAlmostEqual(track.sell_premium_charge_pct, 0.0023)
        self.assertAlmostEqual(track.gst_pct, 0.18)

        opp = ActionableOpportunity(
            opp_id="OPP_CHG_1",
            alert_id="ALT_CHG_1",
            strategy_id="momentum",
            symbol="RELIANCE",
            direction="BULL",
            archetype="FLAG_BULL_BREAKOUT",
            trigger_price=2500.0,
            rvol=3.0,
            clv=0.9,
            atr=25.0,
            timestamp=1700000000.0,
            strikes={
                "ATM": {
                    "token": "NSE_FO|RELCE",
                    "strike": 2500.0,
                    "option_type": "CE",
                    "ltp": 50.0,
                    "bid": 49.5,
                    "ask": 50.0,
                    "lot_size": 250,
                }
            },
        )
        track.on_opportunity(opp)
        self.assertEqual(len(track.active_trades), 1)
        trade = next(iter(track.active_trades.values()))
        self.assertAlmostEqual(trade.metadata["entry_charges"], 23.60, places=2)

        # Exit at bid=60.0 on qty=250 -> sell turnover=15000
        # Charges = (40 + 0.0023 * 15000) * 1.18 = (40 + 34.50) * 1.18 = 74.50 * 1.18 = 87.91
        # Gross = (60 - 50) * 250 = 2500.0 -> Net = 2500.0 - 87.91 = 2412.09
        track.exit_trade(trade, exit_price=60.0, reason="TARGET_HIT", ts=1700000100.0)
        self.assertEqual(trade.realized_pnl, 2500.0)
        self.assertAlmostEqual(trade.metadata["brokerage"], 87.91, places=2)
        self.assertAlmostEqual(trade.metadata["net_pnl"], 2412.09, places=2)

    def test_web_services_resolve_missing_charges_from_new_formula(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            jdir = os.path.join(tmpdir, "2026-11-29", "journal")
            os.makedirs(jdir, exist_ok=True)
            jpath = os.path.join(jdir, "journal_paper_fast_momentum_ATM.jsonl")
            # Closed trade without metadata.brokerage + open trade without metadata.brokerage
            closed_rec = {
                "event": "TRADE_EXIT",
                "mode": "paper",
                "data": {
                    "trade_id": "T_C1",
                    "mode": "paper",
                    "track": "fast_momentum_ATM",
                    "symbol": "TCS",
                    "token": "NSE_FO|TCSCE",
                    "quantity": 100,
                    "entry_price": 80.0,
                    "exit_price": 100.0,
                    "entry_time": 1795060800.0,
                    "exit_time": 1795060900.0,
                    "status": "CLOSED",
                    "realized_pnl": 2000.0,
                    "metadata": {},
                },
            }
            open_rec = {
                "event": "TRADE_FILLED",
                "mode": "paper",
                "data": {
                    "trade_id": "T_O1",
                    "mode": "paper",
                    "track": "fast_momentum_ATM",
                    "symbol": "INFY",
                    "token": "NSE_FO|INFYCE",
                    "quantity": 100,
                    "entry_price": 50.0,
                    "entry_time": 1795061000.0,
                    "current_bid": 55.0,
                    "status": "OPEN",
                    "metadata": {},
                },
            }
            with open(jpath, "w", encoding="utf-8") as f:
                f.write(json.dumps(closed_rec) + "\n")
                f.write(json.dumps(open_rec) + "\n")

            self.assertAlmostEqual(resolve_trade_charges(closed_rec["data"]), 74.34, places=2)
            self.assertAlmostEqual(resolve_open_trade_charges(open_rec["data"]), 23.60, places=2)

            live_svc = LiveService(recordings_dir=tmpdir)
            live_svc._cache_date = "2026-11-29"
            live_svc.lvc["NSE_FO|INFYCE"] = {"bid": 55.0, "timestamp": time.time()}
            stats = live_svc._compute_track_stats(
                "paper",
                "fast_momentum_ATM",
                [closed_rec["data"], open_rec["data"]],
            )
            # Closed charge 74.34 + Open entry charge 23.60 = 97.94
            self.assertAlmostEqual(stats["brokerage"], 97.94, places=2)
            # Net = (2000 + 500 MTM) - 97.94 = 2402.06
            self.assertAlmostEqual(stats["net_pnl"], 2402.06, places=2)

            hist_svc = HistoricalService(recordings_dir=tmpdir)
            h_stats = hist_svc._compute_historical_track_stats(
                "paper",
                "fast_momentum_ATM",
                [closed_rec["data"]],
            )
            self.assertAlmostEqual(h_stats["brokerage"], 74.34, places=2)
            self.assertAlmostEqual(h_stats["net_pnl"], 1925.66, places=2)


if __name__ == "__main__":
    unittest.main()
