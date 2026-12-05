"""
Manifest 2 Selective Simulation Suite (Reuses canonical sim_engine_precision cleanly):
  1. Dynamic Option-Pricing Break-Even ATR_min (Leverage + Live Gamma on Nov 30-Dec 04;
     Leverage-only gamma=0 on historical Nov 16-27) vs Fixed 0.25% & ER-RV25.
  2. Spread-Safe Ratchet & Runner Calibration (fixing the <spread compression bug).
  3. Causal Daily Overnight Refit on Dec 04 (fit <= Dec 03 vs frozen <= Dec 02).
"""
from concurrent.futures import ProcessPoolExecutor, as_completed
import gc
import json
import os
import pickle
import sys
import time
from typing import Any, Dict, Optional
import polars as pl

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)
os.chdir(ROOT_DIR)

from core.config.config_loader import get_config_manager
from common.tracks.factory import get_enabled_track_names
from scripts.research_scoring_greeks.sim_runner import compute_assumed_delta
from scripts.research_precision_timing.config import (
    BLIND_CONTROL_DATES,
    DATA_OUT_DIR as PT_DATA_DIR,
    OPT_CACHE_DIR as PT_OPT_DIR,
    OPTION_MAIN_DATES,
    PRIOR_DATA_DIR,
    PRIOR_OPT_CACHE_DIR,
    SELECTIVE_KEEP_NATIVE_TARGET_TRACKS,
    PrecisionExpSpec,
    compute_dte_days_causal,
)
import scripts.research_precision_timing.sim_engine_precision as sim_pt
from scripts.research_atr_greeks.stage2a_live_greeks_audit import solve_dynamic_atr_min

M2_DATA_DIR = os.path.join(ROOT_DIR, "data", "experiments", "atr_dynamic_greeks")
M2_RUNS_DIR = os.path.join(M2_DATA_DIR, "runs")
os.makedirs(M2_RUNS_DIR, exist_ok=True)


def _passes_dyn_atr(row: Dict[str, Any], dte_days: float, atr_rule: str) -> bool:
    rv = float(row.get("rvol", 0.0))
    atr_p = float(row.get("atr_pct", 0.0))
    if rv < 2.5:
        return False
    if atr_rule == "FIXED_025":
        return atr_p >= 0.0025
    if atr_rule == "NONE":
        return True

    opp = row.get("_opp")
    atm = (getattr(opp, "strikes", None) or {}).get("ATM") or {}
    spot = float(getattr(opp, "trigger_price", 0.0) or 0.0)
    ask = float(atm.get("ask", 0.0) or 0.0)
    bid = float(atm.get("bid", 0.0) or 0.0)
    if spot <= 0.0 or ask <= 0.0:
        return atr_p >= 0.0025
    sp_pct = (ask - bid) / ask if bid > 0.0 else 0.015

    # Strictly causal Greeks rule: live Upstox ONLY if present on Nov 30-Dec 04;
    # on Nov 16-27 (historical Pre/Post), strictly Leverage-only Omega (gamma=0.0, zero fake BS gamma!).
    if "delta" in atm:
        delta = abs(float(atm["delta"]))
        gamma = max(0.0, float(atm.get("gamma", 0.0) or 0.0))
        theta = float(atm.get("theta", 0.0) or 0.0)
    else:
        strike = float(atm.get("strike", spot))
        ot = str(atm.get("option_type", "CE"))
        mid = 0.5 * (ask + bid) if bid > 0.0 else ask
        delta = compute_assumed_delta(spot, strike, ot, dte_days, mid)
        gamma = 0.0
        theta = 0.0

    if atr_rule == "DYN_TIGHT":
        req_atr = solve_dynamic_atr_min(spot, ask, sp_pct, delta, gamma, theta, h_margin=0.020, m_mult=1.00)
    else:
        req_atr = solve_dynamic_atr_min(spot, ask, sp_pct, delta, gamma, theta, h_margin=0.012, m_mult=1.25)
    return atr_p >= req_atr


def _compute_m2_params(
    track_name: str,
    track_obj: Any,
    opp: Any,
    strike_info: Dict[str, Any],
    param_mode: str,
    scale_mode: str,
    pred: Optional[Dict[str, float]],
    dte_days: float,
) -> Dict[str, float]:
    if param_mode == "FIXED" or pred is None:
        dyn_stall_sec = 600.0 if (param_mode == "FIXED_DYN_STALL" and dte_days > 7.0) else 0.0
        return {"use_native": 1.0, "timeout_scale": 1.0, "early_fp_sec": dyn_stall_sec}

    spot = float(opp.trigger_price or 0.0)
    ask = float(strike_info["ask"])
    bid = float(strike_info["bid"])
    strike = float(strike_info.get("strike", spot))
    ot = str(strike_info.get("option_type", "CE"))
    mid = 0.5 * (ask + bid) if bid > 0.0 else ask
    spread_pct = (ask - bid) / ask if (ask > 0.0 and bid > 0.0) else 0.02

    base_tgt = float(getattr(track_obj, "target_pct", 0.15) or 0.15)
    base_sl = float(getattr(track_obj, "sl_pct", 0.08) or 0.08)
    is_uncapped = bool(getattr(track_obj, "disable_target", False))
    is_ratchet_track = (
        ("ratchet" in track_name)
        or (track_name in SELECTIVE_KEEP_NATIVE_TARGET_TRACKS)
        or hasattr(track_obj, "trailing_step_pct")
    )
    sl_floor = max(0.035, min(0.12, spread_pct * 2.5))
    dyn_stall_sec = 600.0 if dte_days > 7.0 else 0.0

    dS_tgt = spot * float(pred["pred_mfe_spot"])
    dS_sl = spot * float(pred["pred_mae_spot"])
    pred_t = float(pred["pred_time_sec"])
    timeout_scale = max(0.5, min(2.2, pred_t / 600.0))

    if "delta" in strike_info:
        delta = abs(float(strike_info["delta"]))
        gamma = max(0.0, float(strike_info.get("gamma_avg_below", strike_info.get("gamma", 0.0)) or 0.0))
    else:
        delta = compute_assumed_delta(spot, strike, ot, dte_days, mid)
        gamma = 0.0

    dp_tgt = delta * dS_tgt + 0.5 * gamma * (dS_tgt * dS_tgt)
    dp_sl_lin = delta * dS_sl
    dp_sl = max(0.5 * dp_sl_lin, dp_sl_lin - 0.5 * gamma * (dS_sl * dS_sl))
    raw_tgt_pct = (dp_tgt / ask) if ask > 0.0 else base_tgt
    raw_sl_pct = (dp_sl / ask) if ask > 0.0 else base_sl

    lev_ratio = ((delta * spot / ask) / (0.50 / 0.015)) if (ask > 0.0 and spot > 0.0) else 1.0
    raw_conv = max(0.45, min(1.60, lev_ratio))

    if param_mode == "SL_ONLY":
        eff_conv = max(0.85, min(1.40, raw_conv))
        eff_tgt = 0.0 if is_uncapped else (base_tgt if is_ratchet_track else max(0.045, min(1.50, raw_tgt_pct)))
        eff_sl = max(sl_floor, min(0.25, raw_sl_pct))
        return {"use_native": 0.0, "target_pct": eff_tgt, "sl_pct": eff_sl, "conv_scale": eff_conv, "timeout_scale": timeout_scale, "early_fp_sec": dyn_stall_sec}

    base_be = float(getattr(track_obj, "breakeven_trigger_pct", 0.05) or 0.05)
    base_st = float(getattr(track_obj, "trailing_step_pct", 0.025) or 0.025)
    min_scale_be = (2.0 * spread_pct + 0.015) / max(0.01, base_be)
    min_scale_st = (1.25 * spread_pct + 0.010) / max(0.005, base_st)

    if param_mode == "SPREAD_SAFE_RATCHET":
        safe_conv = max(0.75, min(1.60, max(raw_conv, min_scale_be, min_scale_st)))
        eff_tgt = 0.0 if is_uncapped else (max(0.06, min(1.50, base_tgt * safe_conv)) if is_ratchet_track else max(0.045, min(1.50, raw_tgt_pct)))
        eff_sl = max(sl_floor, min(0.25, raw_sl_pct))
        return {"use_native": 0.0, "target_pct": eff_tgt, "sl_pct": eff_sl, "conv_scale": safe_conv, "timeout_scale": timeout_scale, "early_fp_sec": dyn_stall_sec}

    # RATCHET_TARGET_OPT: target-informed breakeven/step, strictly floored above spread!
    reg_scale = max(0.65, min(1.80, (raw_tgt_pct * 0.35) / max(0.01, base_be)))
    opt_conv = max(0.75, min(1.80, max(reg_scale, min_scale_be, min_scale_st)))
    eff_tgt = 0.0 if is_uncapped else (max(0.06, min(1.50, base_tgt * opt_conv)) if is_ratchet_track else max(0.045, min(1.50, raw_tgt_pct)))
    eff_sl = max(sl_floor, min(0.25, raw_sl_pct))
    return {"use_native": 0.0, "target_pct": eff_tgt, "sl_pct": eff_sl, "conv_scale": opt_conv, "timeout_scale": timeout_scale, "early_fp_sec": dyn_stall_sec}


def _check_dyn_time_m2(trade: Any, bid: float, ts: float, tr_obj: Any) -> Optional[str]:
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
            # Protect ratchet_level >= 1 from early timeout chop!
            if elapsed >= eff_to and prof_pct < 0.025 and trade.ratchet_level < 1:
                return "DYN_REGRESSED_TIMEOUT"
    return None


def _worker_day(date_str: str) -> str:
    t0 = time.time()
    out_fp = os.path.join(M2_RUNS_DIR, f"m2_{date_str}.json")
    if os.path.exists(out_fp):
        return f"{date_str}: cached"

    base_cfg = get_config_manager().strategy
    tnames = get_enabled_track_names(base_cfg)

    if date_str in BLIND_CONTROL_DATES:
        with open(os.path.join(PT_OPT_DIR, f"day_{date_str}.pkl"), "rb") as f:
            bundle = pickle.load(f)
    else:
        with open(os.path.join(PRIOR_OPT_CACHE_DIR, f"day_{date_str}.pkl"), "rb") as f:
            bundle = pickle.load(f)
        bc_path = os.path.join(PT_OPT_DIR, f"bc_day_{date_str}.pkl")
        if os.path.exists(bc_path):
            with open(bc_path, "rb") as fb:
                b_bc = pickle.load(fb)
            bundle["raw_opps_by_stream"].update(b_bc["raw_opps_by_stream"])
            bundle["options_by_token"].update(b_bc["options_by_token"])
            bundle["eq_by_sym"].update(b_bc["eq_by_sym"])
            del b_bc

    base_pq = pl.read_parquet(os.path.join(PRIOR_DATA_DIR, "part1b_all_signals.parquet")).filter(
        (pl.col("date") == date_str) & pl.col("stream_key").is_in(["effort_res_el15_fb25_p340_clv55", "tandem_prod_el10_fb25_p325_clv50"])
    ).select(["stream_key", "local_idx", "rvol", "atr_pct", "day_pos", "elapsed_sec", "is_flip", "seq"]).to_dicts()
    bc_pq = pl.read_parquet(os.path.join(PT_DATA_DIR, "track_bc_signals.parquet")).filter(pl.col("date") == date_str).select(["stream_key", "local_idx", "rvol", "atr_pct", "day_pos", "elapsed_sec", "is_flip", "seq"]).to_dicts()
    bl_pq = pl.read_parquet(os.path.join(PT_DATA_DIR, "blind_control_signals.parquet")).filter(pl.col("date") == date_str).select(["stream_key", "local_idx", "rvol", "atr_pct", "day_pos", "elapsed_sec", "is_flip", "seq"]).to_dicts()

    sig_by_sk: Dict[str, Dict[int, Dict[str, Any]]] = {}
    for r in (base_pq + bc_pq + bl_pq):
        sig_by_sk.setdefault(r["stream_key"], {})[int(r["local_idx"])] = r
    for sk, opps in bundle["raw_opps_by_stream"].items():
        if sk in sig_by_sk:
            for lidx, opp in opps:
                if int(lidx) in sig_by_sk[sk]:
                    sig_by_sk[sk][int(lidx)]["_opp"] = opp

    with open(os.path.join(PT_DATA_DIR, "reg_preds.pkl"), "rb") as f:
        pt_preds = pickle.load(f)
    with open(os.path.join(M2_DATA_DIR, "dec04_refit_preds.pkl"), "rb") as f:
        d04_preds = pickle.load(f)

    def _p_pt(sk, fam): return pt_preds.get((sk, fam), {}).get(date_str)
    def _p_d04(sk, fam): return d04_preds.get((sk, fam)) if date_str == "2026-12-04" else _p_pt(sk, fam)

    # Install per-worker hooks cleanly in sim_engine_precision namespace
    atr_rule_by_job: Dict[str, str] = {}
    sim_pt.filter_pass_row = lambda exp_id, row, dte: _passes_dyn_atr(row, dte, atr_rule_by_job[exp_id])
    sim_pt.compute_precision_option_params = _compute_m2_params
    sim_pt._check_dyn_time_exits_pt = _check_dyn_time_m2

    jobs = [
        ("M2_ER_DYN_ATR_TIGHT__FIXED", "effort_res_el15_fb25_p340_clv55", "DYN_TIGHT", "FIXED", None),
        ("M2_ER_DYN_ATR_MOD__FIXED", "effort_res_el15_fb25_p340_clv55", "DYN_MOD", "FIXED", None),
        ("M2_TP_DYN_ATR_TIGHT__FIXED", "tandem_prod_el10_fb25_p325_clv50", "DYN_TIGHT", "FIXED", None),
        ("M2_TP_DYN_ATR_MOD__FIXED", "tandem_prod_el10_fb25_p325_clv50", "DYN_MOD", "FIXED", None),
        ("M2_B1_DYN_ATR_TIGHT__FIXED", "pole_unlock_er_25_25", "DYN_TIGHT", "FIXED", None),
        ("M2_B1_DYN_ATR_TIGHT__SL_ONLY", "pole_unlock_er_25_25", "DYN_TIGHT", "SL_ONLY", _p_pt("pole_unlock_er_25_25", "REG_HGBR")),

        ("M2_B2_SL_ONLY", "hybrid_tp_er_25_25", "FIXED_025", "SL_ONLY", _p_pt("hybrid_tp_er_25_25", "REG_HGBR")),
        ("M2_B2_SPREAD_SAFE_RATCHET", "hybrid_tp_er_25_25", "FIXED_025", "SPREAD_SAFE_RATCHET", _p_pt("hybrid_tp_er_25_25", "REG_HGBR")),
        ("M2_B2_RATCHET_TARGET_OPT", "hybrid_tp_er_25_25", "FIXED_025", "RATCHET_TARGET_OPT", _p_pt("hybrid_tp_er_25_25", "REG_HGBR")),

        ("M2_B1_SL_ONLY", "pole_unlock_er_25_25", "FIXED_025", "SL_ONLY", _p_pt("pole_unlock_er_25_25", "REG_HGBR")),
        ("M2_B1_SPREAD_SAFE_RATCHET", "pole_unlock_er_25_25", "FIXED_025", "SPREAD_SAFE_RATCHET", _p_pt("pole_unlock_er_25_25", "REG_HGBR")),
        ("M2_B1_RATCHET_TARGET_OPT", "pole_unlock_er_25_25", "FIXED_025", "RATCHET_TARGET_OPT", _p_pt("pole_unlock_er_25_25", "REG_HGBR")),

        ("M2_A1_SL_ONLY", "effort_res_el15_fb25_p340_clv55", "NONE", "SL_ONLY", _p_pt("effort_res_el15_fb25_p340_clv55", "REG_HGBR")),
        ("M2_A1_SPREAD_SAFE_RATCHET", "effort_res_el15_fb25_p340_clv55", "NONE", "SPREAD_SAFE_RATCHET", _p_pt("effort_res_el15_fb25_p340_clv55", "REG_HGBR")),
        ("M2_A2_SPREAD_SAFE_RATCHET", "tandem_prod_el10_fb25_p325_clv50", "FIXED_025", "SPREAD_SAFE_RATCHET", _p_pt("tandem_prod_el10_fb25_p325_clv50", "REG_HGBR")),
    ]

    if date_str == "2026-12-04":
        jobs.extend([
            ("M2_D04_REFIT_ER_DYN_ATR_SL", "effort_res_el15_fb25_p340_clv55", "DYN_TIGHT", "SL_ONLY", _p_d04("effort_res_el15_fb25_p340_clv55", "REG_HGBR")),
            ("M2_D04_REFIT_B1_SAFE_RATCHET", "pole_unlock_er_25_25", "FIXED_025", "SPREAD_SAFE_RATCHET", _p_d04("pole_unlock_er_25_25", "REG_HGBR")),
            ("M2_D04_REFIT_B2_SAFE_RATCHET", "hybrid_tp_er_25_25", "FIXED_025", "SPREAD_SAFE_RATCHET", _p_d04("hybrid_tp_er_25_25", "REG_HGBR")),
            ("M2_D04_REFIT_A1_SAFE_RATCHET", "effort_res_el15_fb25_p340_clv55", "NONE", "SPREAD_SAFE_RATCHET", _p_d04("effort_res_el15_fb25_p340_clv55", "REG_HGBR")),
        ])

    day_res = {}
    for jid, sk, atr_r, rmode, pmap in jobs:
        atr_rule_by_job[jid] = atr_r
        spec = PrecisionExpSpec(exp_id=jid, title=jid, family="Manifest2", base_stream_key=sk, opt_scale=False)
        day_res[jid] = sim_pt.simulate_precision_day(
            bundle=bundle,
            exp_spec=spec,
            sig_rows_map=sig_by_sk.get(sk, {}),
            param_mode=rmode,
            scale_mode="G2_ACTUAL_DELTA" if "delta" in next(iter((bundle["raw_opps_by_stream"].get(sk) or [(0, None)])), (0, None))[1].strikes.get("ATM", {}) else "G1_ASSUMED_DELTA",
            budget_inr=250_000,
            preds_map=pmap,
            base_strategy_cfg=base_cfg,
            track_names=tnames,
        )

    with open(out_fp, "w") as f:
        json.dump(day_res, f)
    del bundle, day_res
    gc.collect()
    return f"{date_str}: {len(jobs)} jobs in {time.time() - t0:.1f}s"


def main():
    t0 = time.time()
    all_dates = OPTION_MAIN_DATES + BLIND_CONTROL_DATES
    with ProcessPoolExecutor(max_workers=4) as ex:
        futs = {ex.submit(_worker_day, d): d for d in all_dates}
        for fut in as_completed(futs):
            print("[M2]", fut.result(), flush=True)
    print(f"[M2 ALL DONE] {len(all_dates)} days completed in {time.time() - t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
