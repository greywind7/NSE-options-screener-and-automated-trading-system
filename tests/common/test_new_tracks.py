"""
Unit Tests for Spec 2.0 Multi-Regime Execution Tracks (8 New Tracks)
and Track Profile Configuration Presets (v1, v2, default).
"""
from datetime import datetime
import unittest

from common.interfaces import ExecutionContext
from common.tracks.factory import (
    create_tracks,
    get_enabled_track_names,
    load_track_profile,
)
from common.tracks.structural_convexity import StructuralConvexityTrack
from common.tracks.opening_thrust_convex import OpeningThrustConvexityTrack
from common.tracks.delta_scalp import DeltaScalpTrack
from common.tracks.micro_chandelier import MicroChandelierTrack
from common.tracks.gamma_runner import GammaRunnerTrack
from common.tracks.volatility_expansion import VolatilityExpansionTrack
from common.tracks.volatility_expansion_ratchet import VolatilityExpansionRatchetTrack
from common.tracks.adaptive_regime import AdaptiveRegimeTrack
from common.tracks.adaptive_regime_ratchet import AdaptiveRegimeRatchetTrack
from common.tracks.trend_pullback_v2 import TrendPullbackV2Track
from core.common.ipc_schemas import ActionableOpportunity, OrderRequest
from core.common.time_utils import IST


class DummyExecutionContext(ExecutionContext):
    def __init__(self, mode: str = "paper"):
        self._mode = mode
        self.submitted_orders = []
        self.journal_events = []
        self.subscribed_quotes = []
        self._frozen = False

    @property
    def mode(self) -> str:
        return self._mode

    def is_frozen(self) -> bool:
        return self._frozen

    def submit_order(self, request: OrderRequest) -> None:
        self.submitted_orders.append(request)

    def cancel_order(self, order_id: str) -> None:
        pass

    def record_trade_event(self, event_type: str, data: dict) -> None:
        self.journal_events.append((event_type, data))

    def subscribe_quotes(self, tokens: list) -> None:
        self.subscribed_quotes.extend(tokens)


def _make_dummy_opp(
    symbol="INFY",
    direction="BULL",
    trigger_price=1500.0,
    timestamp=1000.0,
    flag_low=1490.0,
    flag_high=1510.0,
):
    return ActionableOpportunity(
        opp_id="OPP_TEST_1",
        alert_id="ALT_TEST_1",
        symbol=symbol,
        direction=direction,
        archetype="FLAG_BULL_BREAKOUT",
        trigger_price=trigger_price,
        timestamp=timestamp,
        flag_high=flag_high,
        flag_low=flag_low,
        pole_high=1510.0,
        pole_low=1485.0,
        strikes={
            "ATM": {"token": "INFY_ATM", "strike": 1500.0, "ask": 20.0, "bid": 19.8, "lot_size": 300},
            "ITM1": {"token": "INFY_ITM1", "strike": 1480.0, "ask": 35.0, "bid": 34.6, "lot_size": 300},
            "ITM2": {"token": "INFY_ITM2", "strike": 1460.0, "ask": 50.0, "bid": 49.5, "lot_size": 300},
            "OTM1": {"token": "INFY_OTM1", "strike": 1520.0, "ask": 12.0, "bid": 11.8, "lot_size": 300},
            "OTM2": {"token": "INFY_OTM2", "strike": 1540.0, "ask": 6.0, "bid": 5.8, "lot_size": 300},
        },
    )


class TestNewExecutionTracks(unittest.TestCase):
    def setUp(self):
        self.context = DummyExecutionContext()

    def test_structural_convexity_exit_rules(self):
        track = StructuralConvexityTrack(context=self.context)
        opp = _make_dummy_opp(direction="BULL", trigger_price=1500.0, flag_low=1490.0)
        trade = track.on_opportunity(opp)
        self.assertIsNotNone(trade)
        self.assertEqual(trade.entry_price, 20.0)

        # 1. Structural Invalidation: Underlying LTP drops to or below flag_low (1490.0)
        trade.metadata["underlying_ltp"] = 1489.5
        reason = track.evaluate_exit_rules(trade, ltp=18.5, bid=18.4, ask=18.5, ts=1010.0)
        self.assertEqual(reason, "STRUCTURAL_INVALIDATION")

        # Reset underlying LTP to safe value above flag_low
        trade.metadata["underlying_ltp"] = 1505.0

        # 2. Stage 1: Breakeven Free-Roll at +8% gain (bid = 21.60)
        track.on_tick("INFY_ATM", ltp=21.6, bid=21.6, ask=21.7, ts=1020.0)
        self.assertEqual(trade.ratchet_level, 1)
        self.assertAlmostEqual(trade.stop_loss, 20.10, places=2)  # Entry + 0.5% buffer

        # 3. Stage 2: 50% Profit Trail at +20% gain (bid = 24.0, peak profit 20%)
        track.on_tick("INFY_ATM", ltp=24.0, bid=24.0, ask=24.1, ts=1030.0)
        self.assertEqual(trade.ratchet_level, 2)
        # 50% of 20% = +10% lock -> SL should be 20.0 * 1.10 = 22.0
        self.assertAlmostEqual(trade.stop_loss, 22.0, places=2)

        # 4. Hard emergency stop loss (-12% = 17.60)
        reason_sl = track.evaluate_exit_rules(trade, ltp=15.0, bid=17.5, ask=17.6, ts=1040.0)
        self.assertEqual(reason_sl, "EMERGENCY_SL_HIT")

    def test_opening_thrust_convex_window_and_cutoff(self):
        track = OpeningThrustConvexityTrack(context=self.context)

        # Morning timestamp: 09:30 IST on a normal date
        dt_valid = datetime(2026, 11, 20, 9, 30, 0, tzinfo=IST)
        opp_valid = _make_dummy_opp(timestamp=dt_valid.timestamp())
        trade = track.on_opportunity(opp_valid)
        self.assertIsNotNone(trade)

        # Afternoon timestamp: 11:30 IST (must be rejected)
        dt_invalid = datetime(2026, 11, 20, 11, 30, 0, tzinfo=IST)
        opp_invalid = _make_dummy_opp(timestamp=dt_invalid.timestamp())
        rejected = track.on_opportunity(opp_invalid)
        self.assertIsNone(rejected)

        # Cutoff exit at 10:45 IST
        dt_cutoff = datetime(2026, 11, 20, 10, 46, 0, tzinfo=IST)
        reason = track.evaluate_exit_rules(trade, ltp=20.0, bid=20.0, ask=20.1, ts=dt_cutoff.timestamp())
        self.assertEqual(reason, "MORNING_SESSION_CUTOFF")

    def test_delta_scalp_itm2_and_timeout(self):
        track = DeltaScalpTrack(context=self.context)
        opp = _make_dummy_opp()
        trade = track.on_opportunity(opp)
        self.assertIsNotNone(trade)
        # Deep ITM2 contract selected (ask = 50.0)
        self.assertEqual(trade.token, "INFY_ITM2")
        self.assertEqual(trade.entry_price, 50.0)
        # Target: +7% = 53.50, SL: -4% = 48.00
        self.assertAlmostEqual(trade.target_price, 53.50, places=2)
        self.assertAlmostEqual(trade.stop_loss, 48.00, places=2)

        # Velocity timeout after 180s if profit < +2%
        reason_timeout = track.evaluate_exit_rules(trade, ltp=50.2, bid=50.2, ask=50.3, ts=trade.entry_time + 185.0)
        self.assertEqual(reason_timeout, "VELOCITY_TIMEOUT")

    def test_micro_chandelier_ratchets(self):
        track = MicroChandelierTrack(context=self.context)
        opp = _make_dummy_opp()
        trade = track.on_opportunity(opp)
        self.assertIsNotNone(trade)
        # ITM1 selected (ask = 35.0)
        self.assertEqual(trade.token, "INFY_ITM1")
        self.assertEqual(trade.entry_price, 35.0)

        # +3% profit -> Ratchet 1 (Breakeven 35.0)
        track.on_tick("INFY_ITM1", ltp=36.1, bid=36.1, ask=36.2, ts=trade.entry_time + 10.0)
        self.assertEqual(trade.ratchet_level, 1)
        self.assertEqual(trade.stop_loss, 35.0)

        # +5% profit -> Ratchet 2 (+3% lock = 36.05)
        track.on_tick("INFY_ITM1", ltp=36.8, bid=36.8, ask=36.9, ts=trade.entry_time + 20.0)
        self.assertEqual(trade.ratchet_level, 2)
        self.assertAlmostEqual(trade.stop_loss, 36.05, places=2)

    def test_gamma_runner_otm2_ratchets(self):
        track = GammaRunnerTrack(context=self.context)
        opp = _make_dummy_opp()
        trade = track.on_opportunity(opp)
        self.assertIsNotNone(trade)
        # OTM2 selected (ask = 6.0)
        self.assertEqual(trade.token, "INFY_OTM2")
        self.assertEqual(trade.entry_price, 6.0)
        self.assertAlmostEqual(trade.target_price, 10.50, places=2)  # +75%
        self.assertAlmostEqual(trade.stop_loss, 5.10, places=2)      # -15%

        # +25% profit (bid = 7.50) -> Level 1 Breakeven
        track.on_tick("INFY_OTM2", ltp=7.55, bid=7.55, ask=7.60, ts=trade.entry_time + 50.0)
        self.assertEqual(trade.ratchet_level, 1)
        self.assertAlmostEqual(trade.stop_loss, 6.06, places=2)

        # +50% profit (bid = 9.0) -> Level 2 (+25% lock = 7.50)
        track.on_tick("INFY_OTM2", ltp=9.05, bid=9.05, ask=9.10, ts=trade.entry_time + 100.0)
        self.assertEqual(trade.ratchet_level, 2)
        self.assertAlmostEqual(trade.stop_loss, 7.50, places=2)

    def test_volatility_expansion_deceleration(self):
        track = VolatilityExpansionTrack(context=self.context)
        opp = _make_dummy_opp()
        trade = track.on_opportunity(opp)
        self.assertIsNotNone(trade)

        # 5-minute timeout with < 3% gain
        reason = track.evaluate_exit_rules(trade, ltp=20.2, bid=20.2, ask=20.3, ts=trade.entry_time + 305.0)
        self.assertEqual(reason, "DECELERATION_TIMEOUT")

    def test_adaptive_regime_phases(self):
        track = AdaptiveRegimeTrack(context=self.context)

        # Morning phase (09:45 IST) -> ATM selected
        dt_am = datetime(2026, 11, 20, 9, 45, 0, tzinfo=IST)
        opp_am = _make_dummy_opp(timestamp=dt_am.timestamp())
        trade_am = track.on_opportunity(opp_am)
        self.assertIsNotNone(trade_am)
        self.assertEqual(trade_am.token, "INFY_ATM")
        self.assertEqual(trade_am.metadata.get("regime_phase"), "MORNING")

        # Midday phase (11:30 IST) -> ITM1 selected for chop defense
        dt_mid = datetime(2026, 11, 20, 11, 30, 0, tzinfo=IST)
        opp_mid = _make_dummy_opp(timestamp=dt_mid.timestamp())
        trade_mid = track.on_opportunity(opp_mid)
        self.assertIsNotNone(trade_mid)
        self.assertEqual(trade_mid.token, "INFY_ITM1")
        self.assertEqual(trade_mid.metadata.get("regime_phase"), "MIDDAY")

    def test_trend_pullback_v2_spread_calibration(self):
        track = TrendPullbackV2Track(context=self.context)
        opp = _make_dummy_opp()
        trade = track.on_opportunity(opp)
        self.assertIsNotNone(trade)
        # Initial SL dynamically calibrated against spread (ask 35.0, bid 34.6 -> spread ~1.14%)
        # SL pct >= 0.06
        self.assertGreaterEqual(track.sl_pct, 0.06)

    def test_track_profile_presets_and_factory(self):
        # 1. v1 profile (fixed_target and composite_shared retired from active defaults)
        v1_names = get_enabled_track_names(track_profile="v1")
        self.assertIn("fast_momentum_ATM", v1_names)
        self.assertIn("trend_pullback_ATM", v1_names)
        self.assertIn("trend_pullback_runner_ATM", v1_names)
        self.assertNotIn("fixed_target_ATM", v1_names)
        self.assertNotIn("composite_shared_ITM", v1_names)
        self.assertNotIn("structural_convexity_ATM", v1_names)

        # 2. v2 profile (gamma_runner_OTM2, delta_scalp_ITM2, composite_shared retired; runners added)
        v2_names = get_enabled_track_names(track_profile="v2")
        self.assertIn("structural_convexity_ATM", v2_names)
        self.assertIn("structural_convexity_runner_ATM", v2_names)
        self.assertIn("opening_thrust_convex_ATM", v2_names)
        self.assertIn("opening_thrust_convex_runner_ATM", v2_names)
        self.assertIn("micro_chandelier_ITM1", v2_names)
        self.assertIn("micro_chandelier_runner_ITM1", v2_names)
        self.assertNotIn("gamma_runner_OTM2", v2_names)
        self.assertNotIn("delta_scalp_ITM2", v2_names)
        self.assertNotIn("composite_shared_OTM", v2_names)
        self.assertIn("volatility_expansion_ATM", v2_names)
        self.assertIn("volatility_expansion_ratchet_ATM", v2_names)
        self.assertIn("volatility_expansion_ratchet_runner_ATM", v2_names)
        self.assertIn("adaptive_regime_ATM", v2_names)
        self.assertIn("adaptive_regime_ratchet_ATM", v2_names)
        self.assertIn("adaptive_regime_ratchet_runner_ATM", v2_names)
        self.assertIn("trend_pullback_v2_ITM1", v2_names)
        self.assertIn("trend_pullback_v2_runner_ITM1", v2_names)
        self.assertNotIn("fast_momentum_ATM", v2_names)

        # 3. default profile (v1 + v2 runners enabled; retired tracks excluded from default run set)
        def_names = get_enabled_track_names(track_profile="default")
        self.assertIn("fast_momentum_ATM", def_names)
        self.assertIn("trend_pullback_runner_ATM", def_names)
        self.assertIn("micro_chandelier_runner_ITM1", def_names)
        self.assertIn("volatility_expansion_ratchet_ATM", def_names)
        self.assertIn("adaptive_regime_ratchet_ATM", def_names)
        self.assertNotIn("gamma_runner_OTM2", def_names)
        self.assertNotIn("fixed_target_ATM", def_names)
        self.assertNotIn("delta_scalp_ITM2", def_names)
        self.assertNotIn("composite_shared_ITM", def_names)

        # Retired archetypes remain instantiable via explicit track_filter for experimentation
        exp_tracks = create_tracks(context=self.context, track_filter=["fixed_target_ATM", "delta_scalp_ITM2"])
        self.assertIn("fixed_target_ATM", exp_tracks)
        self.assertIsInstance(exp_tracks["delta_scalp_ITM2"], DeltaScalpTrack)

        # 4. Instantiate v2 tracks via create_tracks
        tracks_v2 = create_tracks(context=self.context, track_profile="v2")
        self.assertEqual(len(tracks_v2), 14)
        self.assertIsInstance(tracks_v2["structural_convexity_ATM"], StructuralConvexityTrack)
        self.assertIsInstance(tracks_v2["structural_convexity_runner_ATM"], StructuralConvexityTrack)
        self.assertIsInstance(tracks_v2["micro_chandelier_runner_ITM1"], MicroChandelierTrack)
        self.assertIsInstance(tracks_v2["volatility_expansion_ratchet_ATM"], VolatilityExpansionRatchetTrack)
        self.assertIsInstance(tracks_v2["adaptive_regime_ratchet_ATM"], AdaptiveRegimeRatchetTrack)
        self.assertTrue(tracks_v2["structural_convexity_ATM"].option_scaling_cfg.get("enabled"))
        self.assertTrue(tracks_v2["micro_chandelier_runner_ITM1"].disable_target)
        self.assertEqual(tracks_v2["micro_chandelier_runner_ITM1"].ratchet_stale_timeout_sec, 600.0)

    def test_volatility_expansion_ratchet_progression(self):
        track = VolatilityExpansionRatchetTrack(context=self.context)
        opp = _make_dummy_opp()
        trade = track.on_opportunity(opp)
        self.assertIsNotNone(trade)
        self.assertEqual(trade.token, "INFY_ATM")
        self.assertEqual(trade.entry_price, 20.0)

        # +5% gain (bid = 21.0) -> Level 1 BE + 0.5% buffer = 20.10
        track.on_tick("INFY_ATM", ltp=21.0, bid=21.0, ask=21.1, ts=trade.entry_time + 10.0)
        self.assertEqual(trade.ratchet_level, 1)
        self.assertAlmostEqual(trade.stop_loss, 20.10, places=2)

        # +10% gain (bid = 22.0) -> 2 steps above +5% (+5% lock = 21.00)
        track.on_tick("INFY_ATM", ltp=22.0, bid=22.0, ask=22.1, ts=trade.entry_time + 20.0)
        self.assertEqual(trade.ratchet_level, 3)
        self.assertAlmostEqual(trade.stop_loss, 21.00, places=2)

        # Peak +15% then pullback to +9.9% -> SL must stay locked at +10% floor (22.00) and exit on breach
        track.on_tick("INFY_ATM", ltp=23.0, bid=23.0, ask=23.1, ts=trade.entry_time + 30.0)
        self.assertEqual(trade.ratchet_level, 5)
        self.assertAlmostEqual(trade.stop_loss, 22.00, places=2)

        track.on_tick("INFY_ATM", ltp=21.95, bid=21.95, ask=22.05, ts=trade.entry_time + 40.0)
        self.assertEqual(trade.status, "CLOSED")
        self.assertEqual(trade.exit_reason, "SL_HIT")

    def test_adaptive_regime_ratchet_all_phases(self):
        track = AdaptiveRegimeRatchetTrack(context=self.context)

        # Midday phase (11:30 IST): ITM1 (entry 35.0), tighter +3% BE and +1.5% steps
        dt_mid = datetime(2026, 11, 20, 11, 30, 0, tzinfo=IST)
        trade_mid = track.on_opportunity(_make_dummy_opp(timestamp=dt_mid.timestamp()))
        self.assertIsNotNone(trade_mid)
        self.assertEqual(trade_mid.metadata.get("regime_phase"), "MIDDAY")

        # +4.6% gain (bid = 36.61) -> 1 step above +3% -> locks +1.5% (35.52)
        track.on_tick("INFY_ITM1", ltp=36.61, bid=36.61, ask=36.70, ts=trade_mid.entry_time + 60.0)
        self.assertGreaterEqual(trade_mid.ratchet_level, 2)
        self.assertGreaterEqual(trade_mid.stop_loss, 35.50)

        # Afternoon phase (14:00 IST): ATM (entry 20.0), combines stepped trail + 50% peak trail
        dt_pm = datetime(2026, 11, 20, 14, 0, 0, tzinfo=IST)
        trade_pm = track.on_opportunity(_make_dummy_opp(timestamp=dt_pm.timestamp()))
        self.assertIsNotNone(trade_pm)
        self.assertEqual(trade_pm.metadata.get("regime_phase"), "AFTERNOON")

        track.on_tick("INFY_ATM", ltp=21.5, bid=21.5, ask=21.6, ts=trade_pm.entry_time + 20.0)  # +7.5%
        self.assertGreaterEqual(trade_pm.ratchet_level, 2)
        self.assertAlmostEqual(trade_pm.stop_loss, 20.50, places=2)  # +2.5% locked

        track.on_tick("INFY_ATM", ltp=24.0, bid=24.0, ask=24.1, ts=trade_pm.entry_time + 40.0)  # +20%
        # Stepped trail locks +15% (23.00), exceeding 50% trail (+10% / 22.00)
        self.assertAlmostEqual(trade_pm.stop_loss, 23.00, places=2)

    def test_option_convexity_scaling_and_spread_sl_floor(self):
        # Expensive ITM2 option (ask = 50 on 1500 spot -> prem_pct = 3.33%, scale = 0.015 / 0.03333 = 0.45)
        tracks_v1 = create_tracks(context=self.context, track_filter=["fixed_target_ATM"])
        tr_obj = tracks_v1["fixed_target_ATM"]
        # High-premium quote (ask = 45.0 -> 3.0% on 1500 spot -> scale = 0.50)
        opp_hi = _make_dummy_opp(trigger_price=1500.0)
        opp_hi.strikes["ATM"] = {"token": "INFY_ATM", "strike": 1500.0, "ask": 45.0, "bid": 44.5, "lot_size": 300}
        trade = tr_obj.on_opportunity(opp_hi)
        self.assertIsNotNone(trade)
        # target scaled by 0.50: 0.15 * 0.50 = 0.075
        self.assertAlmostEqual(trade.metadata["target_pct"], 0.075, places=4)
        self.assertAlmostEqual(trade.target_price, 45.0 * 1.075, places=4)
        # Wide-spread quote triggers 2.5x spread SL floor (>= 6.25% for 2.5% spread)
        opp_sp = _make_dummy_opp(trigger_price=1500.0)
        opp_sp.strikes["ATM"] = {"token": "INFY_ATM", "strike": 1500.0, "ask": 20.0, "bid": 19.5, "lot_size": 300}
        trade_sp = tr_obj.on_opportunity(opp_sp)
        self.assertIsNotNone(trade_sp)
        self.assertAlmostEqual(trade_sp.metadata["sl_pct"], 0.0625, places=4)

    def test_convexity_scaling_propagates_to_breakeven_steps_and_tiered_ratchets(self):
        # Expensive post-expiry quote: ask = 45.0 on 1500 spot -> prem_pct = 3.0% -> scale = 0.015 / 0.03 = 0.50
        def _high_prem_opp():
            opp = _make_dummy_opp(trigger_price=1500.0)
            for k in ("ATM", "ITM1", "ITM", "ITM2"):
                opp.strikes[k] = {"token": f"INFY_{k}", "strike": 1500.0, "ask": 45.0, "bid": 44.5, "lot_size": 300}
            return opp

        # 1. TrendPullbackV2: target 25%->12.5%, BE 4%->2%, trailing activates above 2%+0.5%=2.5%
        tp2 = create_tracks(context=self.context, track_filter=["trend_pullback_v2_ITM1"])["trend_pullback_v2_ITM1"]
        t_tp2 = tp2.on_opportunity(_high_prem_opp())
        self.assertIsNotNone(t_tp2)
        self.assertAlmostEqual(t_tp2.metadata["convexity_scale"], 0.50, places=4)
        self.assertAlmostEqual(t_tp2.metadata["breakeven_trigger_pct"], 0.02, places=4)
        # At +2.1% (45.95): scaled BE triggers cleanly before old 4% unscaled threshold
        tp2.on_tick("INFY_ITM1", ltp=45.95, bid=45.95, ask=46.05, ts=t_tp2.entry_time + 10.0)
        self.assertEqual(t_tp2.ratchet_level, 1)
        self.assertEqual(t_tp2.stop_loss, 45.0)
        # At +6.0% (47.70): excess over 2% is 4% > 0.5% activation -> locks 0.80 * 4% = +3.2% (46.44)
        tp2.on_tick("INFY_ITM1", ltp=47.70, bid=47.70, ask=47.80, ts=t_tp2.entry_time + 20.0)
        self.assertEqual(t_tp2.ratchet_level, 2)
        self.assertAlmostEqual(t_tp2.stop_loss, 46.44, places=2)

        # 2. VolatilityExpansionRatchet: target 25%->12.5%, BE 5%->2.5%, step 2.5%->1.25%
        ver = create_tracks(context=self.context, track_filter=["volatility_expansion_ratchet_ATM"])["volatility_expansion_ratchet_ATM"]
        t_ver = ver.on_opportunity(_high_prem_opp())
        self.assertIsNotNone(t_ver)
        # At +3.75% (46.69): 1 scaled step above 2.5% -> locks +1.25% (45.56)
        ver.on_tick("INFY_ATM", ltp=46.69, bid=46.69, ask=46.79, ts=t_ver.entry_time + 15.0)
        self.assertEqual(t_ver.ratchet_level, 2)
        self.assertAlmostEqual(t_ver.stop_loss, 45.56, places=2)

        # 3. FixedTarget: target 15%->7.5%, Tier 1 BE 8%->4.0% triggers inside scaled target
        ft = create_tracks(context=self.context, track_filter=["fixed_target_ATM"])["fixed_target_ATM"]
        t_ft = ft.on_opportunity(_high_prem_opp())
        self.assertIsNotNone(t_ft)
        # At +4.1% (46.85): scaled 4% BE locks entry 45.0
        ft.on_tick("INFY_ATM", ltp=46.85, bid=46.85, ask=46.95, ts=t_ft.entry_time + 10.0)
        self.assertEqual(t_ft.ratchet_level, 1)
        self.assertEqual(t_ft.stop_loss, 45.0)

        # 4. FastMomentum: decay starts from scaled target (7.5%) and decays by 0.5%/min
        fm = create_tracks(context=self.context, track_filter=["fast_momentum_ATM"])["fast_momentum_ATM"]
        t_fm = fm.on_opportunity(_high_prem_opp())
        self.assertIsNotNone(t_fm)
        orig_target = t_fm.target_price
        fm.on_tick("INFY_ATM", ltp=45.5, bid=45.5, ask=45.6, ts=t_fm.entry_time + fm.target_decay_sec + 120.0)
        self.assertLess(t_fm.target_price, orig_target)
        # 2 extra minutes at 0.5%/min -> 7.5% - 1.0% = +6.5% (47.925)
        self.assertAlmostEqual(t_fm.target_price, 45.0 * 1.065, places=3)

    def test_all_runner_tracks_disable_target_and_survive_large_spikes(self):
        """All 7 ratcheting runner variants have uncapped targets (target_price=0) and survive large gains."""
        runner_names = [
            "trend_pullback_runner_ATM",
            "structural_convexity_runner_ATM",
            "opening_thrust_convex_runner_ATM",
            "micro_chandelier_runner_ITM1",
            "volatility_expansion_ratchet_runner_ATM",
            "adaptive_regime_ratchet_runner_ATM",
            "trend_pullback_v2_runner_ITM1",
        ]
        tracks = create_tracks(context=self.context, track_filter=runner_names)
        self.assertEqual(set(tracks.keys()), set(runner_names))

        dt_open = datetime(2026, 11, 20, 9, 30, 0, tzinfo=IST)
        for name, track in tracks.items():
            self.assertTrue(track.disable_target, f"{name} must set disable_target=True")
            self.assertEqual(track.ratchet_stale_timeout_sec, 600.0, f"{name} must use 600s ratchet stale timer")
            opp = _make_dummy_opp(timestamp=dt_open.timestamp(), symbol=f"SYM_{name}")
            trade = track.on_opportunity(opp)
            self.assertIsNotNone(trade, f"{name} failed to enter trade")
            self.assertEqual(trade.target_price, 0.0, f"{name} should have uncapped target_price == 0.0")

            # Push bid up +120%: runner must ratchet SL upward and NEVER exit on TARGET_HIT
            spike_px = trade.entry_price * 2.20
            track.on_tick(trade.token, ltp=spike_px, bid=spike_px, ask=spike_px + 0.1, ts=trade.entry_time + 30.0)
            self.assertEqual(trade.status, "OPEN", f"{name} exited early on +{120}% spike: {trade.exit_reason}")
            self.assertGreater(trade.stop_loss, trade.entry_price, f"{name} failed to ratchet SL on +120% move")

    def test_micro_chandelier_runner_continuous_ratchet_and_optscaler(self):
        """MicroChandelierRunner ratchets continuously above +9% and scales all steps via optscaler."""
        mc_runner = create_tracks(context=self.context, track_filter=["micro_chandelier_runner_ITM1"])["micro_chandelier_runner_ITM1"]
        # High premium (ITM1=60.0 -> scale = 20/60 = 0.3333 -> clamped at min_scale=0.50)
        high_opp = ActionableOpportunity(
            opp_id="OPP_HIGH_PREM",
            alert_id="ALT_HIGH_PREM",
            symbol="INFY",
            direction="BULL",
            archetype="FLAG_BULL_BREAKOUT",
            trigger_price=1500.0,
            timestamp=datetime(2026, 11, 20, 10, 0, 0, tzinfo=IST).timestamp(),
            flag_high=1510.0,
            flag_low=1490.0,
            pole_high=1510.0,
            pole_low=1485.0,
            strikes={
                "ITM1": {"token": "INFY_ITM1", "strike": 1480.0, "ask": 60.0, "bid": 59.9, "lot_size": 300},
            },
        )
        trade = mc_runner.on_opportunity(high_opp)
        self.assertIsNotNone(trade)
        self.assertEqual(trade.target_price, 0.0)
        scale = mc_runner.option_scaling_cfg["min_scale"]       # 0.45 (clamped from 20/60=0.333)
        sl_scale = mc_runner.option_scaling_cfg["sl_min_scale"] # 0.75
        # Initial SL scaled by sl_min_scale (0.05 * 0.75 = 3.75% > 3.5% floor -> 57.75)
        self.assertAlmostEqual(trade.stop_loss, 60.0 * (1.0 - max(0.035, mc_runner.sl_pct * sl_scale)), places=2)

        # Level 1 BE trigger scaled: 3.0% * 0.45 = +1.35% (60.81) -> moves SL to entry 60.0
        mc_runner.on_tick("INFY_ITM1", ltp=60.95, bid=60.95, ask=61.05, ts=trade.entry_time + 15.0)
        self.assertEqual(trade.ratchet_level, 1)
        self.assertAlmostEqual(trade.stop_loss, 60.0, places=2)

        # +6.6% (63.96) crosses scaled +13.0% (5.85%) threshold -> continuous ratchet Level 6 (+11% * 0.45 = +4.95% -> 62.97)
        mc_runner.on_tick("INFY_ITM1", ltp=63.96, bid=63.96, ask=64.06, ts=trade.entry_time + 45.0)
        self.assertEqual(trade.ratchet_level, 6)
        self.assertAlmostEqual(trade.stop_loss, 60.0 * (1.0 + 0.11 * scale), places=2)
        self.assertEqual(trade.status, "OPEN")

    def test_runner_600s_stale_ratchet_timer_reset_and_exit(self):
        """600s since last ratchet timer resets on upward ratchet and exits cleanly on tick or heartbeat."""
        tracks = create_tracks(
            context=self.context,
            track_filter=["trend_pullback_runner_ATM", "micro_chandelier_runner_ITM1"],
        )

        # 1. Tick-driven reset + stale exit after last upward ratchet (trend_pullback_runner_ATM)
        tp_runner = tracks["trend_pullback_runner_ATM"]
        trade1 = tp_runner.on_opportunity(_make_dummy_opp(symbol="TCS"))
        self.assertEqual(trade1.metadata["last_ratchet_ts"], trade1.entry_time)

        # At t=+400s, +5% gain (21.00) ratchets SL upward and resets timer to +400s
        tp_runner.on_tick(trade1.token, ltp=21.0, bid=21.0, ask=21.1, ts=trade1.entry_time + 400.0)
        self.assertGreaterEqual(trade1.ratchet_level, 1)
        self.assertAlmostEqual(trade1.metadata["last_ratchet_ts"], trade1.entry_time + 400.0)

        # At t=+700s (>600s total elapsed, only 300s since last ratchet), trade stays OPEN!
        tp_runner.on_tick(trade1.token, ltp=20.8, bid=20.8, ask=20.9, ts=trade1.entry_time + 700.0)
        self.assertEqual(trade1.status, "OPEN")

        # At t=+1000s (600s since last ratchet at +400s), exits via RATCHET_STALE_TIMEOUT
        tp_runner.on_tick(trade1.token, ltp=20.8, bid=20.8, ask=20.9, ts=trade1.entry_time + 1000.0)
        self.assertEqual(trade1.status, "CLOSED")
        self.assertEqual(trade1.exit_reason, "RATCHET_STALE_TIMEOUT")

        # 2. Heartbeat-driven exit after 600s without ticks (micro_chandelier_runner_ITM1)
        mc_runner = tracks["micro_chandelier_runner_ITM1"]
        trade2 = mc_runner.on_opportunity(_make_dummy_opp(symbol="RELIANCE"))
        mc_runner.on_tick(trade2.token, ltp=36.10, bid=36.10, ask=36.20, ts=trade2.entry_time + 120.0)
        self.assertGreaterEqual(trade2.ratchet_level, 1)
        last_r_ts = trade2.metadata["last_ratchet_ts"]

        # 599s after last ratchet -> still open
        mc_runner.on_heartbeat(last_r_ts + 599.0)
        self.assertEqual(trade2.status, "OPEN")

        # 600s after last ratchet -> closes via RATCHET_STALE_TIMEOUT
        mc_runner.on_heartbeat(last_r_ts + 600.0)
        self.assertEqual(trade2.status, "CLOSED")
        self.assertEqual(trade2.exit_reason, "RATCHET_STALE_TIMEOUT")

    def test_runner_delayed_and_live_fill_preserves_uncapped_target(self):
        """on_order_result on delayed/live FILLED must preserve target_price=0.0 and reset last_ratchet_ts."""
        from core.common.ipc_schemas import OrderResult

        delayed_ctx = DummyExecutionContext(mode="paper_delayed")
        tracks = create_tracks(
            context=delayed_ctx,
            track_filter=["micro_chandelier_runner_ITM1", "trend_pullback_runner_ATM"],
        )
        for name, track in tracks.items():
            opp = _make_dummy_opp(symbol=f"DLY_{name}")
            trade = track.on_opportunity(opp)
            self.assertIsNotNone(trade)
            self.assertEqual(trade.target_price, 0.0)
            req = delayed_ctx.submitted_orders[-1]

            fill_ts = opp.timestamp + 25.0
            fill_px = trade.entry_ask + 1.0
            track.on_order_result(OrderResult(
                order_id=req.order_id,
                status="FILLED",
                fill_price=fill_px,
                fill_quantity=req.quantity,
                fill_timestamp=fill_ts,
            ))

            # Must remain uncapped (0.0, NEVER fill_px!) and reset ratchet timer to fill_ts
            self.assertEqual(trade.target_price, 0.0, f"{name} lost target_price=0.0 in on_order_result")
            self.assertLess(trade.stop_loss, fill_px)
            self.assertAlmostEqual(trade.metadata["last_ratchet_ts"], fill_ts)

            # Ticks at fill_px and +20% above fill_px must stay OPEN (never false TARGET_HIT)
            track.on_tick(trade.token, ltp=fill_px, bid=fill_px, ask=fill_px + 0.1, ts=fill_ts + 1.0)
            self.assertEqual(trade.status, "OPEN", f"{name} false-exited at fill_px: {trade.exit_reason}")
            track.on_tick(trade.token, ltp=fill_px * 1.2, bid=fill_px * 1.2, ask=fill_px * 1.2 + 0.1, ts=fill_ts + 10.0)
            self.assertEqual(trade.status, "OPEN", f"{name} false-exited at +20%: {trade.exit_reason}")


if __name__ == "__main__":
    unittest.main()
