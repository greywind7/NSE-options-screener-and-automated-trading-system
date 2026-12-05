"""
Engine 4.0 Quick Verification Run:
Tests the exact proposed architecture across both ER (Money-Flow) and B1 (Unlocked Flow) + DYN_ATR_TIGHT:
  1. FIXED_G0_STALL     : Zero-ML G0_LINEAR optscale + 600s Post-Expiry stall rule (isolates non-ML 600s cutoff!)
  2. HYBRID_G0_STALL    : Fixed-target tracks -> ML (target + SL + timeout) via G0_LINEAR optscale;
                          Ratchet/Runner tracks -> ML (SL + timeout) + native G0_LINEAR optscale ratchets/steps + 600s stall
  3. HYBRID_GRK_STALL   : Fixed-target tracks -> ML equity MFE/MAE converted via Delta/Gamma (dp/ask) + timeout;
                          Ratchet/Runner tracks -> ML MAE converted via Delta/Gamma (dp_sl/ask) + timeout + G0_LINEAR optscale ratchets/steps + 600s stall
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

from common.tracks.base_track import compute_convexity_scale
from common.tracks.factory import get_enabled_track_names
from core.config.config_loader import get_config_manager
from scripts.research_scoring_greeks.sim_runner import compute_assumed_delta
from scripts.research_precision_timing.config import (
    BLIND_CONTROL_DATES,
    DATA_OUT_DIR as PT_DATA_DIR,
    OPT_CACHE_DIR as PT_OPT_DIR,
    OPTION_MAIN_DATES,
    PRIOR_DATA_DIR,
    PRIOR_OPT_CACHE_DIR,
    PrecisionExpSpec,
    SELECTIVE_KEEP_NATIVE_TARGET_TRACKS,
)
import scripts.research_precision_timing.sim_engine_precision as sim_pt
from scripts.research_atr_greeks.run_manifest2_sim import (
    M2_DATA_DIR,
    _check_dyn_time_m2,
    _passes_dyn_atr,
)

E4_RUNS_DIR = os.path.join(M2_DATA_DIR, "runs_engine4_check")
os.makedirs(E4_RUNS_DIR, exist_ok=True)


def _compute_e4_params(
    track_name: str,
    track_obj: Any,
    opp: Any,
    strike_info: Dict[str, Any],
    param_mode: str,
    scale_mode: str,
    pred: Optional[Dict[str, float]],
    dte_days: float,
) -> Dict[str, float]:
    dyn_stall_sec = 600.0 if dte_days > 7.0 else 0.0
    if param_mode == "FIXED_G0_STALL" or pred is None:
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
    is_ratchet = (
        ("ratchet" in track_name)
        or (track_name in SELECTIVE_KEEP_NATIVE_TARGET_TRACKS)
        or hasattr(track_obj, "trailing_step_pct")
        or is_uncapped
    )

    lin_conv = compute_convexity_scale(spot, ask, getattr(track_obj, "option_scaling_cfg", None))
    sl_floor = max(0.035, min(0.12, spread_pct * 2.5))
    pred_mfe = float(pred["pred_mfe_spot"])
    pred_mae = float(pred["pred_mae_spot"])
    pred_t = float(pred["pred_time_sec"])
    timeout_scale = max(0.5, min(2.2, pred_t / 600.0))

    if param_mode == "HYBRID_G0_STALL":
        scale_t = max(0.45, min(2.0, pred_mfe / 0.0055))
        scale_s = max(0.60, min(1.8, pred_mae / 0.0040))
        if is_uncapped:
            eff_tgt = 0.0
        elif is_ratchet:
            eff_tgt = max(0.04, min(1.20, base_tgt * lin_conv))
        else:
            eff_tgt = max(0.04, min(1.20, base_tgt * scale_t * lin_conv))
        eff_sl = max(sl_floor, min(0.25, base_sl * scale_s * max(0.75, min(1.25, lin_conv))))
        return {
            "use_native": 0.0,
            "target_pct": eff_tgt,
            "sl_pct": eff_sl,
            "conv_scale": lin_conv,
            "timeout_scale": timeout_scale,
            "early_fp_sec": dyn_stall_sec,
        }

    # HYBRID_GRK_STALL: Equity ML predictions translated via Delta/Gamma (dp/ask); ratchets/steps strictly G0_LINEAR optscale
    dS_tgt = spot * pred_mfe
    dS_sl = spot * pred_mae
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

    if is_uncapped:
        eff_tgt = 0.0
    elif is_ratchet:
        eff_tgt = max(0.04, min(1.20, base_tgt * lin_conv))
    else:
        eff_tgt = max(0.045, min(1.50, raw_tgt_pct))
    eff_sl = max(sl_floor, min(0.25, raw_sl_pct))

    return {
        "use_native": 0.0,
        "target_pct": eff_tgt,
        "sl_pct": eff_sl,
        "conv_scale": lin_conv,
        "timeout_scale": timeout_scale,
        "early_fp_sec": dyn_stall_sec,
    }


def _worker_day(date_str: str) -> str:
    t0 = time.time()
    out_fp = os.path.join(E4_RUNS_DIR, f"e4_{date_str}.json")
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
        (pl.col("date") == date_str) & pl.col("stream_key").is_in(["effort_res_el15_fb25_p340_clv55"])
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

    def _p_pt(sk, fam): return pt_preds.get((sk, fam), {}).get(date_str)

    atr_rule_by_job: Dict[str, str] = {}
    sim_pt.filter_pass_row = lambda exp_id, row, dte: _passes_dyn_atr(row, dte, atr_rule_by_job[exp_id])
    sim_pt.compute_precision_option_params = _compute_e4_params
    sim_pt._check_dyn_time_exits_pt = _check_dyn_time_m2

    jobs = [
        ("E4_ER_DYN__FIXED_G0_STALL", "effort_res_el15_fb25_p340_clv55", "DYN_TIGHT", "FIXED_G0_STALL", None),
        ("E4_ER_DYN__HYBRID_G0_STALL", "effort_res_el15_fb25_p340_clv55", "DYN_TIGHT", "HYBRID_G0_STALL", _p_pt("effort_res_el15_fb25_p340_clv55", "REG_HGBR")),
        ("E4_ER_DYN__HYBRID_GRK_STALL", "effort_res_el15_fb25_p340_clv55", "DYN_TIGHT", "HYBRID_GRK_STALL", _p_pt("effort_res_el15_fb25_p340_clv55", "REG_HGBR")),
        ("E4_B1_DYN__FIXED_G0_STALL", "pole_unlock_er_25_25", "DYN_TIGHT", "FIXED_G0_STALL", None),
        ("E4_B1_DYN__HYBRID_G0_STALL", "pole_unlock_er_25_25", "DYN_TIGHT", "HYBRID_G0_STALL", _p_pt("pole_unlock_er_25_25", "REG_HGBR")),
        ("E4_B1_DYN__HYBRID_GRK_STALL", "pole_unlock_er_25_25", "DYN_TIGHT", "HYBRID_GRK_STALL", _p_pt("pole_unlock_er_25_25", "REG_HGBR")),
    ]

    day_res = {}
    for jid, sk, atr_r, rmode, pmap in jobs:
        atr_rule_by_job[jid] = atr_r
        spec = PrecisionExpSpec(exp_id=jid, title=jid, family="Engine4_Check", base_stream_key=sk, opt_scale=True)
        day_res[jid] = sim_pt.simulate_precision_day(
            bundle=bundle,
            exp_spec=spec,
            sig_rows_map=sig_by_sk.get(sk, {}),
            param_mode=rmode,
            scale_mode="G0_LINEAR",
            budget_inr=250_000,
            preds_map=pmap,
            base_strategy_cfg=base_cfg,
            track_names=tnames,
        )

    with open(out_fp, "w") as f:
        json.dump(day_res, f)
    del bundle, day_res
    gc.collect()
    return f"{date_str}: {len(jobs)} E4 jobs in {time.time() - t0:.1f}s"


def main():
    t0 = time.time()
    all_dates = OPTION_MAIN_DATES + BLIND_CONTROL_DATES
    with ProcessPoolExecutor(max_workers=4) as ex:
        for fut in as_completed([ex.submit(_worker_day, d) for d in all_dates]):
            print("[E4-CHECK]", fut.result(), flush=True)
    print(f"[E4-CHECK DONE] {time.time() - t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
