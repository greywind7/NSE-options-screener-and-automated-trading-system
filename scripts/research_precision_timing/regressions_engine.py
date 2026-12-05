"""
Causal Walk-Forward Regression Fitting Engine for Precision Timing Suite:
  - Trains strictly on dates <= 2026-12-02 (ZERO Dec 03-04 leakage!)
  - Fits REG_RIDGE and REG_HGBR separately per stream using expanding walk-forward CV
  - Freezes final <= 2026-12-02 model to generate blind out-of-sample predictions for Dec 03 & Dec 04
"""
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

from scripts.research_scoring_greeks.regressions import (
    FEATURE_COLS,
    RidgeModel,
    ShallowGBDT,
    extract_feature_matrix,
)
from scripts.research_precision_timing.config import (
    BLIND_CONTROL_DATES,
    DATA_OUT_DIR,
    PRIOR_DATA_DIR,
    SPOT_TRAIN_DATES,
)


def _fit_one_stream(rows_train: List[Dict[str, Any]], rows_blind: List[Dict[str, Any]], min_train_rows: int = 50):
    all_rows = rows_train + rows_blind
    dates = sorted(set(r["date"] for r in all_rows))
    X_all = extract_feature_matrix(all_rows)
    y_mfe = np.array([max(0.0, float(r.get("mfe_30m", 0.0))) for r in all_rows], dtype=np.float64)
    y_mae = np.array([max(0.0, abs(float(r.get("mae_before_peak", 0.0)))) for r in all_rows], dtype=np.float64)
    y_time = np.array([min(1800.0, max(120.0, float(r.get("t_to_peak", 600.0) or 600.0))) for r in all_rows], dtype=np.float64)
    is_win = np.array([int(r.get("tp_03_03", 0)) == 1 for r in all_rows], dtype=bool)
    date_arr = np.array([r["date"] for r in all_rows])
    blind_set = set(BLIND_CONTROL_DATES)

    families = ("REG_RIDGE", "REG_HGBR")
    oos_preds: Dict[str, List[Optional[Dict[str, float]]]] = {fam: [None] * len(all_rows) for fam in families}
    frozen_models: Optional[Dict[str, Tuple[Any, Any, Any]]] = None

    for d in dates:
        test_mask = date_arr == d
        test_indices = np.flatnonzero(test_mask)
        if d in blind_set:
            # Strictly frozen <= 2026-12-02 model for blind holdout!
            train_mask = np.isin(date_arr, SPOT_TRAIN_DATES)
        else:
            train_mask = date_arr < d

        n_tr = int(np.sum(train_mask))
        win_tr_mask = train_mask & is_win
        if n_tr < min_train_rows or int(np.sum(win_tr_mask)) < 20:
            def_mfe = float(np.median(y_mfe[train_mask])) if n_tr >= 10 else 0.0055
            def_mae = float(np.quantile(y_mae[win_tr_mask], 0.80)) if int(np.sum(win_tr_mask)) >= 10 else 0.0040
            def_t = float(np.median(y_time[win_tr_mask])) if int(np.sum(win_tr_mask)) >= 10 else 600.0
            for fam in families:
                for idx in test_indices:
                    oos_preds[fam][idx] = {
                        "pred_mfe_spot": def_mfe,
                        "pred_mae_spot": def_mae,
                        "pred_time_sec": def_t,
                        "is_model_oos": 0.0,
                    }
            continue

        X_tr = X_all[train_mask]
        X_te = X_all[test_mask]
        X_tr_w = X_all[win_tr_mask]

        if d in blind_set and frozen_models is not None:
            models = frozen_models
        else:
            m_r_mfe = RidgeModel(alpha=15.0).fit(X_tr, y_mfe[train_mask])
            m_r_mae = RidgeModel(alpha=15.0).fit(X_tr_w, y_mae[win_tr_mask])
            m_r_t = RidgeModel(alpha=15.0).fit(X_tr_w, y_time[win_tr_mask])

            m_h_mfe = ShallowGBDT(n_estimators=24, max_depth=3, lr=0.12, min_leaf=20, tau=None).fit(X_tr, y_mfe[train_mask])
            m_h_mae = ShallowGBDT(n_estimators=24, max_depth=3, lr=0.12, min_leaf=15, tau=0.80).fit(X_tr_w, y_mae[win_tr_mask])
            m_h_t = ShallowGBDT(n_estimators=20, max_depth=3, lr=0.12, min_leaf=15, tau=None).fit(X_tr_w, y_time[win_tr_mask])

            models = {
                "REG_RIDGE": (m_r_mfe, m_r_mae, m_r_t),
                "REG_HGBR": (m_h_mfe, m_h_mae, m_h_t),
            }
            if d in blind_set:
                frozen_models = models

        for fam, (mm, ma, mt) in models.items():
            pm = np.clip(mm.predict(X_te), 0.0020, 0.0350)
            pdd_raw = ma.predict(X_te)
            pdd = np.clip(pdd_raw * (1.5 if fam == "REG_RIDGE" else 1.0), 0.0015, 0.0150)
            pt = np.clip(mt.predict(X_te), 180.0, 1800.0)
            for k, idx in enumerate(test_indices):
                oos_preds[fam][idx] = {
                    "pred_mfe_spot": float(pm[k]),
                    "pred_mae_spot": float(pdd[k]),
                    "pred_time_sec": float(pt[k]),
                    "is_model_oos": 1.0,
                }

    # Index by (stream_key, date, local_idx)
    out_by_fam: Dict[str, Dict[str, Dict[int, Dict[str, float]]]] = {fam: {} for fam in families}
    metrics: Dict[str, Any] = {}
    for fam in families:
        oos_vals, oos_true, win_surv = [], [], []
        for idx, r in enumerate(all_rows):
            pr = oos_preds[fam][idx]
            if pr is None:
                continue
            out_by_fam[fam].setdefault(r["date"], {})[int(r["local_idx"])] = pr
            if r["date"] in SPOT_TRAIN_DATES and pr["is_model_oos"] >= 0.5:
                oos_vals.append(pr["pred_mfe_spot"])
                oos_true.append(float(y_mfe[idx]))
                if is_win[idx]:
                    win_surv.append(1.0 if float(y_mae[idx]) <= pr["pred_mae_spot"] else 0.0)
        corr = float(np.corrcoef(oos_vals, oos_true)[0, 1]) if len(oos_vals) > 20 and np.std(oos_vals) > 1e-9 else 0.0
        metrics[fam] = {
            "n_train_oos": len(oos_vals),
            "corr_oos": round(corr, 4),
            "win_sl_survival": round(float(np.mean(win_surv)) if win_surv else 0.0, 4),
        }
    return out_by_fam, metrics


def run_all_precision_regressions() -> None:
    t0 = time.time()
    out_pkl = os.path.join(DATA_OUT_DIR, "reg_preds.pkl")
    out_sum = os.path.join(DATA_OUT_DIR, "reg_summary.json")

    base_train = pl.read_parquet(os.path.join(PRIOR_DATA_DIR, "part1b_all_signals.parquet")).filter(
        pl.col("stream_key").is_in(["e10_el15_fb25_p345_clv75", "effort_res_el15_fb25_p340_clv55", "tandem_prod_el10_fb25_p325_clv50"])
    ).to_dicts()
    bc_train = pl.read_parquet(os.path.join(DATA_OUT_DIR, "track_bc_signals.parquet")).to_dicts()
    blind_rows = pl.read_parquet(os.path.join(DATA_OUT_DIR, "blind_control_signals.parquet")).to_dicts()

    train_by_sk: Dict[str, List[Dict[str, Any]]] = {}
    for r in (base_train + bc_train):
        train_by_sk.setdefault(r["stream_key"], []).append(r)

    blind_by_sk: Dict[str, List[Dict[str, Any]]] = {}
    for r in blind_rows:
        blind_by_sk.setdefault(r["stream_key"], []).append(r)

    preds_by_stream_fam: Dict[Tuple[str, str], Dict[str, Dict[int, Dict[str, float]]]] = {}
    summary: Dict[str, Any] = {}
    for sk in sorted(train_by_sk.keys()):
        out_fams, m = _fit_one_stream(train_by_sk[sk], blind_by_sk.get(sk, []))
        for fam, by_date in out_fams.items():
            preds_by_stream_fam[(sk, fam)] = by_date
        summary[sk] = m
        print(f"[REG] {sk:32s} | RIDGE r={m['REG_RIDGE']['corr_oos']:+.3f} slv={m['REG_RIDGE']['win_sl_survival']*100:.1f}% | HGBR r={m['REG_HGBR']['corr_oos']:+.3f} slv={m['REG_HGBR']['win_sl_survival']*100:.1f}%", flush=True)

    with open(out_pkl, "wb") as f:
        pickle.dump(preds_by_stream_fam, f, protocol=pickle.HIGHEST_PROTOCOL)
    with open(out_sum, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    print(f"[REG DONE] {time.time() - t0:.1f}s -> {out_pkl}", flush=True)


if __name__ == "__main__":
    run_all_precision_regressions()
