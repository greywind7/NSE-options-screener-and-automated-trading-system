"""
Base Track Interface & Common Lifecycle Engine.
Enforces Invariant #2 (Strict Ask-based target and SL computations)
and provides isolated, track-specific exit rules dispatching.
"""
from abc import ABC, abstractmethod
import os
from typing import Any, Dict, List, Optional
import time

from common.interfaces import ExecutionContext, TradeState
from core.common.charges import (
    DEFAULT_BROKERAGE_PER_ORDER,
    DEFAULT_GST_PCT,
    DEFAULT_SELL_PREMIUM_CHARGE_PCT,
    calculate_entry_charges,
    calculate_round_trip_charges,
)
from core.common.ipc_schemas import ActionableOpportunity, OrderRequest, OrderResult
from core.common.symbol_utils import is_option_contract, normalize_instrument_token


def _safe_time_ns() -> int:
    fn = getattr(time, "time_ns", None)
    return int(fn()) if fn is not None else 0


def compute_convexity_scale(
    spot: float,
    ask: float,
    scaling_cfg: Optional[Dict[str, Any]],
) -> float:
    """Compute option leverage scaling factor bounded by [min_scale, max_scale]."""
    if not scaling_cfg or not scaling_cfg.get("enabled", False) or spot <= 0.0 or ask <= 0.0:
        return 1.0

    ref_prem = float(scaling_cfg.get("reference_premium_pct", 0.015))
    min_scale = float(scaling_cfg.get("min_scale", 0.45))
    max_scale = float(scaling_cfg.get("max_scale", 1.25))
    prem_pct = ask / spot
    return max(min_scale, min(max_scale, ref_prem / max(1e-6, prem_pct)))


def compute_convexity_scaled_targets(
    target_pct: float,
    sl_pct: float,
    spot: float,
    bid: float,
    ask: float,
    scaling_cfg: Optional[Dict[str, Any]],
) -> tuple:
    """Scale target/SL percentages to option leverage & spread when option_convexity_scaling is enabled."""
    if not scaling_cfg or not scaling_cfg.get("enabled", False) or spot <= 0.0 or ask <= 0.0:
        return float(target_pct), float(sl_pct)

    max_scale = float(scaling_cfg.get("max_scale", 1.25))
    sl_min_scale = float(scaling_cfg.get("sl_min_scale", 0.75))
    sl_floor_min = float(scaling_cfg.get("sl_floor_min_pct", 0.035))
    sl_floor_max = float(scaling_cfg.get("sl_floor_max_pct", 0.12))
    sl_spread_mult = float(scaling_cfg.get("sl_spread_mult", 2.5))

    scale = compute_convexity_scale(spot, ask, scaling_cfg)
    spread_pct = (ask - bid) / ask if bid > 0.0 else 0.02
    new_t = float(target_pct) * scale
    sl_floor = max(sl_floor_min, min(sl_floor_max, spread_pct * sl_spread_mult))
    sl_scaled = min(float(sl_pct) * max_scale, float(sl_pct) * max(sl_min_scale, scale))
    new_s = max(sl_floor, sl_scaled)
    return new_t, new_s


def _parse_time_to_minutes(time_val: Any, default_minutes: int) -> int:
    """Parse 'HH:MM' string or minutes int into minutes from midnight (0..1440)."""
    if time_val is None:
        return default_minutes
    if isinstance(time_val, (int, float)):
        return int(time_val)
    s = str(time_val).strip()
    if not s:
        return default_minutes
    try:
        parts = s.split(":")
        h = int(parts[0])
        m = int(parts[1]) if len(parts) > 1 else 0
        return h * 60 + m
    except (ValueError, TypeError):
        return default_minutes


class BaseTrack(ABC):
    """
    Abstract Base Execution Track.
    
    Encapsulates lifecycle, risk gates, position tracking, capital budgeting,
    and exit rule evaluation for a specific strategy archetype.
    
    Core Architectural Invariants:
    1. Capital Availability: Allocations are bound by allocated capital + realized PnL - committed capital.
    2. Strict Ask-based Entry: Targets and Stop-Losses are strictly computed off entry Ask price.
    3. Stop-Loss Solvency: At entry, market bid must strictly exceed stop-loss price.
    4. Zero Price Fabrication: All exits execute strictly at genuine prevailing bid; no LTP/entry_price fallbacks.
    5. Breakeven Ratchet: Once profit reaches breakeven_trigger_pct (default 2.5%), stop loss is moved to entry price.
    """
    def __init__(
        self,
        track_name: str,
        context: ExecutionContext,
        target_pct: float,
        sl_pct: float,
        breakeven_trigger_pct: Optional[float] = 0.025,
        max_trades: Optional[int] = None,
        preferred_mode: Optional[str] = None,
        parent_track: Optional[str] = None,
        allocated_capital: Optional[float] = None,
        entry_freeze_time: Optional[str] = None,
        eod_squareoff_time: Optional[str] = None,
        **kwargs,
    ):
        """
        Initialize base track parameters.

        Args:
            track_name: Identifier for this execution track (e.g. 'fast_momentum_ATM').
            context: Superstructure ExecutionContext providing order routing and quote subscriptions.
            target_pct: Take-profit target as a fraction of entry ask (e.g. 0.08 = 8%).
            sl_pct: Stop-loss threshold as a fraction of entry ask (e.g. 0.05 = 5%).
            breakeven_trigger_pct: Profit threshold to ratchet SL to entry price (default 0.025 = 2.5%).
            max_trades: Optional trade count cap (legacy; superseded by capital budgeting).
            preferred_mode: Preferred option strike moneyness ('ATM', 'ITM1', 'ITM2', 'OTM1', 'OTM2').
            parent_track: Name of parent composite track if nested.
            allocated_capital: Total capital earmarked for this track (default ₹250,000.00).
            entry_freeze_time: Time string 'HH:MM' (IST) after which new entries are blocked (default 15:00).
            eod_squareoff_time: Time string 'HH:MM' (IST) to force-close open positions (default 15:15).
        """
        self.track_name = track_name
        self.context = context
        self.target_pct = target_pct
        self.sl_pct = sl_pct
        be_pct = breakeven_trigger_pct if breakeven_trigger_pct is not None else kwargs.get("breakeven_trigger_pct", 0.025)
        self.breakeven_trigger_pct: float = float(be_pct) if be_pct is not None else 0.025
        if self.breakeven_trigger_pct > 1.0:
            self.breakeven_trigger_pct /= 100.0
        self.max_trades = max_trades
        self.preferred_mode = preferred_mode.upper() if preferred_mode else None
        self.parent_track = parent_track

        # Configurable disable_target (uncapped runner) & stale-ratchet timer (e.g. 600s since last ratchet)
        self.disable_target: bool = bool(kwargs.get("disable_target", False)) or (float(target_pct or 0.0) <= 0.0)
        self.ratchet_stale_timeout_sec: float = float(kwargs.get("ratchet_stale_timeout_sec", 0.0) or 0.0)

        # Configurable entry freeze and EOD auto-squareoff times (IST)
        self.entry_freeze_time = str(entry_freeze_time or kwargs.get("entry_freeze_time") or "15:00")
        self.eod_squareoff_time = str(eod_squareoff_time or kwargs.get("eod_squareoff_time") or "15:15")
        self.entry_freeze_minutes = _parse_time_to_minutes(self.entry_freeze_time, 15 * 60)
        self.eod_squareoff_minutes = _parse_time_to_minutes(self.eod_squareoff_time, 15 * 60 + 15)

        # Round-trip fee parameters: (2 * brokerage_per_order + sell_pct * sell_value) * (1 + gst_pct)
        brok = kwargs.get("brokerage_per_order")
        self.brokerage_per_order: float = float(brok) if brok is not None else DEFAULT_BROKERAGE_PER_ORDER
        s_pct = kwargs.get("sell_premium_charge_pct")
        self.sell_premium_charge_pct: float = float(s_pct) if s_pct is not None else DEFAULT_SELL_PREMIUM_CHARGE_PCT
        g_pct = kwargs.get("gst_pct")
        self.gst_pct: float = float(g_pct) if g_pct is not None else DEFAULT_GST_PCT
        self.option_scaling_cfg: Dict[str, Any] = dict(kwargs.get("option_scaling_cfg") or {})

        # Capital Availability Management (replaces arbitrary max_trades limits)
        self.allocated_capital: float = float(allocated_capital or kwargs.get("capital") or 250000.0)
        self.committed_capital: float = 0.0
        self.realized_pnl: float = 0.0
        self.parent_composite: Optional[Any] = None

        self.active_trades: Dict[str, TradeState] = {}
        self.closed_trades: List[TradeState] = []
        self._pending_orders: Dict[str, str] = {}  # order_id -> trade_id
        self._pending_modify_orders: Dict[str, str] = {}  # modify order_id -> trade_id
        self._all_trades_by_id: Dict[str, TradeState] = {}  # keeps lookup for closed trades on late MODIFY results
        self._modify_seq: int = 0

    @property
    def available_capital(self) -> float:
        """Calculate uncommitted liquid capital available for new trade positions."""
        if self.parent_composite is not None:
            return self.parent_composite.available_capital
        net_worth = self.allocated_capital + self.realized_pnl
        return max(0.0, net_worth - self.committed_capital)

    def can_allocate(self, required_capital: float) -> bool:
        """Check if sufficient capital exists to enter a trade requiring `required_capital`."""
        if self.parent_composite is not None:
            return self.parent_composite.can_allocate(required_capital)
        if required_capital <= 0.0:
            return False
        return self.available_capital >= required_capital

    def commit_capital(self, required_capital: float) -> None:
        """Lock capital when submitting an entry order."""
        if self.parent_composite is not None:
            self.parent_composite.commit_capital(required_capital)
        else:
            self.committed_capital += required_capital

    def release_capital(self, required_capital: float, pnl: float = 0.0) -> None:
        """Release locked capital upon trade exit and realize PnL."""
        if self.parent_composite is not None:
            self.parent_composite.release_capital(required_capital, pnl)
        else:
            self.committed_capital = max(0.0, self.committed_capital - required_capital)
            self.realized_pnl += pnl

    def select_strike(self, opp: ActionableOpportunity) -> Optional[Dict[str, Any]]:
        """Select preferred strike contract from opportunity strikes dict."""
        if self.preferred_mode:
            m = self.preferred_mode
            if m == "ATM":
                return opp.strikes.get("ATM")
            elif m in ("ITM", "ITM1"):
                return opp.strikes.get("ITM1") or opp.strikes.get("ITM")
            elif m == "ITM2":
                return opp.strikes.get("ITM2") or opp.strikes.get("ITM1") or opp.strikes.get("ITM")
            elif m in ("OTM", "OTM1"):
                return opp.strikes.get("OTM1") or opp.strikes.get("OTM")
            elif m == "OTM2":
                return opp.strikes.get("OTM2") or opp.strikes.get("OTM1") or opp.strikes.get("OTM")
            return opp.strikes.get(m)
        return None

    @staticmethod
    def _trade_scale(trade: TradeState) -> float:
        """Return option convexity scaling factor recorded on the trade (default 1.0)."""
        return float(trade.metadata.get("convexity_scale", 1.0) or 1.0)

    def _scaled_pct(self, trade: TradeState, base_pct: Optional[float]) -> float:
        """Scale a configured percentage trigger/step/threshold by the trade's convexity scale."""
        if base_pct is None:
            return 0.0
        return float(base_pct) * self._trade_scale(trade)

    @abstractmethod
    def evaluate_exit_rules(
        self, trade: TradeState, ltp: float, bid: float, ask: float, ts: float
    ) -> Optional[str]:
        """Track-specific exit rules and trailing ratchets. Returns exit reason or None."""
        pass

    def on_opportunity(
        self,
        opp: ActionableOpportunity,
        target_pct_override: Optional[float] = None,
        sl_pct_override: Optional[float] = None,
    ) -> Optional[TradeState]:
        """
        Evaluate an incoming setup opportunity against pre-trade risk gates and initiate entry.

        Lifecycle:
        1. Pre-Trade Gate 1a: Context freeze check (circuit breaker / kill-switch).
        2. Pre-Trade Gate 1b: Time-of-day freeze cutoff (default 15:00 IST).
        3. Strike Selection: Maps preferred moneyness (ATM, ITM1, ITM2, OTM1, OTM2) to contract depth.
        4. Pre-Trade Gate 2: Capital availability check (prevents overleveraging beyond allocated capital).
        5. Invariant #2: Strict Ask-based entry, target, and stop-loss computations.
        6. Pre-Trade Gate 3: Stop-loss solvency (bid must strictly exceed stop-loss price).
        7. State Registration: Commits capital, initializes TradeState, subscribes to depth streaming.
        8. Order Submission: Dispatches OrderRequest to ExecutionContext.

        Args:
            opp: ActionableOpportunity emitted by RMS with validated option depth and pattern metadata.

        Returns:
            Instantiated TradeState if entry order submitted; None if blocked by risk gates.
        """
        # Risk Gate 1a: Check in-memory freeze flag
        if self.context.is_frozen():
            return None

        # Risk Gate 1b: Hard Entry Freeze Cutoff (e.g. 15:00 IST)
        now_ts = opp.timestamp or time.time()
        from datetime import datetime
        from core.common.time_utils import IST
        dt = datetime.fromtimestamp(now_ts, tz=IST)
        curr_minutes = dt.hour * 60 + dt.minute
        if curr_minutes >= self.entry_freeze_minutes:
            return None

        strike_info = self.select_strike(opp)
        if not strike_info:
            return None

        token = strike_info["token"]
        ask = float(strike_info["ask"])
        bid = float(strike_info["bid"])
        lot_size = int(strike_info.get("lot_size", 1))
        quantity = lot_size

        if ask <= 0.0 or quantity <= 0:
            return None

        required_capital = ask * quantity

        # Risk Gate 2: Capital availability limit (no arbitrary max_trades limits)
        if not self.can_allocate(required_capital):
            return None

        # INVARIANT #2: Strict Ask-based entry, target, and SL computations (with optional Option Convexity Scaling)
        eff_target_pct = 0.0 if self.disable_target else (float(target_pct_override) if target_pct_override is not None else self.target_pct)
        eff_sl_pct = float(sl_pct_override) if sl_pct_override is not None else self.sl_pct
        spot_price = float(getattr(opp, "trigger_price", 0.0) or 0.0)
        conv_scale = compute_convexity_scale(spot_price, ask, self.option_scaling_cfg)
        if self.option_scaling_cfg.get("enabled", False):
            eff_target_pct, eff_sl_pct = compute_convexity_scaled_targets(
                eff_target_pct,
                eff_sl_pct,
                spot_price,
                bid,
                ask,
                self.option_scaling_cfg,
            )
        if self.disable_target:
            eff_target_pct = 0.0
        eff_be_pct = (float(self.breakeven_trigger_pct) * conv_scale) if self.breakeven_trigger_pct else 0.0
        entry_ask = ask
        target_price = 0.0 if self.disable_target else (entry_ask * (1.0 + eff_target_pct))
        stop_loss = entry_ask * (1.0 - eff_sl_pct)

        # Risk Gate 3: Stop-Loss Solvency Invariant
        # Prevailing market bid must be strictly above the calculated stop loss
        if bid <= stop_loss:
            return None

        effective_track_name = self.parent_track or self.track_name
        trade_id = f"TRD_{effective_track_name}_{opp.symbol}_{int(time.time()*1000)}"
        order_id = f"ORD_{trade_id}"

        now_ts = opp.timestamp or time.time()
        entry_reason = getattr(opp, "archetype", None) or "MOMENTUM_BREAKOUT"
        origin_track = self.track_name
        sub_track_rule = getattr(self, "rule_name", None) or getattr(self, "track_type", None) or self.__class__.__name__

        trade = TradeState(
            trade_id=trade_id,
            mode=self.context.mode,
            track=effective_track_name,
            symbol=opp.symbol,
            token=token,
            option_type=strike_info.get("option_type", "CE"),
            strike=float(strike_info.get("strike", 0.0)),
            lot_size=lot_size,
            quantity=quantity,
            entry_ask=entry_ask,
            entry_price=entry_ask,  # Will update upon actual fill
            entry_time=now_ts,
            target_price=target_price,
            stop_loss=stop_loss,
            highest_price=entry_ask,
            current_bid=bid,
            status="OPEN",
            entry_reason=entry_reason,
            origin_track=origin_track,
            sub_track_rule=sub_track_rule,
            underlying_entry_price=float(opp.trigger_price) if getattr(opp, "trigger_price", None) else None,
            metadata={
                "opp_id": opp.opp_id,
                "archetype": opp.archetype,
                "sub_track": self.track_name,
                "origin_track": origin_track,
                "sub_track_rule": sub_track_rule,
                "entry_reason": entry_reason,
                "preferred_mode": self.preferred_mode,
                "required_capital": required_capital,
                "entry_charges": calculate_entry_charges(
                    brokerage_per_order=self.brokerage_per_order,
                    gst_pct=self.gst_pct,
                ),
                "convexity_scale": conv_scale,
                "target_pct": eff_target_pct,
                "sl_pct": eff_sl_pct,
                "breakeven_trigger_pct": eff_be_pct,
                "uncapped_target": bool(self.disable_target),
                "ratchet_stale_timeout_sec": float(self.ratchet_stale_timeout_sec),
                "last_ratchet_ts": now_ts,
                "underlying_symbol": opp.symbol,
                "underlying_entry_price": float(opp.trigger_price) if getattr(opp, "trigger_price", None) else None,
                "trigger_price": float(opp.trigger_price) if getattr(opp, "trigger_price", None) else None,
                "flag_high": getattr(opp, "flag_high", None),
                "flag_low": getattr(opp, "flag_low", None),
                "pole_high": getattr(opp, "pole_high", None),
                "pole_low": getattr(opp, "pole_low", None),
                "direction": getattr(opp, "direction", "BULL"),
                "atr": getattr(opp, "atr", None),
                "rvol": getattr(opp, "rvol", None),
                "clv": getattr(opp, "clv", None),
                "underlying_ltp": float(opp.trigger_price) if getattr(opp, "trigger_price", None) else None,
            },
        )

        self.commit_capital(required_capital)
        self.active_trades[trade_id] = trade
        self._all_trades_by_id[trade_id] = trade
        self._pending_orders[order_id] = trade_id

        # Subscribe to QuotesBroker for live depth streaming (both option contract and underlying equity)
        self.context.subscribe_quotes([token])
        if opp.symbol:
            self.context.subscribe_quotes([opp.symbol, f"NSE:{opp.symbol}"])

        # Submit entry BUY order
        req = OrderRequest(
            order_id=order_id,
            mode=self.context.mode,
            track=effective_track_name,
            instrument_token=token,
            symbol=opp.symbol,
            transaction_type="BUY",
            order_type="MARKET",
            quantity=quantity,
            price=entry_ask,
            trigger_price=0.0,
            timestamp=now_ts,
            tick_received_ns=int(getattr(opp, "tick_received_ns", 0) or 0),
            rms_emit_ns=int(getattr(opp, "rms_emit_ns", 0) or 0),
            track_submit_ns=_safe_time_ns(),
        )
        self.context.submit_order(req)
        self.context.record_trade_event("TRADE_ENTRY_SUBMITTED", trade.to_dict())
        return trade

    def _maybe_submit_sl_modify(
        self, trade: TradeState, confirmed_sl: float, desired_sl: float, bid: float, ts: float, tick_recv_ns: int = 0
    ) -> None:
        """
        For delayed and live modes, enqueue a formal SL MODIFY order instead of mutating
        trade.stop_loss synchronously so journaled broker delays decide whether MODIFY succeeds
        before old SL hits.
        """
        pending_target = float(getattr(trade, "pending_modify_sl", 0.0) or 0.0)
        if desired_sl <= max(confirmed_sl, pending_target) + 1e-4:
            return
        self._modify_seq += 1
        mod_order_id = f"MOD_{trade.trade_id}_{self._modify_seq}"
        trade.pending_modify_sl = desired_sl
        trade.pending_modify_order_id = mod_order_id
        self._pending_modify_orders[mod_order_id] = trade.trade_id
        req = OrderRequest(
            order_id=mod_order_id,
            mode=self.context.mode,
            track=trade.track,
            instrument_token=trade.token,
            symbol=trade.symbol,
            transaction_type="MODIFY",
            order_type="SL",
            quantity=trade.quantity,
            price=confirmed_sl,
            trigger_price=desired_sl,
            timestamp=ts,
            tick_received_ns=int(tick_recv_ns or 0),
            track_submit_ns=_safe_time_ns(),
        )
        self.context.submit_order(req)
        self.context.record_trade_event(
            "TRADE_MODIFY_SUBMITTED",
            {
                "trade_id": trade.trade_id,
                "track": trade.track,
                "symbol": trade.symbol,
                "token": trade.token,
                "order_id": mod_order_id,
                "previous_sl": round(confirmed_sl, 4),
                "requested_sl": round(desired_sl, 4),
                "bid_at_submit": bid,
                "timestamp": ts,
            },
        )

    def on_tick(
        self,
        token: str,
        ltp: float,
        bid: float,
        ask: float,
        ts: float,
        topic_token: str = "",
        symbol: str = "",
        tick_recv_ns: int = 0,
    ) -> None:
        """Process streaming market depth tick for active trades."""
        norm_token = normalize_instrument_token(token)
        norm_topic = normalize_instrument_token(topic_token) if topic_token else ""
        norm_sym = normalize_instrument_token(symbol) if symbol else ""

        # 1. Check if tick corresponds to underlying equity for active trades (never option ticks)
        if not is_option_contract(token) and not is_option_contract(symbol):
            for t in list(self.active_trades.values()):
                if t.status != "OPEN":
                    continue
                und_sym = (t.metadata.get("underlying_symbol") or "").upper().replace(" ", "").replace("NSE:", "")
                und_norm = normalize_instrument_token(t.metadata.get("underlying_symbol", "")) if t.metadata.get("underlying_symbol") else ""
                is_underlying = False
                if und_sym:
                    is_underlying = (
                        (symbol and symbol.upper().replace(" ", "").replace("NSE:", "") == und_sym)
                        or (token and token.upper().replace(" ", "").replace("NSE:", "") == und_sym)
                        or (norm_sym and und_norm and norm_sym == und_norm)
                        or (norm_token and und_norm and norm_token == und_norm)
                    )
                if is_underlying and ltp > 0.0:
                    t.metadata["underlying_ltp"] = ltp
                    t.metadata["underlying_last_ts"] = ts
                    if hasattr(self, "on_underlying_tick"):
                        self.on_underlying_tick(t, ltp=ltp, ts=ts)

        # 2. Match trades by option contract token, topic token, symbol, or normalized contract attributes
        trades_to_eval = []
        for t in list(self.active_trades.values()):
            if t.status != "OPEN":
                continue
            if self.context.mode == "paper_delayed" and t.trade_id in self._pending_orders.values():
                continue
            if t.token == token or normalize_instrument_token(t.token) == norm_token:
                trades_to_eval.append(t)
                continue
            if norm_topic and normalize_instrument_token(t.token) == norm_topic:
                trades_to_eval.append(t)
                continue
            if norm_sym and normalize_instrument_token(t.token) == norm_sym:
                trades_to_eval.append(t)
                continue
            if symbol and t.symbol:
                sc = symbol.upper().replace(" ", "").replace("NSE:", "")
                suffix1 = f"{int(t.strike)}{t.option_type.upper()}"
                suffix2 = f"{t.strike:.1f}{t.option_type.upper()}"
                if sc.startswith(t.symbol.upper()) and (sc.endswith(suffix1) or sc.endswith(suffix2)):
                    trades_to_eval.append(t)
                    continue
        for trade in trades_to_eval:
            if trade.status != "OPEN":
                continue
            if bid <= 0.0:
                continue
            trade.current_bid = bid
            trade.highest_price = max(trade.highest_price, bid)
            prev_sl = float(trade.stop_loss)
            prev_ratchet_lvl = int(trade.ratchet_level)

            # Breakeven Ratchet: if price reaches scaled breakeven_trigger_pct, ratchet SL to entry_price (0% loss)
            eff_be_pct = float(trade.metadata.get("breakeven_trigger_pct", self.breakeven_trigger_pct or 0.0) or 0.0)
            if eff_be_pct > 0.0:
                profit_pct = (trade.highest_price - trade.entry_price) / trade.entry_price if trade.entry_price > 0 else 0.0
                if profit_pct >= eff_be_pct - 1e-6:
                    if trade.stop_loss < trade.entry_price:
                        trade.stop_loss = trade.entry_price
                        trade.metadata["breakeven_triggered"] = True

            # Evaluate track-specific exit rules
            reason = self.evaluate_exit_rules(trade, ltp, bid, ask, ts)
            if reason:
                self.exit_trade(trade, exit_price=bid, reason=reason, ts=ts, tick_recv_ns=tick_recv_ns)
                continue

            desired_sl = float(trade.stop_loss)
            if self.context.mode in ("paper_delayed", "live") and desired_sl > prev_sl + 1e-6:
                # Keep confirmed stop_loss unchanged while MODIFY is queued/in-flight
                trade.stop_loss = prev_sl
                self._maybe_submit_sl_modify(trade, prev_sl, desired_sl, bid, ts, tick_recv_ns=tick_recv_ns)
            elif desired_sl > prev_sl + 1e-6 or int(trade.ratchet_level) > prev_ratchet_lvl:
                trade.metadata["last_ratchet_ts"] = ts

            if self.ratchet_stale_timeout_sec > 0.0:
                last_r_ts = float(trade.metadata.get("last_ratchet_ts") or trade.entry_time or 0.0)
                if last_r_ts > 0.0 and (ts - last_r_ts) >= self.ratchet_stale_timeout_sec:
                    self.exit_trade(trade, exit_price=bid, reason="RATCHET_STALE_TIMEOUT", ts=ts, tick_recv_ns=tick_recv_ns)

    def on_heartbeat(self, ts: float) -> None:
        """Periodic heartbeat evaluation for active open trades (stagnation timeout, EOD square-off)."""
        open_trades = [
            t for t in list(self.active_trades.values())
            if t.status == "OPEN" and not (self.context.mode == "paper_delayed" and t.trade_id in self._pending_orders.values())
        ]
        for trade in open_trades:
            # 1. EOD Square-off Check (default 15:15 IST)
            from datetime import datetime
            from core.common.time_utils import IST
            dt = datetime.fromtimestamp(ts, tz=IST)
            curr_minutes = dt.hour * 60 + dt.minute
            if curr_minutes >= self.eod_squareoff_minutes:
                bid = trade.current_bid if trade.current_bid > 0 else 0.0
                self.exit_trade(trade, exit_price=bid, reason="EOD_SQUAREOFF", ts=ts)
                continue

            # 2. Evaluate timeout rules if elapsed exceeds threshold
            bid = trade.current_bid if trade.current_bid > 0 else 0.0
            ask = trade.entry_ask
            reason = self.evaluate_exit_rules(trade, bid, bid, ask, ts)
            if reason in (
                "STAGNATION_TIMEOUT",
                "FIXED_STAGNATION_TIMEOUT",
                "PULLBACK_STAGNATION_TIMEOUT",
                "MAX_HOLD_TIMEOUT",
                "PULLBACK_TIMEOUT",
                "MORNING_SESSION_CUTOFF",
                "VELOCITY_TIMEOUT",
                "DECELERATION_TIMEOUT",
                "MIDDAY_CONSOLIDATION_TIMEOUT",
                "RATCHET_STALE_TIMEOUT",
                "TIMEOUT",
            ):
                self.exit_trade(trade, exit_price=bid, reason=reason, ts=ts)
                continue

            if self.ratchet_stale_timeout_sec > 0.0:
                last_r_ts = float(trade.metadata.get("last_ratchet_ts") or trade.entry_time or 0.0)
                if last_r_ts > 0.0 and (ts - last_r_ts) >= self.ratchet_stale_timeout_sec:
                    self.exit_trade(trade, exit_price=bid, reason="RATCHET_STALE_TIMEOUT", ts=ts)

    def exit_trade(self, trade: TradeState, exit_price: float, reason: str, ts: float, tick_recv_ns: int = 0) -> None:
        """Initiate trade exit."""
        trade.status = "CLOSED"
        trade.exit_price = exit_price
        trade.exit_time = ts
        trade.exit_reason = reason
        trade.realized_pnl = (exit_price - trade.entry_price) * trade.quantity
        total_charges = calculate_round_trip_charges(
            sell_price=exit_price,
            quantity=trade.quantity,
            brokerage_per_order=getattr(self, "brokerage_per_order", DEFAULT_BROKERAGE_PER_ORDER),
            sell_charge_pct=getattr(self, "sell_premium_charge_pct", DEFAULT_SELL_PREMIUM_CHARGE_PCT),
            gst_pct=getattr(self, "gst_pct", DEFAULT_GST_PCT),
        )
        trade.metadata["brokerage"] = total_charges
        trade.metadata["gross_pnl"] = round(trade.realized_pnl, 2)
        trade.metadata["net_pnl"] = round(trade.realized_pnl - total_charges, 2)

        order_id = f"EXIT_{trade.trade_id}"
        req = OrderRequest(
            order_id=order_id,
            mode=self.context.mode,
            track=trade.track,
            instrument_token=trade.token,
            symbol=trade.symbol,
            transaction_type="SELL",
            order_type="MARKET",
            quantity=trade.quantity,
            price=exit_price,
            trigger_price=0.0,
            timestamp=ts,
            tick_received_ns=int(tick_recv_ns or 0),
            track_submit_ns=_safe_time_ns(),
        )
        self.context.submit_order(req)
        self.context.record_trade_event("TRADE_EXIT", trade.to_dict())

        # Unsubscribe from live quotes stream (option + unused underlying equity symbol)
        self._unsubscribe_trade_quotes(trade)

        # Release committed capital back to pool with realized PnL
        committed = trade.entry_ask * trade.quantity
        self.release_capital(committed, trade.realized_pnl)

        # Move to closed trades
        self.active_trades.pop(trade.trade_id, None)
        self.closed_trades.append(trade)

    def _unsubscribe_trade_quotes(self, trade: TradeState) -> None:
        """Unsubscribe from trade's option token and any underlying equity symbol not held elsewhere."""
        unsub_tokens = [trade.token]
        if trade.symbol:
            other_holding_sym = any(
                t.symbol == trade.symbol and t.status == "OPEN"
                for t in self.active_trades.values()
                if t.trade_id != trade.trade_id
            )
            if not other_holding_sym:
                unsub_tokens.extend([trade.symbol, f"NSE:{trade.symbol}"])
        self.context.unsubscribe_quotes(unsub_tokens)

    def add_recovered_trade(self, trade: TradeState, is_filled: bool = True) -> None:
        """Restore a persisted trade from journal recovery (--continue) with capital & pending state."""
        self._all_trades_by_id[trade.trade_id] = trade
        if trade.status == "OPEN":
            self.active_trades[trade.trade_id] = trade
            committed = float(trade.entry_ask or trade.entry_price or 0.0) * int(trade.quantity or 0)
            if committed > 0.0:
                self.commit_capital(committed)
            if not is_filled:
                self._pending_orders[f"ORD_{trade.trade_id}"] = trade.trade_id
        else:
            self.closed_trades.append(trade)
            pnl = float(trade.realized_pnl or 0.0)
            if self.parent_composite is not None:
                self.parent_composite.realized_pnl += pnl
            else:
                self.realized_pnl += pnl

    def on_order_result(self, result: OrderResult) -> None:
        """Handle order execution confirmation for BUY and SL MODIFY requests."""
        mod_trade_id = self._pending_modify_orders.pop(result.order_id, None)
        if mod_trade_id is not None:
            trade = self.active_trades.get(mod_trade_id) or self._all_trades_by_id.get(mod_trade_id)
            if trade is None or trade.status != "OPEN":
                self.context.record_trade_event(
                    "TRADE_MODIFY_FAILED",
                    {
                        "trade_id": mod_trade_id,
                        "track": self.track_name,
                        "symbol": trade.symbol if trade else "",
                        "order_id": result.order_id,
                        "reason": "MODIFY_FAILED_SL_HIT_EARLIER",
                        "exit_reason": getattr(trade, "exit_reason", "") if trade else "",
                        "timestamp": result.fill_timestamp,
                    },
                )
                return
            if trade.pending_modify_order_id == result.order_id:
                trade.pending_modify_order_id = None
                trade.pending_modify_sl = 0.0
            if result.status == "FILLED":
                new_sl = float(result.fill_price)
                if new_sl > float(trade.stop_loss):
                    trade.stop_loss = new_sl
                trade.metadata["last_ratchet_ts"] = float(result.fill_timestamp)
                self.context.record_trade_event(
                    "TRADE_MODIFY_FILLED",
                    {
                        "trade_id": trade.trade_id,
                        "track": trade.track,
                        "symbol": trade.symbol,
                        "token": trade.token,
                        "order_id": result.order_id,
                        "new_sl": round(new_sl, 4),
                        "timestamp": result.fill_timestamp,
                    },
                )
            else:
                self.context.record_trade_event(
                    "TRADE_MODIFY_FAILED",
                    {
                        "trade_id": trade.trade_id,
                        "track": trade.track,
                        "symbol": trade.symbol,
                        "token": trade.token,
                        "order_id": result.order_id,
                        "reason": result.error_message or "MODIFY_REJECTED",
                        "current_sl": float(trade.stop_loss),
                        "timestamp": result.fill_timestamp,
                    },
                )
            return

        trade_id = self._pending_orders.pop(result.order_id, None)
        if trade_id and trade_id in self.active_trades:
            trade = self.active_trades[trade_id]
            if result.status == "FILLED":
                trade.entry_price = result.fill_price
                trade.entry_time = result.fill_timestamp
                trade.highest_price = result.fill_price
                t_pct = float(trade.metadata.get("target_pct", self.target_pct))
                s_pct = float(trade.metadata.get("sl_pct", self.sl_pct))
                is_uncapped = (
                    self.disable_target
                    or bool(trade.metadata.get("uncapped_target"))
                    or t_pct <= 0.0
                )
                # Re-calculate target and SL strictly using executable Ask / fill (keep 0.0 for uncapped runners)
                trade.target_price = 0.0 if is_uncapped else (result.fill_price * (1.0 + t_pct))
                trade.stop_loss = result.fill_price * (1.0 - s_pct)
                # Start 600s stale-ratchet countdown from actual fill timestamp
                trade.metadata["last_ratchet_ts"] = float(result.fill_timestamp)
                self.context.record_trade_event("TRADE_FILLED", trade.to_dict())
            elif result.status == "REJECTED":
                trade.status = "REJECTED"
                committed = trade.entry_ask * trade.quantity
                self.release_capital(committed, 0.0)
                self.active_trades.pop(trade_id, None)
                self._unsubscribe_trade_quotes(trade)
                self.context.record_trade_event("TRADE_REJECTED", trade.to_dict())
