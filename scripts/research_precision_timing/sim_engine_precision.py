"""
Memory-Safe Precision, Selective-Regression, Capital-Tier (50k-250k) & Blind-Control Simulation Runner.

Fixes & Safeguards:
  1. ZERO Double-Scaling: When scale_mode != G0_LINEAR, forces option_convexity_scaling.enabled = False
     before instantiating tracks AND enforces Risk Gate 3 (bid > SL) against the computed Delta/Gamma SL.
  2. REG_SELECTIVE: Preserves uncapped/runner native upper targets on SELECTIVE_KEEP_NATIVE_TARGET_TRACKS,
     applying regressed targets only to fixed-target tracks while always applying regressed SL & timeout_scale.
  3. REG_DYN_STALL: REG_SELECTIVE + DTE-aware 600s stagnation cutoff (inactive when DTE <= 7; active when DTE > 7
     if peak unrealized profit < +1.5% and ratchet_level == 0).
  4. Capital Starvation Telemetry: Logs starved_opps per track caused by can_allocate(required_capital) limits
     across ₹50k, ₹100k, ₹150k, ₹200k, and ₹250k budget tiers.
"""
from concurrent.futures import ProcessPoolExecutor, as_completed
import copy
import gc
import heapq
import json
import os
import pickle
import sys
import time
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
import polars as pl

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)
os.chdir(ROOT_DIR)

from common.interfaces import TradeState
from common.tracks.base_track import compute_convexity_scale
from common.tracks.factory import create_tracks, get_enabled_track_names
from core.common.charges import resolve_trade_charges
from core.common.ipc_schemas import ActionableOpportunity, OrderRequest
from core.common.symbol_utils import normalize_instrument_token
from core.config.config_loader import get_config_manager
from simulation.columnar_sim_engine import SimDelayedExecutionContext, SimExecutionContext
from scripts.research_scoring_greeks.config import ScoringVariantSpec
from scripts.research_scoring_greeks.sim_runner import (
    _TIMEOUT_REASONS_SET,
    _apply_trade_param_overrides,
    _filter_opp_with_gates,
    _get_fast_quote,
    compute_assumed_delta,
    install_fast_sim_hooks,
)
from scripts.research_precision_timing.config import (
    ALL_GREEKS_DATES,
    BLIND_CONTROL_DATES,
    BUDGET_TIERS,
    DATA_OUT_DIR,
    GREEKS_MAIN_DATES,
    OPT_CACHE_DIR,
    OPTION_MAIN_DATES,
    PRIOR_DATA_DIR,
    PRIOR_OPT_CACHE_DIR,
    RUNS_DIR,
    SELECTIVE_KEEP_NATIVE_TARGET_TRACKS,
    PrecisionExpSpec,
    compute_dte_days_causal,
    filter_pass_row,
    get_all_precision_experiments,
)


def compute_precision_option_params(
    track_name: str,
    track_obj: Any,
    opp: ActionableOpportunity,
    strike_info: Dict[str, Any],
    param_mode: str,   # FIXED | REG_RIDGE | REG_HGBR | REG_SELECTIVE | REG_DYN_STALL
    scale_mode: str,   # G0_LINEAR | G1_ASSUMED_DELTA | G2_ACTUAL_DELTA | G3_DELTA_GAMMA_BELOW | G4_DELTA_GAMMA_SYM
    pred: Optional[Dict[str, float]],
    dte_days: float,
) -> Dict[str, float]:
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
    keep_native_tgt = (param_mode in ("REG_SELECTIVE", "REG_DYN_STALL")) and (track_name in SELECTIVE_KEEP_NATIVE_TARGET_TRACKS)
    sl_floor = max(0.035, min(0.12, spread_pct * 2.5))
    lin_conv = compute_convexity_scale(spot, ask, getattr(track_obj, "option_scaling_cfg", None))

    dyn_stall_sec = 600.0 if (param_mode == "REG_DYN_STALL" and dte_days > 7.0) else 0.0

    if param_mode == "FIXED" or pred is None:
        if scale_mode == "G0_LINEAR":
            return {"use_native": 1.0, "timeout_scale": 1.0, "early_fp_sec": dyn_stall_sec}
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
            return {"use_native": 1.0, "timeout_scale": 1.0, "early_fp_sec": dyn_stall_sec}
        scale_t = max(0.45, min(2.0, float(pred["pred_mfe_spot"]) / 0.0055))
        scale_s = max(0.60, min(1.8, float(pred["pred_mae_spot"]) / 0.0040))
        if is_uncapped:
            eff_tgt = 0.0
        elif keep_native_tgt:
            eff_tgt = max(0.04, min(1.20, base_tgt * lin_conv))
        else:
            eff_tgt = max(0.04, min(1.20, base_tgt * scale_t * lin_conv))
        eff_sl = max(sl_floor, min(0.25, base_sl * scale_s * max(0.75, min(1.25, lin_conv))))
        eff_conv = lin_conv if keep_native_tgt else max(0.45, min(1.60, lin_conv * scale_t))
        return {
            "use_native": 0.0,
            "target_pct": eff_tgt,
            "sl_pct": eff_sl,
            "conv_scale": eff_conv,
            "timeout_scale": timeout_scale,
            "early_fp_sec": dyn_stall_sec,
        }

    # Delta / Gamma Option Translation Modes (zero linear double-scaling!)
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
        else:
            gamma = float(strike_info.get("gamma_avg_itm", strike_info.get("gamma", 0.0)))
            theta_daily = float(strike_info.get("theta", 0.0))

    dp_tgt = delta * dS_tgt + 0.5 * gamma * (dS_tgt * dS_tgt)
    if scale_mode == "G4_DELTA_GAMMA_SYM" and theta_daily < 0.0:
        theta_cost = min(0.35 * dp_tgt, abs(theta_daily) * (pred_t / 22500.0))
        dp_tgt = max(0.04 * ask, dp_tgt - theta_cost)

    dp_sl_lin = delta * dS_sl
    dp_sl = max(0.5 * dp_sl_lin, dp_sl_lin - 0.5 * gamma * (dS_sl * dS_sl))

    raw_tgt_pct = (dp_tgt / ask) if ask > 0 else base_tgt
    raw_sl_pct = (dp_sl / ask) if ask > 0 else base_sl

    lev_ratio = ((delta * spot / ask) / (0.50 / 0.015)) if (ask > 0 and spot > 0) else 1.0
    eff_conv = max(0.45, min(1.60, lev_ratio))
    if is_uncapped:
        eff_tgt = 0.0
    elif keep_native_tgt:
        eff_tgt = max(0.045, min(1.50, base_tgt * eff_conv))
    else:
        eff_tgt = max(0.045, min(1.50, raw_tgt_pct))
    eff_sl = max(sl_floor, min(0.25, raw_sl_pct))

    return {
        "use_native": 0.0,
        "target_pct": eff_tgt,
        "sl_pct": eff_sl,
        "conv_scale": eff_conv,
        "timeout_scale": timeout_scale,
        "early_fp_sec": dyn_stall_sec,
    }


def _check_dyn_time_exits_pt(trade: TradeState, bid: float, ts: float, tr_obj: Any) -> Optional[str]:
    fp_sec = getattr(trade, "_fast_fp_sec", 0.0)
    t_scale = getattr(trade, "_fast_tscale", 1.0)
    elapsed = ts - (trade.entry_time or ts)
    if fp_sec > 0.0 and elapsed >= fp_sec and trade.entry_price > 0:
        peak_p = (trade.highest_price - trade.entry_price) / trade.entry_price
        if peak_p < 0.015 and trade.ratchet_level == 0:
            return "DYN_STALL_600S"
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


def simulate_precision_day(
    bundle: Dict[str, Any],
    exp_spec: PrecisionExpSpec,
    sig_rows_map: Dict[int, Dict[str, Any]],
    param_mode: str,
    scale_mode: str,
    budget_inr: int,
    preds_map: Optional[Dict[int, Dict[str, float]]],
    base_strategy_cfg: Dict[str, Any],
    track_names: List[str],
    modes: Tuple[str, ...] = ("paper", "paper_delayed"),
) -> Dict[str, Any]:
    install_fast_sim_hooks()
    date_str = bundle["date"]
    dte_days = compute_dte_days_causal(date_str)
    options_by_token = bundle["options_by_token"]
    eq_by_sym = bundle["eq_by_sym"]
    last_ts = bundle["last_ts"]

    sk = exp_spec.base_stream_key
    raw_pairs = bundle["raw_opps_by_stream"].get(sk, [])
    filtered_pairs = [
        (idx, opp)
        for (idx, opp) in raw_pairs
        if idx in sig_rows_map and filter_pass_row(exp_spec.exp_id, sig_rows_map[idx], dte_days)
    ]

    # Legacy ScoringVariantSpec shim for _filter_opp_with_gates
    legacy_spec = ScoringVariantSpec(
        exp_id=exp_spec.exp_id, family=exp_spec.family, scoring_mode=sk,
        elapsed_min_sec=10.0, flag_buf_pct=0.25, pure_3bar_exp=0.0025,
        min_clv=0.50, min_rvol=1.2, min_rov_mult=1.1,
        atr_spread_gate=exp_spec.atr_spread_gate,
        max_per_symbol=exp_spec.max_per_symbol,
        max_spread_pct=exp_spec.max_spread_pct,
        opt_scale=(scale_mode == "G0_LINEAR" and exp_spec.opt_scale),
        description=exp_spec.title,
    )

    cfg_cp = copy.deepcopy(base_strategy_cfg)
    mom_cfg = cfg_cp.setdefault("strategies", {}).setdefault("momentum", {})
    opt_scale_cfg = dict(mom_cfg.get("option_convexity_scaling") or {})
    # Zero double-scaling invariant: disable native linear convexity when Delta/Gamma manages scaling
    opt_scale_cfg["enabled"] = bool(scale_mode == "G0_LINEAR" and exp_spec.opt_scale)
    mom_cfg["option_convexity_scaling"] = opt_scale_cfg

    tracks_by_mode: Dict[str, Dict[str, Any]] = {}
    ctx_delayed: Optional[SimDelayedExecutionContext] = None
    for m in modes:
        if m == "paper_delayed":
            ctx_delayed = SimDelayedExecutionContext(min_delay_ms=200.0, max_delay_ms=500.0, enable_circuit_breaker=False)
            tracks_by_mode[m] = create_tracks(
                ctx_delayed, track_filter=track_names, strategy_cfg=cfg_cp,
                entry_freeze_time="15:00", eod_squareoff_time="15:15",
            )
        else:
            ctx = SimExecutionContext(mode=m, enable_circuit_breaker=False)
            tracks_by_mode[m] = create_tracks(
                ctx, track_filter=track_names, strategy_cfg=cfg_cp,
                entry_freeze_time="15:00", eod_squareoff_time="15:15",
            )
        for tobj in tracks_by_mode[m].values():
            tobj.allocated_capital = float(budget_inr)
            if scale_mode != "G0_LINEAR" and hasattr(tobj, "option_scaling_cfg"):
                tobj.option_scaling_cfg["enabled"] = False

    sym_counts: Dict[str, int] = {}
    accepted: List[Tuple[int, ActionableOpportunity]] = []
    for local_idx, raw_opp in filtered_pairs:
        f_opp = _filter_opp_with_gates(raw_opp, legacy_spec, sym_counts, 15 * 60)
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
    starved_opps: Dict[Tuple[str, str], int] = {}
    attempted_opps: Dict[Tuple[str, str], int] = {}

    def _prune() -> None:
        nonlocal next_hb_ts
        for tk in list(open_trades_by_token.keys()):
            alive = [e for e in open_trades_by_token[tk] if e[3].status == "OPEN"]
            if alive:
                open_trades_by_token[tk] = alive
            else:
                open_trades_by_token.pop(tk, None)
                opt_cursor.pop(tk, None)
        for sk_u in list(open_trades_by_symbol.keys()):
            alive = [e for e in open_trades_by_symbol[sk_u] if e[3].status == "OPEN"]
            if alive:
                open_trades_by_symbol[sk_u] = alive
            else:
                open_trades_by_symbol.pop(sk_u, None)
                eq_cursor.pop(sk_u, None)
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
                from common.interfaces import OrderResult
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
                        m_name, tr_name, tr_obj, tr, params = meta
                        _apply_trade_param_overrides(tr, tr_obj, params, fill_price=res.fill_price)
                        _reg_trade(m_name, tr_name, tr_obj, tr, rel_ts)
            elif ne == ev_ts:
                e_ts, sym_u, e_idx = heapq.heappop(eq_heap)
                ed = eq_by_sym[sym_u]
                el = float(ed["ltps"][e_idx])
                latest_equity_ltp[sym_u] = el
                entries = open_trades_by_symbol.get(sym_u, [])
                for _, _, _, tr in entries:
                    if tr.status == "OPEN":
                        tr.metadata["underlying_ltp"] = el
                if entries:
                    nxt = e_idx + 1
                    if nxt < len(ed["timestamps"]):
                        eq_cursor[sym_u] = nxt
                        heapq.heappush(eq_heap, (float(ed["timestamps"][nxt]), sym_u, nxt))
                    else:
                        eq_cursor.pop(sym_u, None)
            elif no == ev_ts:
                o_ts, ntok, o_idx = heapq.heappop(opt_heap)
                entries = open_trades_by_token.get(ntok, [])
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
                            reason = _check_dyn_time_exits_pt(tr, bid, o_ts, owner)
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
                            dyn_r = _check_dyn_time_exits_pt(tr, tr.current_bid if tr.current_bid > 0 else 0.0, hb_ts, tobj)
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
                ask_i = float(st_info["ask"])
                bid_i = float(st_info["bid"])
                ls_i = int(st_info.get("lot_size", 1))
                attempted_opps[(m_name, tr_name)] = attempted_opps.get((m_name, tr_name), 0) + 1
                if not tr_obj.can_allocate(ask_i * ls_i):
                    starved_opps[(m_name, tr_name)] = starved_opps.get((m_name, tr_name), 0) + 1
                    continue
                params = compute_precision_option_params(
                    tr_name, tr_obj, opp, st_info, param_mode, scale_mode, pred_row, dte_days
                )
                # Enforce exact Risk Gate 3 against override SL when scaling via Delta/Gamma
                if params.get("use_native", 1.0) < 0.5 and bid_i <= ask_i * (1.0 - float(params["sl_pct"])):
                    continue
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
                gross += gp; brok += tb; net += (gp - tb)
                pct = (t.exit_price - t.entry_price) / t.entry_price if t.entry_price > 0 else 0.0
                if pct > 0.025:
                    wins += 1
                elif pct >= -1e-6:
                    bes += 1
                else:
                    losses += 1
            m_res[tr_name] = {
                "trades": len(ct), "wins": wins, "bes": bes, "losses": losses,
                "gross_pnl": round(gross, 2), "brokerage": round(brok, 2), "net_pnl": round(net, 2),
                "attempted": attempted_opps.get((m_name, tr_name), 0),
                "starved": starved_opps.get((m_name, tr_name), 0),
            }
        out_modes[m_name] = m_res
    return {
        "exp_id": exp_spec.exp_id,
        "param_mode": param_mode,
        "scale_mode": scale_mode,
        "budget": budget_inr,
        "date": date_str,
        "opps": len(accepted),
        "modes": out_modes,
    }


def _worker_day_jobs(task: Dict[str, Any]) -> str:
    date_str = task["date"]
    batch_tag = task["batch_tag"]
    out_file = os.path.join(RUNS_DIR, f"{batch_tag}_{date_str}.json")
    if os.path.exists(out_file):
        return out_file

    t0 = time.time()
    is_blind = date_str in BLIND_CONTROL_DATES

    # Load unified option cache cleanly without duplicating Nov 16 - Dec 02 raw option arrays!
    sig_rows_by_sk: Dict[str, Dict[int, Dict[str, Any]]] = {}
    if is_blind:
        with open(os.path.join(OPT_CACHE_DIR, f"day_{date_str}.pkl"), "rb") as f:
            bundle = pickle.load(f)
        df_s = pl.read_parquet(os.path.join(DATA_OUT_DIR, "blind_control_signals.parquet")).filter(pl.col("date") == date_str)
        for row in df_s.select(["stream_key", "local_idx", "rvol", "atr_pct", "day_pos", "elapsed_sec", "is_flip", "seq"]).to_dicts():
            sig_rows_by_sk.setdefault(row["stream_key"], {})[int(row["local_idx"])] = row
    else:
        # Merge Cycle 1 cache + Track B/C cache seamlessly in memory for 1 day only!
        with open(os.path.join(PRIOR_OPT_CACHE_DIR, f"day_{date_str}.pkl"), "rb") as f:
            bundle = pickle.load(f)
        bc_path = os.path.join(OPT_CACHE_DIR, f"bc_day_{date_str}.pkl")
        if os.path.exists(bc_path):
            with open(bc_path, "rb") as fb:
                b_bc = pickle.load(fb)
            bundle["raw_opps_by_stream"].update(b_bc["raw_opps_by_stream"])
            bundle["options_by_token"].update(b_bc["options_by_token"])
            bundle["eq_by_sym"].update(b_bc["eq_by_sym"])
            del b_bc

        df_p1 = pl.read_parquet(os.path.join(PRIOR_DATA_DIR, "part1b_all_signals.parquet")).filter(
            (pl.col("date") == date_str) &
            pl.col("stream_key").is_in(["e10_el15_fb25_p345_clv75", "effort_res_el15_fb25_p340_clv55", "tandem_prod_el10_fb25_p325_clv50"])
        )
        df_bc = pl.read_parquet(os.path.join(DATA_OUT_DIR, "track_bc_signals.parquet")).filter(pl.col("date") == date_str)
        for dff in (df_p1, df_bc):
            for row in dff.select(["stream_key", "local_idx", "rvol", "atr_pct", "day_pos", "elapsed_sec", "is_flip", "seq"]).to_dicts():
                sig_rows_by_sk.setdefault(row["stream_key"], {})[int(row["local_idx"])] = row

    with open(os.path.join(DATA_OUT_DIR, "reg_preds.pkl"), "rb") as fp:
        preds_all = pickle.load(fp)

    cfg = get_config_manager()
    base_cfg = cfg.strategy
    tr_names = get_enabled_track_names(base_cfg)
    exp_map = {e.exp_id: e for e in get_all_precision_experiments()}

    res_map: Dict[str, Any] = {}
    for job in task["jobs"]:
        eid, pm, sm, bgt = job
        sp = exp_map[eid]
        jk = f"{eid}__{pm}__{sm}__CAP{bgt // 1000}K"
        fam_lookup = "REG_HGBR" if pm in ("REG_HGBR", "REG_SELECTIVE", "REG_DYN_STALL") else ("REG_RIDGE" if pm == "REG_RIDGE" else None)
        preds_map = None
        if fam_lookup:
            preds_map = preds_all.get((sp.base_stream_key, fam_lookup), {}).get(date_str)
        res_map[jk] = simulate_precision_day(
            bundle=bundle,
            exp_spec=sp,
            sig_rows_map=sig_rows_by_sk.get(sp.base_stream_key, {}),
            param_mode=pm,
            scale_mode=sm,
            budget_inr=bgt,
            preds_map=preds_map,
            base_strategy_cfg=base_cfg,
            track_names=tr_names,
        )

    del bundle, preds_all, sig_rows_by_sk
    gc.collect()
    with open(out_file, "w", encoding="utf-8") as fw:
        json.dump(res_map, fw)
    print(f"[SIM] {batch_tag} {date_str}: {len(res_map)} cfgs in {time.time() - t0:.1f}s", flush=True)
    return out_file


def run_precision_matrix() -> None:
    exps = get_all_precision_experiments()
    full_reg_set = {
        "EXP-A0-E10", "EXP-A1-ER-RV25", "EXP-A2-TP-RV25-ATR25", "EXP-A3-TP-TRIPLE-85",
        "EXP-A4b-ER-TRIPLE-30-85", "EXP-A5-DTE-ADAPTIVE", "EXP-B1-POLE-UNLOCK", "EXP-B2-HYBRID-FLOW",
    }

    # 1. Core Signal x Exit/Selective Matrix (@ 250k)
    core_jobs: List[Tuple[str, str, str, int]] = []
    for e in exps:
        core_jobs.append((e.exp_id, "FIXED", "G0_LINEAR", 250_000))
        core_jobs.append((e.exp_id, "REG_SELECTIVE", "G1_ASSUMED_DELTA", 250_000))
        core_jobs.append((e.exp_id, "REG_DYN_STALL", "G1_ASSUMED_DELTA", 250_000))
        if e.exp_id in full_reg_set:
            core_jobs.append((e.exp_id, "REG_RIDGE", "G0_LINEAR", 250_000))
            core_jobs.append((e.exp_id, "REG_HGBR", "G1_ASSUMED_DELTA", 250_000))

    # 2. Live Greeks Contrast Matrix (Nov 30 - Dec 02 & Blind Dec 03 - 04)
    greeks_exps = [
        "EXP-A0-E10", "EXP-A0b-ER-BASE", "EXP-A1-ER-RV25",
        "EXP-A2-TP-RV25-ATR25", "EXP-A3-TP-TRIPLE-85", "EXP-A4b-ER-TRIPLE-30-85",
        "EXP-A5-DTE-ADAPTIVE", "EXP-B1-POLE-UNLOCK",
    ]
    greeks_jobs: List[Tuple[str, str, str, int]] = []
    for eid in greeks_exps:
        for pm in ("FIXED", "REG_SELECTIVE"):
            for sm in ("G2_ACTUAL_DELTA", "G3_DELTA_GAMMA_BELOW", "G4_DELTA_GAMMA_SYM"):
                greeks_jobs.append((eid, pm, sm, 250_000))
        if eid in ("EXP-A0-E10", "EXP-A2-TP-RV25-ATR25", "EXP-B1-POLE-UNLOCK"):
            for sm in ("G2_ACTUAL_DELTA", "G3_DELTA_GAMMA_BELOW", "G4_DELTA_GAMMA_SYM"):
                greeks_jobs.append((eid, "REG_HGBR", sm, 250_000))

    # 3. Capital Compartmentalization Tier Matrix (200k, 150k, 100k, 50k; 250k in core_jobs)
    budget_exps = [
        "EXP-A0-E10", "EXP-A0b-ER-BASE", "EXP-A1-ER-RV25",
        "EXP-A2-TP-RV25-ATR25", "EXP-A3-TP-TRIPLE-85", "EXP-A4b-ER-TRIPLE-30-85",
        "EXP-A5-DTE-ADAPTIVE", "EXP-B1-POLE-UNLOCK",
    ]
    budget_jobs: List[Tuple[str, str, str, int]] = []
    for eid in budget_exps:
        for pm, sm in (("FIXED", "G0_LINEAR"), ("REG_SELECTIVE", "G1_ASSUMED_DELTA")):
            for bgt in (200_000, 150_000, 100_000, 50_000):
                budget_jobs.append((eid, pm, sm, bgt))

    # Dispatch light Pre/Mid batches on 3 workers, heavy Nov30+ & Blind batches on 2 workers
    light_dates = [d for d in OPTION_MAIN_DATES if d < "2026-11-30"]
    heavy_dates = [d for d in OPTION_MAIN_DATES if d >= "2026-11-30"]
    batches = [
        ("main_pt1", light_dates, core_jobs + budget_jobs, 3),
        ("main_pt2", heavy_dates, core_jobs + budget_jobs + greeks_jobs, 2),
        ("blind_ctrl", BLIND_CONTROL_DATES, core_jobs + budget_jobs + greeks_jobs, 2),
    ]
    for btag, dates, jobs, n_w in batches:
        chunk_sz = 70
        n_chunks = (len(jobs) + chunk_sz - 1) // chunk_sz
        tasks = []
        for ci in range(n_chunks):
            sub_jobs = jobs[ci * chunk_sz : (ci + 1) * chunk_sz]
            tag = f"{btag}_c{ci}"
            for d in dates:
                tasks.append({"batch_tag": tag, "date": d, "jobs": sub_jobs})
        print(f"[DISPATCH] {btag}: {len(dates)} days x {len(jobs)} jobs ({len(tasks)} tasks, workers={n_w})...", flush=True)
        with ProcessPoolExecutor(max_workers=n_w) as ex:
            futs = [ex.submit(_worker_day_jobs, t) for t in tasks]
            for f in as_completed(futs):
                f.result()
        gc.collect()


if __name__ == "__main__":
    run_precision_matrix()
