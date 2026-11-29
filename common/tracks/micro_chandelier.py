"""
Track 4: Micro-Chandelier Track.
Low Risk / Low Reward: High-frequency profit locking on ITM1 / ATM contracts.
Targets +10%, SL -5%, micro-trailing locks every +2% gain, 300s stagnation timeout.
"""
from typing import Any, Dict, Optional
from common.interfaces import ExecutionContext, TradeState
from common.tracks.base_track import BaseTrack
from core.common.ipc_schemas import ActionableOpportunity


class MicroChandelierTrack(BaseTrack):
    def __init__(
        self,
        context: ExecutionContext,
        target_pct: float = 0.10,              # +10% Target
        sl_pct: float = 0.05,                  # -5% Stop Loss
        stagnation_timeout_sec: float = 300.0, # 5-minute stagnation timeout
        trailing_step_pct: float = 0.02,       # +2% micro-ratchet step for uncapped runner extension
        track_name: Optional[str] = None,
        preferred_mode: Optional[str] = "ITM1",
        parent_track: Optional[str] = None,
        **kwargs,
    ):
        name = track_name or (f"micro_chandelier_{preferred_mode}" if preferred_mode else "micro_chandelier")
        super().__init__(
            track_name=name,
            context=context,
            target_pct=target_pct,
            sl_pct=sl_pct,
            breakeven_trigger_pct=0.03,
            preferred_mode=preferred_mode,
            parent_track=parent_track,
            **kwargs,
        )
        self.stagnation_timeout_sec = float(stagnation_timeout_sec)
        step_pct = float(trailing_step_pct if trailing_step_pct is not None else 0.02)
        if step_pct > 1.0:
            step_pct /= 100.0
        self.trailing_step_pct = step_pct

    def select_strike(self, opp: ActionableOpportunity) -> Optional[Dict[str, Any]]:
        return opp.strikes.get("ITM1") or opp.strikes.get("ITM") or opp.strikes.get("ATM")

    def evaluate_exit_rules(
        self, trade: TradeState, ltp: float, bid: float, ask: float, ts: float
    ) -> Optional[str]:
        elapsed = ts - trade.entry_time
        trade.highest_price = max(trade.highest_price, bid)
        profit_pct = (bid - trade.entry_price) / trade.entry_price if trade.entry_price > 0 else 0.0
        peak_pct = (trade.highest_price - trade.entry_price) / trade.entry_price if trade.entry_price > 0 else 0.0

        # 1. Target Hit (+10%, when enabled)
        if trade.target_price and trade.target_price > 0.0 and bid >= trade.target_price:
            return "TARGET_HIT"

        # 2. Stop Loss Hit
        if bid <= trade.stop_loss:
            return "SL_HIT"

        # 3. Micro-Trailing Ratchets (scaled by option convexity factor)
        if self.disable_target and trade.entry_price > 0:
            eff_be_trig = self._scaled_pct(trade, 0.03)
            eff_step = self._scaled_pct(trade, self.trailing_step_pct)
            eff_lock_offset = self._scaled_pct(trade, 0.01)
            if peak_pct >= eff_be_trig - 1e-6:
                trade.stop_loss = max(trade.stop_loss, trade.entry_price)
                trade.ratchet_level = max(trade.ratchet_level, 1)
                if eff_step > 0.0:
                    steps = int((peak_pct - eff_be_trig + 1e-9) / eff_step)
                    if steps > 0:
                        lock_pct = eff_lock_offset + (steps * eff_step)
                        sl_price = round(trade.entry_price * (1.0 + lock_pct), 2)
                        trade.stop_loss = max(trade.stop_loss, sl_price)
                        trade.ratchet_level = max(trade.ratchet_level, steps + 1)
        else:
            for lvl, trig_pct, lock_pct in (
                (4, 0.09, 0.07),
                (3, 0.07, 0.05),
                (2, 0.05, 0.03),
                (1, 0.03, 0.0),
            ):
                if profit_pct >= self._scaled_pct(trade, trig_pct) - 1e-6 and trade.ratchet_level < lvl:
                    sl_price = (
                        round(trade.entry_price * (1.0 + self._scaled_pct(trade, lock_pct)), 2)
                        if lock_pct > 0.0
                        else trade.entry_price
                    )
                    trade.stop_loss = max(trade.stop_loss, sl_price)
                    trade.ratchet_level = lvl
                    break

        # 4. Stagnation Timeout (5 min and profit < scaled +2%)
        if elapsed >= self.stagnation_timeout_sec and profit_pct < self._scaled_pct(trade, 0.02):
            return "STAGNATION_TIMEOUT"

        return None
