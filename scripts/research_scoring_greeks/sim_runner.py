"""
Fast Memory-Bounded Simulation Runner for Part 1B & Part 2 (Groups 1-5).

Supports:
  - Fixed Track Defaults vs Dynamic Regressed (MFE, MAE, Time) parameters
  - All 5 Option Translation Modes:
      G0_LINEAR             : Current option_convexity_scaling heuristic
      G1_ASSUMED_DELTA      : Causal Black-Scholes assumed Delta (no Gamma)
      G2_ACTUAL_DELTA       : Live Upstox v3 Delta only (no Gamma)
      G3_DELTA_GAMMA_BELOW  : Live Delta + 0.5 * avg(Gamma(K), Gamma(K - step)) * dS^2
      G4_DELTA_GAMMA_SYM    : Live Delta + 0.5 * avg(Gamma(K), Gamma(K_next_ITM)) * dS^2 + Theta drag
  - Exact Pre-Expiry vs Post-Expiry split across all 23 active tracks (paper + paper_delayed)
  - Canonical statutory charges (core/common/charges.py)
  - Resumable per-experiment checkpoints under data/experiments/scoring_alpha_research/runs/
"""
from concurrent.futures import ProcessPoolExecutor, as_completed
import copy
from datetime import datetime
import gc
import heapq
import json
import math
import os
import pickle
import sys
import time
from typing import Any, Dict, List, Optional, Tuple
import numpy as np

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)
os.chdir(ROOT_DIR)

from common.interfaces import TradeState
from common.tracks.base_track import BaseTrack, compute_convexity_scale
from common.tracks.factory import create_tracks, get_enabled_track_names
from core.common.charges import resolve_trade_charges
from core.common.ipc_schemas import ActionableOpportunity, OrderRequest, OrderResult
from core.common.symbol_utils import normalize_instrument_token
from core.common.time_utils import IST
from core.config.config_loader import get_config_manager
from core.rms.rms_service import passes_atr_spread_gate, passes_spread_gate
from simulation.columnar_sim_engine import SimDelayedExecutionContext, SimExecutionContext
from scripts.research_scoring_greeks.config import (
    GREEKS_DATES,
    OPT_CACHE_DIR,
    OPTION_DATES,
    POST_EXPIRY_DATES,
    PRE_EXPIRY_DATES,
    RUNS_DIR,
    ScoringVariantSpec,
)


def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / 1.4142135623730951))


def compute_dte_days(date_str: str) -> float:
    """Estimate calendar trading-normalized DTE in Nov-Dec 2026 NSE monthly cycle."""
    # Nov monthly expiry: 2026-11-24/25 rollout -> Nov 25 starts 26DEC (~30 DTE)
    d = datetime.strptime(date_str, "%Y-%m-%d").date()
    if date_str <= "2026-11-24":
        exp_d = datetime(2026, 11, 24).date()
        return float(max(0.5, (exp_d - d).days + 0.5))
    exp_d = datetime(2026, 12, 29).date()
    return float(max(1.0, (exp_d - d).days))


def compute_assumed_delta(spot: float, strike: float, opt_type: str, dte_days: float, mid: float) -> float:
    """
    Causal Black-Scholes assumed Delta (strictly NO Gamma) inverted from option extrinsic value.
    """
    if spot <= 0.0 or strike <= 0.0 or mid <= 0.0:
        return 0.50
    T = max(0.5 / 252.0, dte_days / 365.0)
    intrinsic = max(0.0, spot - strike) if opt_type == "CE" else max(0.0, strike - spot)
    extrinsic = max(0.05, mid - intrinsic)
    sigma = (2.506628 * extrinsic) / (spot * math.sqrt(T))
    sigma = max(0.15, min(0.85, sigma))
    vol_sqrt_t = sigma * math.sqrt(T)
    d1 = (math.log(spot / strike) + (0.065 + 0.5 * sigma * sigma) * T) / max(1e-6, vol_sqrt_t)
    delta_ce = _norm_cdf(d1)
    abs_delta = delta_ce if opt_type == "CE" else (1.0 - delta_ce)
    return float(max(0.10, min(0.95, abs_delta)))


def compute_dynamic_option_params(
    track_obj: Any,
    opp: ActionableOpportunity,
    strike_info: Dict[str, Any],
    param_mode: str,   # FIXED | REG_RIDGE | REG_QUANTILE | REG_HGBR
    scale_mode: str,   # G0_LINEAR | G1_ASSUMED_DELTA | G2_ACTUAL_DELTA | G3_DELTA_GAMMA_BELOW | G4_DELTA_GAMMA_SYM
    pred: Optional[Dict[str, float]],
    dte_days: float,
    early_fp_cutoff_sec: float = 0.0,
) -> Dict[str, float]:
    """Compute (target_pct_override, sl_pct_override, conv_scale_override, timeout_scale, early_fp_sec)."""
    spot = float(opp.trigger_price or 0.0)
    ask = float(strike_info["ask"])
    bid = float(strike_info["bid"])
    strike = float(strike_info.get("strike", spot))
    ot = str(strike_info.get("option_type", "CE"))
    mid = 0.5 * (ask + bid) if bid > 0 else ask
    spread_pct = (ask - bid) / ask if (ask > 0 and bid > 0) else 0.02

    base_tgt = float(getattr(track_obj, "target_pct", 0.15) or 0.15)
    base_sl = float(getattr(track_obj, "sl_pct", 0.08) or 0.08)
    is_uncapped = bool(getattr(track_obj, "disable_target", False))

    # Spread floor matches production BaseTrack sl_floor bounds
    sl_floor = max(0.035, min(0.12, spread_pct * 2.5))
    lin_conv = compute_convexity_scale(spot, ask, getattr(track_obj, "option_scaling_cfg", None))

    # Spot excursion to hit
    if param_mode == "FIXED" or pred is None:
        # Reference equivalence: on ref 1.5% ATM option with 0.5 delta, 15% option ~ 0.45% spot
        ref_tgt_spot_pct = 0.03 * (base_tgt if not is_uncapped else 0.25)
        ref_sl_spot_pct = 0.03 * base_sl
        dS_tgt = spot * ref_tgt_spot_pct
        dS_sl = spot * ref_sl_spot_pct
        pred_t = 600.0
        timeout_scale = 1.0
    else:
        dS_tgt = spot * float(pred["pred_mfe_spot"])
        dS_sl = spot * float(pred["pred_mae_spot"])
        pred_t = float(pred["pred_time_sec"])
        timeout_scale = max(0.5, min(2.2, pred_t / 600.0))

    if scale_mode == "G0_LINEAR":
        if param_mode == "FIXED" or pred is None:
            # Let track compute exact production BaseTrack scaling
            return {
                "use_native": 1.0,
                "timeout_scale": 1.0,
                "early_fp_sec": early_fp_cutoff_sec,
            }
        # Parametric Linear Scaling
        scale_t = max(0.45, min(2.0, float(pred["pred_mfe_spot"]) / 0.0055))
        scale_s = max(0.60, min(1.8, float(pred["pred_mae_spot"]) / 0.0040))
        eff_tgt = 0.0 if is_uncapped else max(0.04, min(1.20, base_tgt * scale_t * lin_conv))
        eff_sl = max(sl_floor, min(0.25, base_sl * scale_s * max(0.75, min(1.25, lin_conv))))
        eff_conv = max(0.45, min(1.60, lin_conv * scale_t))
        return {
            "use_native": 0.0,
            "target_pct": eff_tgt,
            "sl_pct": eff_sl,
            "conv_scale": eff_conv,
            "timeout_scale": timeout_scale,
            "early_fp_sec": early_fp_cutoff_sec,
        }

    # Delta / Gamma Option Translation Modes
    if scale_mode == "G1_ASSUMED_DELTA" or "delta" not in strike_info:
        delta = compute_assumed_delta(spot, strike, ot, dte_days, mid)
        gamma = 0.0
        theta_daily = 0.0
    else:
        delta = float(strike_info["delta"])
        if scale_mode == "G2_ACTUAL_DELTA":
            gamma = 0.0
            theta_daily = 0.0
        elif scale_mode == "G3_DELTA_GAMMA_BELOW":
            gamma = float(strike_info.get("gamma_avg_below", strike_info.get("gamma", 0.0)))
            theta_daily = 0.0
        else:  # G4_DELTA_GAMMA_SYM
            gamma = float(strike_info.get("gamma_avg_itm", strike_info.get("gamma", 0.0)))
            theta_daily = float(strike_info.get("theta", 0.0))

    # Option INR move
    dp_tgt = delta * dS_tgt + 0.5 * gamma * (dS_tgt * dS_tgt)
    if scale_mode == "G4_DELTA_GAMMA_SYM" and theta_daily < 0.0:
        # Subtract expected intraday theta decay over predicted holding horizon (fraction of 375m = 22500s day)
        theta_cost = min(0.35 * dp_tgt, abs(theta_daily) * (pred_t / 22500.0))
        dp_tgt = max(0.04 * ask, dp_tgt - theta_cost)

    # SL loss (convexity softens adverse option move slightly if gamma > 0, floored at 0.5*linear)
    dp_sl_lin = delta * dS_sl
    dp_sl = max(0.5 * dp_sl_lin, dp_sl_lin - 0.5 * gamma * (dS_sl * dS_sl))

    raw_tgt_pct = (dp_tgt / ask) if ask > 0 else base_tgt
    raw_sl_pct = (dp_sl / ask) if ask > 0 else base_sl

    eff_tgt = 0.0 if is_uncapped else max(0.045, min(1.50, raw_tgt_pct))
    eff_sl = max(sl_floor, min(0.25, raw_sl_pct))
    # Scale ratchet steps relative to actual Delta leverage (normalized so 0.50 delta on 1.5% ATM prem = 1.0x)
    lev_ratio = ((delta * spot / ask) / (0.50 / 0.015)) if (ask > 0 and spot > 0) else 1.0
    eff_conv = max(0.45, min(1.60, lev_ratio))

    return {
        "use_native": 0.0,
        "target_pct": eff_tgt,
        "sl_pct": eff_sl,
        "conv_scale": eff_conv,
        "timeout_scale": timeout_scale,
        "early_fp_sec": early_fp_cutoff_sec,
    }


def _filter_opp_with_gates(
    opp: ActionableOpportunity,
    spec: ScoringVariantSpec,
    sym_counts: Dict[str, int],
    freeze_minutes: int,
) -> Optional[ActionableOpportunity]:
    ts = float(opp.timestamp)
    sec_d = (int(ts) + 19800) % 86400
    if (sec_d // 60) >= freeze_minutes:
        return None

    filtered = {}
    spot = float(opp.trigger_price or 0.0)
    atr = float(opp.atr or 0.0)
    for role, st in opp.strikes.items():
        bid, ask = float(st["bid"]), float(st["ask"])
        if not passes_spread_gate(bid, ask, max_spread_pct=spec.max_spread_pct):
            continue
        if spec.atr_spread_gate and spot > 0.0 and atr > 0.0 and ask > 0.0:
            prem_pct = ask / spot
            spread_pct = (ask - bid) / ask
            exp_opt_move = (0.5 * atr / spot) / max(1e-6, prem_pct)
            if exp_opt_move < 2.0 * spread_pct:
                continue
        filtered[role] = st

    if not filtered:
        return None
    if "ITM1" in filtered and "ITM" not in filtered:
        filtered["ITM"] = filtered["ITM1"]
    if "OTM1" in filtered and "OTM" not in filtered:
        filtered["OTM"] = filtered["OTM1"]

    if spec.max_per_symbol is not None and sym_counts.get(opp.symbol, 0) >= spec.max_per_symbol:
        return None
    sym_counts[opp.symbol] = sym_counts.get(opp.symbol, 0) + 1

    return ActionableOpportunity(
        opp_id=opp.opp_id,
        alert_id=opp.alert_id,
        symbol=opp.symbol,
        direction=opp.direction,
        archetype=opp.archetype,
        trigger_price=opp.trigger_price,
        strikes=filtered,
        timestamp=opp.timestamp,
        flag_high=opp.flag_high,
        flag_low=opp.flag_low,
        pole_high=opp.pole_high,
        pole_low=opp.pole_low,
        atr=opp.atr,
        rvol=opp.rvol,
        clv=opp.clv,
    )


def _get_fast_quote(options_by_token: Dict[str, Dict[str, np.ndarray]], token: str, ts: float) -> Optional[Dict[str, float]]:
    norm = normalize_instrument_token(token)
    od = options_by_token.get(norm)
    if not od or len(od["timestamps"]) == 0:
        return None
    ta = od["timestamps"]
    idx = int(np.searchsorted(ta, ts, side="right") - 1)
    if idx < 0:
        if abs(ta[0] - ts) <= 10.0:
            idx = 0
        else:
            return None
    return {
        "bid": float(od["bids"][idx]),
        "ask": float(od["asks"][idx]),
        "ltp": float(od["ltps"][idx]),
    }


_TIMEOUT_REASONS_SET = frozenset({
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
})
_FAST_HOOKS_INSTALLED = False


def install_fast_sim_hooks() -> None:
    """Replace hot-path datetime/deepcopy/dict-lookup bottlenecks in-process with exact mathematical parity."""
    global _FAST_HOOKS_INSTALLED
    if _FAST_HOOKS_INSTALLED:
        return
    _FAST_HOOKS_INSTALLED = True

    def _fast_to_dict(self) -> Dict[str, Any]:
        return {}

    @staticmethod
    def _fast_trade_scale(trade: TradeState) -> float:
        c = getattr(trade, "_fast_cscale", None)
        if c is not None:
            return c
        c = float(trade.metadata.get("convexity_scale", 1.0) or 1.0)
        trade._fast_cscale = c
        return c

    def _fast_on_heartbeat(self, ts: float) -> None:
        is_delayed = self.context.mode == "paper_delayed"
        pending_vals = self._pending_orders.values() if is_delayed else ()
        open_trades = [
            t for t in list(self.active_trades.values())
            if t.status == "OPEN" and not (is_delayed and t.trade_id in pending_vals)
        ]
        if not open_trades:
            return
        curr_minutes = ((int(ts) + 19800) % 86400) // 60
        is_eod = curr_minutes >= self.eod_squareoff_minutes
        r_stale_to = self.ratchet_stale_timeout_sec
        has_stale_to = r_stale_to > 0.0
        for trade in open_trades:
            bid = trade.current_bid if trade.current_bid > 0 else 0.0
            if is_eod:
                self.exit_trade(trade, exit_price=bid, reason="EOD_SQUAREOFF", ts=ts)
                continue
            ask = trade.entry_ask
            reason = self.evaluate_exit_rules(trade, bid, bid, ask, ts)
            if reason in _TIMEOUT_REASONS_SET:
                self.exit_trade(trade, exit_price=bid, reason=reason, ts=ts)
                continue
            if has_stale_to:
                last_r_ts = float(trade.metadata.get("last_ratchet_ts") or trade.entry_time or 0.0)
                if last_r_ts > 0.0 and (ts - last_r_ts) >= r_stale_to:
                    self.exit_trade(trade, exit_price=bid, reason="RATCHET_STALE_TIMEOUT", ts=ts)

    class _MonotonicSimClock:
        """Eliminates wall-clock ms trade_id collisions under 5x faster sim execution."""
        def __init__(self):
            self._tick = 1700000000000
        def time(self) -> float:
            self._tick += 1
            return self._tick / 1000.0

    import common.tracks.base_track as _bt_mod
    _bt_mod.time = _MonotonicSimClock()

    TradeState.to_dict = _fast_to_dict
    BaseTrack._trade_scale = _fast_trade_scale
    BaseTrack.on_heartbeat = _fast_on_heartbeat


def _apply_trade_param_overrides(
    trade: TradeState,
    track_obj: Any,
    params: Dict[str, float],
    fill_price: Optional[float] = None,
) -> None:
    """Apply parametric target/SL/convexity overrides cleanly to instantiated TradeState."""
    fp_sec = params.get("early_fp_sec", 0.0)
    if fp_sec > 0.0:
        trade.metadata["early_fp_sec"] = fp_sec
        trade._fast_fp_sec = fp_sec
    if params.get("use_native", 1.0) >= 0.5:
        return

    ref_p = fill_price if (fill_price is not None and fill_price > 0.0) else float(trade.entry_ask)
    t_pct = float(params["target_pct"])
    s_pct = float(params["sl_pct"])
    conv = float(params["conv_scale"])
    t_scale = float(params.get("timeout_scale", 1.0))
    trade.metadata["target_pct"] = t_pct
    trade.metadata["sl_pct"] = s_pct
    trade.metadata["convexity_scale"] = conv
    trade._fast_cscale = conv
    trade._fast_tscale = t_scale
    if getattr(track_obj, "breakeven_trigger_pct", None):
        trade.metadata["breakeven_trigger_pct"] = float(track_obj.breakeven_trigger_pct) * conv
    trade.metadata["timeout_scale"] = t_scale

    is_uncapped = bool(getattr(track_obj, "disable_target", False)) or t_pct <= 0.0
    trade.target_price = 0.0 if is_uncapped else (ref_p * (1.0 + t_pct))
    trade.stop_loss = ref_p * (1.0 - s_pct)


def run_single_config_day(
    bundle: Dict[str, Any],
    spec: ScoringVariantSpec,
    param_mode: str,
    scale_mode: str,
    preds_map: Optional[Dict[int, Dict[str, float]]] = None,
    base_strategy_cfg: Optional[Dict[str, Any]] = None,
    track_names: Optional[List[str]] = None,
    modes: Tuple[str, ...] = ("paper", "paper_delayed"),
) -> Dict[str, Any]:
    """Run one (date, scoring_spec, param_mode, scale_mode) across all 23 active tracks."""
    install_fast_sim_hooks()
    options_by_token = bundle["options_by_token"]
    eq_by_sym = bundle["eq_by_sym"]
    raw_pairs = bundle["raw_opps_by_stream"].get(spec.stream_key, [])
    last_ts = bundle["last_ts"]
    date_str = bundle["date"]
    dte_days = compute_dte_days(date_str)

    if base_strategy_cfg is None:
        cfg = get_config_manager()
        base_strategy_cfg = copy.deepcopy(cfg.strategy)
    else:
        base_strategy_cfg = copy.deepcopy(base_strategy_cfg)

    mom_cfg = base_strategy_cfg.setdefault("strategies", {}).setdefault("momentum", {})
    opt_scale_cfg = dict(mom_cfg.get("option_convexity_scaling") or {})
    opt_scale_cfg["enabled"] = bool(spec.opt_scale)
    mom_cfg["option_convexity_scaling"] = opt_scale_cfg

    if track_names is None:
        track_names = get_enabled_track_names(base_strategy_cfg)

    tracks_by_mode: Dict[str, Dict[str, Any]] = {}
    ctx_delayed: Optional[SimDelayedExecutionContext] = None
    for m in modes:
        if m == "paper_delayed":
            ctx_delayed = SimDelayedExecutionContext(min_delay_ms=200.0, max_delay_ms=500.0, enable_circuit_breaker=False)
            tracks_by_mode[m] = create_tracks(
                ctx_delayed, track_filter=track_names, strategy_cfg=base_strategy_cfg,
                entry_freeze_time="15:00", eod_squareoff_time="15:15",
            )
        else:
            ctx = SimExecutionContext(mode=m, enable_circuit_breaker=False)
            tracks_by_mode[m] = create_tracks(
                ctx, track_filter=track_names, strategy_cfg=base_strategy_cfg,
                entry_freeze_time="15:00", eod_squareoff_time="15:15",
            )

    # Filter opps cleanly preserving sig local_idx
    sym_counts: Dict[str, int] = {}
    accepted: List[Tuple[int, ActionableOpportunity]] = []
    for local_idx, raw_opp in raw_pairs:
        f_opp = _filter_opp_with_gates(raw_opp, spec, sym_counts, 15 * 60)
        if f_opp is not None:
            accepted.append((local_idx, f_opp))

    open_trades_by_token: Dict[str, List[Tuple[str, str, Any, TradeState]]] = {}
    open_trades_by_symbol: Dict[str, List[Tuple[str, str, Any, TradeState]]] = {}
    open_tracks: Dict[Tuple[str, str], Any] = {}
    opt_heap: List[Tuple[float, str, int]] = []
    opt_cursor: Dict[str, int] = {}
    eq_heap: List[Tuple[float, str, int]] = []
    eq_cursor: Dict[str, int] = {}
    delayed_heap: List[Tuple[float, int, OrderRequest]] = []
    pending_delayed_meta: Dict[str, Tuple[str, str, Any, TradeState, Dict[str, float]]] = {}
    latest_equity_ltp: Dict[str, float] = {}
    delay_seq = 0
    next_hb_ts: Optional[float] = None

    def _prune() -> None:
        nonlocal next_hb_ts
        for tk in list(open_trades_by_token.keys()):
            alive = [e for e in open_trades_by_token[tk] if e[3].status == "OPEN"]
            if alive:
                open_trades_by_token[tk] = alive
            else:
                open_trades_by_token.pop(tk, None)
                opt_cursor.pop(tk, None)
        for sk in list(open_trades_by_symbol.keys()):
            alive = [e for e in open_trades_by_symbol[sk] if e[3].status == "OPEN"]
            if alive:
                open_trades_by_symbol[sk] = alive
            else:
                open_trades_by_symbol.pop(sk, None)
                eq_cursor.pop(sk, None)
        for k in list(open_tracks.keys()):
            if not any(t.status == "OPEN" for t in open_tracks[k].active_trades.values()):
                open_tracks.pop(k, None)
        if not open_tracks:
            next_hb_ts = None

    def _reg_trade(m_name: str, tr_name: str, tr_obj: Any, trade: TradeState, fill_ts: float) -> None:
        nonlocal next_hb_ts
        if trade.status != "OPEN":
            return
        ntok = normalize_instrument_token(trade.token)
        sym_u = (trade.symbol or "").upper()
        open_trades_by_token.setdefault(ntok, []).append((m_name, tr_name, tr_obj, trade))
        if sym_u:
            open_trades_by_symbol.setdefault(sym_u, []).append((m_name, tr_name, tr_obj, trade))
        open_tracks[(m_name, tr_name)] = tr_obj
        if next_hb_ts is None:
            next_hb_ts = fill_ts + 1.0
        if ntok not in opt_cursor:
            od = options_by_token.get(ntok)
            if od is not None and len(od["timestamps"]) > 0:
                idx = int(np.searchsorted(od["timestamps"], fill_ts, side="right"))
                if idx < len(od["timestamps"]):
                    opt_cursor[ntok] = idx
                    heapq.heappush(opt_heap, (float(od["timestamps"][idx]), ntok, idx))
        if sym_u and sym_u not in eq_cursor:
            ed = eq_by_sym.get(sym_u)
            if ed is not None and len(ed["timestamps"]) > 0:
                idx_e = int(np.searchsorted(ed["timestamps"], fill_ts, side="right"))
                if idx_e < len(ed["timestamps"]):
                    eq_cursor[sym_u] = idx_e
                    heapq.heappush(eq_heap, (float(ed["timestamps"][idx_e]), sym_u, idx_e))

    def _check_dyn_time_exits(trade: TradeState, bid: float, ts: float, tr_obj: Any) -> Optional[str]:
        """Enforce regressed dynamic timeout multiplier & optional empirical early FP cutoff."""
        fp_sec = getattr(trade, "_fast_fp_sec", 0.0)
        t_scale = getattr(trade, "_fast_tscale", 1.0)
        if fp_sec <= 0.0 and t_scale == 1.0:
            return None
        elapsed = ts - (trade.entry_time or ts)
        if fp_sec > 0.0 and elapsed >= fp_sec and trade.entry_price > 0:
            peak_p = (trade.highest_price - trade.entry_price) / trade.entry_price
            if peak_p < 0.02 and trade.ratchet_level == 0:
                return "EARLY_FP_CUTOFF"
        if t_scale != 1.0 and trade.entry_price > 0:
            base_to = getattr(tr_obj, "_cached_base_to", None)
            if base_to is None:
                base_to = float(
                    getattr(tr_obj, "stagnation_timeout_sec", None)
                    or getattr(tr_obj, "deceleration_timeout_sec", None)
                    or getattr(tr_obj, "timeout_sec", None)
                    or getattr(tr_obj, "ratchet_stale_timeout_sec", None)
                    or 0.0
                )
                tr_obj._cached_base_to = base_to
            if base_to > 0.0:
                eff_to = max(180.0, base_to * t_scale)
                prof_pct = (bid - trade.entry_price) / trade.entry_price
                if elapsed >= eff_to and prof_pct < 0.025 and trade.ratchet_level < 2:
                    return "DYN_REGRESSED_TIMEOUT"
        return None

    def _flush(limit_ts: float) -> None:
        nonlocal next_hb_ts
        INF = float("inf")
        while True:
            nd = delayed_heap[0][0] if delayed_heap else INF
            ne = eq_heap[0][0] if eq_heap else INF
            no = opt_heap[0][0] if opt_heap else INF
            nh = next_hb_ts if (next_hb_ts is not None and open_tracks) else INF
            ev_ts = min(nd, ne, no, nh)
            if ev_ts > limit_ts:
                break

            if nd == ev_ts:
                rel_ts, _, req = heapq.heappop(delayed_heap)
                opt_q = _get_fast_quote(options_by_token, req.instrument_token, rel_ts)
                meta = pending_delayed_meta.pop(req.order_id, None)
                track = meta[2] if meta else tracks_by_mode.get("paper_delayed", {}).get(req.track)
                if opt_q and opt_q["ask"] > 0:
                    fp = opt_q["ask"]
                    cd = (fp - req.price) * req.quantity
                    if track and cd > 0 and track.available_capital < cd:
                        res = OrderResult(req.order_id, "REJECTED", 0.0, 0, rel_ts)
                    else:
                        if track:
                            if cd > 0:
                                track.commit_capital(cd)
                            elif cd < 0:
                                track.release_capital(abs(cd), 0.0)
                        res = OrderResult(req.order_id, "FILLED", fp, req.quantity, rel_ts)
                else:
                    res = OrderResult(req.order_id, "REJECTED", 0.0, 0, rel_ts)
                if track:
                    track.on_order_result(res)
                    if res.status == "FILLED" and meta is not None and meta[3].status == "OPEN":
                        _apply_trade_param_overrides(meta[3], track, meta[4], fill_price=res.fill_price)
                        _reg_trade(meta[0], meta[1], track, meta[3], rel_ts)
            elif ne == ev_ts:
                e_ts, sym_u, e_idx = heapq.heappop(eq_heap)
                ed = eq_by_sym.get(sym_u)
                entries = open_trades_by_symbol.get(sym_u)
                if not entries or ed is None:
                    eq_cursor.pop(sym_u, None)
                    continue
                e_ltp = float(ed["ltps"][e_idx])
                latest_equity_ltp[sym_u] = e_ltp
                had_c = False
                if e_ltp > 0.0:
                    for _, _, owner, tr in list(entries):
                        if tr.status != "OPEN":
                            had_c = True
                            continue
                        if tr.entry_time and e_ts <= tr.entry_time:
                            continue
                        tr.metadata["underlying_ltp"] = e_ltp
                        tr.metadata["underlying_last_ts"] = e_ts
                        if hasattr(owner, "on_underlying_tick"):
                            owner.on_underlying_tick(tr, ltp=e_ltp, ts=e_ts)
                            if tr.status != "OPEN":
                                had_c = True
                if had_c:
                    _prune()
                if sym_u in open_trades_by_symbol:
                    nxt = e_idx + 1
                    if nxt < len(ed["timestamps"]):
                        eq_cursor[sym_u] = nxt
                        heapq.heappush(eq_heap, (float(ed["timestamps"][nxt]), sym_u, nxt))
                    else:
                        eq_cursor.pop(sym_u, None)
            elif no == ev_ts:
                o_ts, ntok, o_idx = heapq.heappop(opt_heap)
                entries = open_trades_by_token.get(ntok)
                if not entries:
                    opt_cursor.pop(ntok, None)
                    continue
                od = options_by_token[ntok]
                bid, ask, ltp = float(od["bids"][o_idx]), float(od["asks"][o_idx]), float(od["ltps"][o_idx])
                had_c = False
                if bid > 0.0:
                    for _, _, owner, tr in list(entries):
                        if tr.status != "OPEN":
                            had_c = True
                            continue
                        if tr.entry_time and o_ts <= tr.entry_time:
                            continue
                        if tr.symbol in latest_equity_ltp:
                            tr.metadata["underlying_ltp"] = latest_equity_ltp[tr.symbol]
                        tr.current_bid = bid
                        if bid > tr.highest_price:
                            tr.highest_price = bid
                        eff_be = float(tr.metadata.get("breakeven_trigger_pct", owner.breakeven_trigger_pct or 0.0) or 0.0)
                        if eff_be > 0.0 and tr.entry_price > 0.0:
                            if ((tr.highest_price - tr.entry_price) / tr.entry_price) >= eff_be - 1e-6:
                                if tr.stop_loss < tr.entry_price:
                                    tr.stop_loss = tr.entry_price
                                    tr.metadata["breakeven_triggered"] = True
                        prev_sl = float(tr.stop_loss)
                        prev_rl = int(tr.ratchet_level)
                        reason = owner.evaluate_exit_rules(tr, ltp, bid, ask, o_ts)
                        if not reason:
                            reason = _check_dyn_time_exits(tr, bid, o_ts, owner)
                        if reason:
                            owner.exit_trade(tr, exit_price=bid, reason=reason, ts=o_ts)
                            had_c = True
                        else:
                            if tr.stop_loss > prev_sl + 1e-6 or int(tr.ratchet_level) > prev_rl:
                                tr.metadata["last_ratchet_ts"] = o_ts
                if had_c:
                    _prune()
                if ntok in open_trades_by_token:
                    nxt = o_idx + 1
                    if nxt < len(od["timestamps"]):
                        opt_cursor[ntok] = nxt
                        heapq.heappush(opt_heap, (float(od["timestamps"][nxt]), ntok, nxt))
                    else:
                        opt_cursor.pop(ntok, None)
            else:
                hb_ts = nh
                next_hb_ts = hb_ts + 1.0
                had_c = False
                for tobj in list(open_tracks.values()):
                    b4 = len(tobj.active_trades)
                    tobj.on_heartbeat(hb_ts)
                    for tr in list(tobj.active_trades.values()):
                        if tr.status == "OPEN" and not (tobj.context.mode == "paper_delayed" and tr.trade_id in tobj._pending_orders.values()):
                            dyn_r = _check_dyn_time_exits(tr, tr.current_bid if tr.current_bid > 0 else 0.0, hb_ts, tobj)
                            if dyn_r:
                                tobj.exit_trade(tr, exit_price=(tr.current_bid if tr.current_bid > 0 else 0.0), reason=dyn_r, ts=hb_ts)
                    if len(tobj.active_trades) < b4:
                        had_c = True
                if had_c:
                    _prune()

    for local_idx, opp in accepted:
        t_opp = float(opp.timestamp)
        _flush(t_opp)
        pred_row = preds_map.get(local_idx) if preds_map else None
        for m_name, tdict in tracks_by_mode.items():
            for tr_name, tr_obj in tdict.items():
                st_info = tr_obj.select_strike(opp)
                if not st_info or float(st_info.get("ask", 0.0)) <= 0.0:
                    continue
                params = compute_dynamic_option_params(
                    tr_obj, opp, st_info, param_mode, scale_mode, pred_row, dte_days, spec.early_fp_cutoff_sec
                )
                nt = tr_obj.on_opportunity(opp)
                if nt is None:
                    continue
                _apply_trade_param_overrides(nt, tr_obj, params, fill_price=None)

                if m_name == "paper_delayed" and ctx_delayed is not None:
                    while ctx_delayed.pending_orders:
                        rel_ts, req = ctx_delayed.pending_orders.pop(0)
                        delay_seq += 1
                        pending_delayed_meta[req.order_id] = (m_name, tr_name, tr_obj, nt, params)
                        heapq.heappush(delayed_heap, (rel_ts, delay_seq, req))
                else:
                    _reg_trade(m_name, tr_name, tr_obj, nt, t_opp)

    _flush(last_ts)

    for m_name, tdict in tracks_by_mode.items():
        for tr_name, tr_obj in tdict.items():
            for trade in list(tr_obj.active_trades.values()):
                if trade.status == "OPEN":
                    oq = _get_fast_quote(options_by_token, trade.token, last_ts)
                    bid = oq["bid"] if (oq and oq["bid"] > 0) else (trade.current_bid if trade.current_bid > 0 else 0.0)
                    tr_obj.exit_trade(trade, exit_price=bid, reason="EOD_SQUAREOFF", ts=last_ts)

    out_modes: Dict[str, Dict[str, Any]] = {}
    for m_name in modes:
        m_res: Dict[str, Any] = {}
        for tr_name, tr_obj in tracks_by_mode[m_name].items():
            ct = tr_obj.closed_trades
            wins = bes = losses = 0
            gross = brok = net = 0.0
            for t in ct:
                tb = resolve_trade_charges(t)
                gp = float(t.realized_pnl)
                npnl = gp - tb
                gross += gp
                brok += tb
                net += npnl
                pct = (t.exit_price - t.entry_price) / t.entry_price if t.entry_price > 0 else 0.0
                if pct > 0.025:
                    wins += 1
                elif pct >= -1e-6:
                    bes += 1
                else:
                    losses += 1
            m_res[tr_name] = {
                "trades": len(ct),
                "wins": wins,
                "bes": bes,
                "losses": losses,
                "gross_pnl": round(gross, 2),
                "brokerage": round(brok, 2),
                "net_pnl": round(net, 2),
            }
        out_modes[m_name] = m_res
    return {
        "exp_id": spec.exp_id,
        "param_mode": param_mode,
        "scale_mode": scale_mode,
        "date": date_str,
        "opps": len(accepted),
        "modes": out_modes,
    }


def _worker_run_day_batch(task: Dict[str, Any]) -> str:
    """Worker executes a batch of (spec, param_mode, scale_mode) jobs on ONE day bundle cleanly."""
    date_str = task["date"]
    batch_tag = task["batch_tag"]
    jobs = task["jobs"]
    out_file = os.path.join(RUNS_DIR, f"{batch_tag}_{date_str}.json")
    if os.path.exists(out_file):
        return out_file

    bundle_path = os.path.join(OPT_CACHE_DIR, f"day_{date_str}.pkl")
    with open(bundle_path, "rb") as f:
        bundle = pickle.load(f)

    preds_by_stream = task.get("preds_by_stream", {})
    cfg = get_config_manager()
    base_cfg = cfg.strategy
    track_names = get_enabled_track_names(base_cfg)

    t0 = time.time()
    res_map: Dict[str, Any] = {}
    for job in jobs:
        spec = job["spec"]
        pm = job["param_mode"]
        sm = job["scale_mode"]
        job_key = f"{spec.exp_id}__{pm}__{sm}"
        preds_map = None
        if pm != "FIXED":
            preds_map = preds_by_stream.get((spec.stream_key, pm))
            if preds_map is not None and date_str in preds_map and isinstance(next(iter(preds_map.keys()), None), str):
                preds_map = preds_map.get(date_str)
        res_map[job_key] = run_single_config_day(
            bundle=bundle,
            spec=spec,
            param_mode=pm,
            scale_mode=sm,
            preds_map=preds_map,
            base_strategy_cfg=base_cfg,
            track_names=track_names,
            modes=("paper", "paper_delayed"),
        )

    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(res_map, f)
    del bundle
    gc.collect()
    print(f"[BATCH_DONE] {batch_tag} {date_str}: {len(jobs)} configs in {time.time() - t0:.1f}s", flush=True)
    return out_file


def execute_batches(tasks: List[Dict[str, Any]], max_workers: int = 2) -> List[str]:
    """Run batch simulation tasks across bounded workers."""
    out_paths = []
    with ProcessPoolExecutor(max_workers=max_workers) as ex:
        futs = {ex.submit(_worker_run_day_batch, t): (t["batch_tag"], t["date"]) for t in tasks}
        for fut in as_completed(futs):
            out_paths.append(fut.result())
            gc.collect()
    return out_paths
