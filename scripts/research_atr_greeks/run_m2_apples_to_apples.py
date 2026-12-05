"""
Apples-to-Apples Verification for Manifest 2:
Fixes opt_scale=True (G0_LINEAR native option_convexity_scaling ENABLED) on FIXED baselines,
and tests TRUE Simple Option Scaling (G0_LINEAR targets & ratchets) + ML SL/Timeout (SL_ONLY_G0)!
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
from scripts.research_precision_timing.config import (
    BLIND_CONTROL_DATES,
    DATA_OUT_DIR as PT_DATA_DIR,
    OPT_CACHE_DIR as PT_OPT_DIR,
    OPTION_MAIN_DATES,
    PRIOR_DATA_DIR,
    PRIOR_OPT_CACHE_DIR,
    PrecisionExpSpec,
)
import scripts.research_precision_timing.sim_engine_precision as sim_pt
from scripts.research_atr_greeks.run_manifest2_sim import (
    M2_DATA_DIR,
    _check_dyn_time_m2,
    _passes_dyn_atr,
)

M2_G0_RUNS_DIR = os.path.join(M2_DATA_DIR, "runs_g0_check")
os.makedirs(M2_G0_RUNS_DIR, exist_ok=True)


def _compute_m2_g0_params(
    track_name: str,
    track_obj: Any,
    opp: Any,
    strike_info: Dict[str, Any],
    param_mode: str,
    scale_mode: str,
    pred: Optional[Dict[str, float]],
    dte_days: float,
) -> Dict[str, float]:
    # Pure G0_LINEAR Native (option_convexity_scaling enabled on BaseTrack!)
    if param_mode == "FIXED_G0" or pred is None:
        return {"use_native": 1.0, "timeout_scale": 1.0, "early_fp_sec": 0.0}

    # SL_ONLY_G0: Keeps EXACT production linear option scaling for targets & ratchets,
    # ONLY uses ML (REG_HGBR q80) + spread floor to set Stop-Loss + timeout + 600s Post Stall cutoff!
    spot = float(opp.trigger_price or 0.0)
    ask = float(strike_info["ask"])
    bid = float(strike_info["bid"])
    spread_pct = (ask - bid) / ask if (ask > 0.0 and bid > 0.0) else 0.02
    base_tgt = float(getattr(track_obj, "target_pct", 0.15) or 0.15)
    base_sl = float(getattr(track_obj, "sl_pct", 0.08) or 0.08)
    is_uncapped = bool(getattr(track_obj, "disable_target", False))
    lin_conv = compute_convexity_scale(spot, ask, getattr(track_obj, "option_scaling_cfg", None))
    sl_floor = max(0.035, min(0.12, spread_pct * 2.5))
    dyn_stall_sec = 600.0 if dte_days > 7.0 else 0.0

    pred_mae = float(pred["pred_mae_spot"])
    pred_t = float(pred["pred_time_sec"])
    scale_s = max(0.60, min(1.8, pred_mae / 0.0040))
    timeout_scale = max(0.5, min(2.2, pred_t / 600.0))

    eff_tgt = 0.0 if is_uncapped else max(0.04, min(1.20, base_tgt * lin_conv))
    eff_sl = max(sl_floor, min(0.25, base_sl * scale_s * max(0.75, min(1.25, lin_conv))))
    return {
        "use_native": 0.0,
        "target_pct": eff_tgt,
        "sl_pct": eff_sl,
        "conv_scale": lin_conv,  # Exact untouched native option_convexity_scaling!
        "timeout_scale": timeout_scale,
        "early_fp_sec": dyn_stall_sec,
    }


def _worker_day(date_str: str) -> str:
    t0 = time.time()
    out_fp = os.path.join(M2_G0_RUNS_DIR, f"m2_g0_{date_str}.json")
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

    def _p_pt(sk, fam): return pt_preds.get((sk, fam), {}).get(date_str)

    atr_rule_by_job: Dict[str, str] = {}
    sim_pt.filter_pass_row = lambda exp_id, row, dte: _passes_dyn_atr(row, dte, atr_rule_by_job[exp_id])
    sim_pt.compute_precision_option_params = _compute_m2_g0_params
    sim_pt._check_dyn_time_exits_pt = _check_dyn_time_m2

    jobs = [
        ("M2_ER_DYN_ATR_TIGHT__FIXED_G0", "effort_res_el15_fb25_p340_clv55", "DYN_TIGHT", "FIXED_G0", None),
        ("M2_TP_DYN_ATR_TIGHT__FIXED_G0", "tandem_prod_el10_fb25_p325_clv50", "DYN_TIGHT", "FIXED_G0", None),
        ("M2_B1_DYN_ATR_TIGHT__FIXED_G0", "pole_unlock_er_25_25", "DYN_TIGHT", "FIXED_G0", None),
        ("M2_B1_FIXED025__SL_ONLY_G0", "pole_unlock_er_25_25", "FIXED_025", "SL_ONLY_G0", _p_pt("pole_unlock_er_25_25", "REG_HGBR")),
        ("M2_B1_DYN_ATR_TIGHT__SL_ONLY_G0", "pole_unlock_er_25_25", "DYN_TIGHT", "SL_ONLY_G0", _p_pt("pole_unlock_er_25_25", "REG_HGBR")),
        ("M2_B2_FIXED025__SL_ONLY_G0", "hybrid_tp_er_25_25", "FIXED_025", "SL_ONLY_G0", _p_pt("hybrid_tp_er_25_25", "REG_HGBR")),
        ("M2_A1_NONE__SL_ONLY_G0", "effort_res_el15_fb25_p340_clv55", "NONE", "SL_ONLY_G0", _p_pt("effort_res_el15_fb25_p340_clv55", "REG_HGBR")),
    ]

    day_res = {}
    for jid, sk, atr_r, rmode, pmap in jobs:
        atr_rule_by_job[jid] = atr_r
        # opt_scale=True AND scale_mode="G0_LINEAR" guarantees exact production option_convexity_scaling!
        spec = PrecisionExpSpec(exp_id=jid, title=jid, family="Manifest2_G0", base_stream_key=sk, opt_scale=True)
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
    return f"{date_str}: {len(jobs)} G0 jobs in {time.time() - t0:.1f}s"


def main():
    t0 = time.time()
    all_dates = OPTION_MAIN_DATES + BLIND_CONTROL_DATES
    with ProcessPoolExecutor(max_workers=4) as ex:
        for fut in as_completed([ex.submit(_worker_day, d) for d in all_dates]):
            print("[M2-G0]", fut.result(), flush=True)
    print(f"[M2-G0 DONE] {time.time() - t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
