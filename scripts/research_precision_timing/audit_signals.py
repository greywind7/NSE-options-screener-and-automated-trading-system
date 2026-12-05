"""
Spot Signal Accuracy, Timing, Mover Earliness (1,217 FN-B Movers) & Blind Control Audit
for all Track A, B, and C experiments.
"""
from collections import defaultdict
import json
import os
import sys
from typing import Any, Dict
import numpy as np
import polars as pl

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)
os.chdir(ROOT_DIR)

from scripts.research_precision_timing.config import (
    BLIND_CONTROL_DATES,
    DATA_OUT_DIR,
    PRIOR_DATA_DIR,
    SPOT_TRAIN_DATES,
    compute_dte_days_causal,
    filter_pass_row,
    get_all_precision_experiments,
)


def _summarize_rows(rows, movers, e10_by_sd=None):
    n = len(rows)
    if n == 0:
        return {"n": 0}
    tp05 = sum(int(r.get("tp_05_03", 0)) for r in rows)
    tp03 = sum(int(r.get("tp_03_03", 0)) for r in rows)
    tpv = sum(int(r.get("vol_conf_win", 0)) for r in rows)
    fpv = n - tpv
    inv = sum(int(r.get("inv_15m", 0)) for r in rows)
    mfes = [float(r.get("mfe_30m", 0.0)) for r in rows]
    ts_wins = [float(r["t_to_move_start"]) for r in rows if int(r.get("tp_05_03", 0)) == 1 and float(r.get("t_to_move_start", -1)) >= 0]
    maes_pre = [float(r["mae_before_move"]) for r in rows if int(r.get("tp_05_03", 0)) == 1]

    out = {
        "n": n,
        "tp05": tp05,
        "tp05_pct": round(tp05 / n * 100.0, 2),
        "tp03_pct": round(tp03 / n * 100.0, 2),
        "tp_vol": tpv,
        "fp_vol": fpv,
        "vol_win_pct": round(tpv / n * 100.0, 2),
        "inv15_pct": round(inv / n * 100.0, 2),
        "med_mfe_pct": round(float(np.median(mfes)) * 100.0, 3),
        "win_med_t_start_s": round(float(np.median(ts_wins)), 1) if ts_wins else 0.0,
        "win_med_pre_mae_pct": round(float(np.median(maes_pre)) * 100.0, 3) if maes_pre else 0.0,
    }

    if movers is not None:
        by_sd = defaultdict(list)
        for r in rows:
            by_sd[(r["date"], r["symbol"], r["direction"])].append(float(r["timestamp"]))
        early = on_t = late = missed = 0
        dts = []
        vs_e10 = []
        for mv in movers:
            k = (mv["date"], mv["symbol"], mv["direction"])
            bts = float(mv["bar_start_ts"])
            ts_l = by_sd.get(k, [])
            best_dt = None
            for at in ts_l:
                dt = at - bts
                if -600.0 <= dt <= 900.0 and (best_dt is None or abs(dt) < abs(best_dt)):
                    best_dt = dt
            if best_dt is None:
                missed += 1
            elif best_dt < -60.0:
                early += 1; dts.append(best_dt)
            elif best_dt <= 300.0:
                on_t += 1; dts.append(best_dt)
            else:
                late += 1; dts.append(best_dt)

            if e10_by_sd is not None:
                c_sk = [at for at in ts_l if -600.0 <= (at - bts) <= 900.0]
                c_e10 = [at for at in e10_by_sd.get(k, []) if -600.0 <= (at - bts) <= 900.0]
                if c_sk and c_e10:
                    vs_e10.append(min(c_sk) - min(c_e10))

        caught = len(movers) - missed
        out.update({
            "movers_caught": caught,
            "movers_missed_fn": missed,
            "movers_caught_pct": round(caught / len(movers) * 100.0, 1),
            "movers_early": early,
            "movers_ontime": on_t,
            "movers_e_ot": early + on_t,
            "movers_e_ot_pct": round((early + on_t) / len(movers) * 100.0, 1),
            "movers_late": late,
            "movers_med_dt_s": round(float(np.median(dts)), 1) if dts else 0.0,
            "vs_e10_shared_n": len(vs_e10),
            "vs_e10_med_dt_s": round(float(np.median(vs_e10)), 1) if vs_e10 else 0.0,
            "vs_e10_mean_dt_s": round(float(np.mean(vs_e10)), 1) if vs_e10 else 0.0,
            "vs_e10_earlier5s_pct": round(sum(1 for x in vs_e10 if x < -5.0) / max(1, len(vs_e10)) * 100.0, 1) if vs_e10 else 0.0,
        })
    return out


def run_spot_signal_audit() -> Dict[str, Any]:
    df_p1 = pl.read_parquet(os.path.join(PRIOR_DATA_DIR, "part1b_all_signals.parquet")).filter(
        pl.col("stream_key").is_in(["e10_el15_fb25_p345_clv75", "effort_res_el15_fb25_p340_clv55", "tandem_prod_el10_fb25_p325_clv50"])
    ).to_dicts()
    df_bc = pl.read_parquet(os.path.join(DATA_OUT_DIR, "track_bc_signals.parquet")).to_dicts()
    df_blind = pl.read_parquet(os.path.join(DATA_OUT_DIR, "blind_control_signals.parquet")).to_dicts()
    movers = pl.read_parquet(os.path.join(PRIOR_DATA_DIR, "part1a_movers_fnb.parquet")).to_dicts()

    train_by_sk = defaultdict(list)
    for r in (df_p1 + df_bc):
        train_by_sk[r["stream_key"]].append(r)

    blind_by_sk_day = defaultdict(list)
    for r in df_blind:
        blind_by_sk_day[(r["stream_key"], r["date"])].append(r)

    e10_by_sd = defaultdict(list)
    for r in train_by_sk["e10_el15_fb25_p345_clv75"]:
        e10_by_sd[(r["date"], r["symbol"], r["direction"])].append(float(r["timestamp"]))

    dte_cache = {d: compute_dte_days_causal(d) for d in (SPOT_TRAIN_DATES + BLIND_CONTROL_DATES)}
    exps = get_all_precision_experiments()

    results = {"train_16d": {}, "blind_2026_12_03": {}, "blind_2026_12_04": {}}
    for sp in exps:
        rows_tr = [
            r for r in train_by_sk.get(sp.base_stream_key, [])
            if filter_pass_row(sp.exp_id, r, dte_cache[r["date"]])
        ]
        results["train_16d"][sp.exp_id] = _summarize_rows(rows_tr, movers, e10_by_sd)

        for d, key_out in (("2026-12-03", "blind_2026_12_03"), ("2026-12-04", "blind_2026_12_04")):
            rows_b = [
                r for r in blind_by_sk_day.get((sp.base_stream_key, d), [])
                if filter_pass_row(sp.exp_id, r, dte_cache[d])
            ]
            results[key_out][sp.exp_id] = _summarize_rows(rows_b, None, None)

    out_path = os.path.join(DATA_OUT_DIR, "spot_confusion_audit.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    print(f"[SPOT AUDIT SAVED] -> {out_path}", flush=True)
    return results


if __name__ == "__main__":
    run_spot_signal_audit()
