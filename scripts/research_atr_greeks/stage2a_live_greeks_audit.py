"""
Manifest 2 - Stage 2A: Empirical Verification of Leverage + Gamma Break-Even ATR_min
Across the 5 Live-Greeks Days (Nov 30 - Dec 02 fit/audit; Dec 03 - Dec 04 blind check).
Also prepares the causal Dec 04 regression predictions fit on <= Dec 03 (overnight retrain).
"""
import json
import math
import os
import pickle
import sys
import time
from typing import Any, Dict, List
import numpy as np
import polars as pl

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)
os.chdir(ROOT_DIR)

from scripts.research_scoring_greeks.regressions import RidgeModel, ShallowGBDT, extract_feature_matrix
from scripts.research_precision_timing.config import (
    BLIND_CONTROL_DATES,
    DATA_OUT_DIR as PT_DATA_DIR,
    GREEKS_MAIN_DATES,
    OPT_CACHE_DIR as PT_OPT_DIR,
    PRIOR_DATA_DIR,
    PRIOR_OPT_CACHE_DIR,
    SPOT_TRAIN_DATES,
)

M2_DATA_DIR = os.path.join(ROOT_DIR, "data", "experiments", "atr_dynamic_greeks")
os.makedirs(M2_DATA_DIR, exist_ok=True)


def solve_dynamic_atr_min(
    spot: float,
    ask: float,
    spread_pct: float,
    delta: float,
    gamma: float,
    theta_daily: float,
    h_margin: float = 0.012,
    m_mult: float = 1.25,
    hold_sec: float = 600.0,
) -> float:
    """
    Solve quadratic break-even spot ATR% needed for ATM option return to clear:
      H_eff = spread_pct + 0.0024 (statutory sell/fee wall) + h_margin + theta_hold/ask
    Formula: Omega*(m*ATR) + 0.5*Lambda_Gamma*(m*ATR)^2 = H_eff
    Falls back cleanly to H_eff / (m * Omega) when Gamma <= 0.
    """
    if spot <= 0.0 or ask <= 0.0 or delta <= 0.05:
        return 0.0025
    omega = (spot * delta) / ask
    theta_hold = abs(min(0.0, theta_daily)) * (hold_sec / 22500.0)
    h_eff = max(0.015, spread_pct + 0.0024 + h_margin + (theta_hold / ask))
    if gamma > 1e-7:
        lambda_g = (spot * spot * gamma) / ask
        disc = omega * omega + 2.0 * lambda_g * h_eff
        x = (-omega + math.sqrt(max(0.0, disc))) / max(1e-9, lambda_g)
        atr_min = x / max(0.25, m_mult)
    else:
        atr_min = h_eff / max(1e-9, m_mult * omega)
    return float(max(0.0010, min(0.0045, atr_min)))


def run_stage2a_audit() -> Dict[str, Any]:
    base_pq = pl.read_parquet(os.path.join(PRIOR_DATA_DIR, "part1b_all_signals.parquet")).filter(
        pl.col("stream_key").is_in(["effort_res_el15_fb25_p340_clv55", "tandem_prod_el10_fb25_p325_clv50", "e10_el15_fb25_p345_clv75"])
    ).to_dicts()
    bc_pq = pl.read_parquet(os.path.join(PT_DATA_DIR, "track_bc_signals.parquet")).to_dicts()
    blind_pq = pl.read_parquet(os.path.join(PT_DATA_DIR, "blind_control_signals.parquet")).to_dicts()

    row_idx: Dict[tuple, Dict[str, Any]] = {}
    for r in (base_pq + bc_pq + blind_pq):
        row_idx[(r["date"], r["stream_key"], int(r["local_idx"]))] = r

    records_by_split: Dict[str, List[Dict[str, Any]]] = {"fit_nov30_dec02": [], "blind_dec03": [], "blind_dec04": []}
    for d in GREEKS_MAIN_DATES + BLIND_CONTROL_DATES:
        split = "fit_nov30_dec02" if d in GREEKS_MAIN_DATES else ("blind_dec03" if d == "2026-12-03" else "blind_dec04")
        p_prior = os.path.join(PRIOR_OPT_CACHE_DIR, f"day_{d}.pkl")
        p_pt = os.path.join(PT_OPT_DIR, f"day_{d}.pkl")
        for pkl_path in (p_prior, p_pt):
            if not os.path.exists(pkl_path):
                continue
            with open(pkl_path, "rb") as f:
                b = pickle.load(f)
            for sk in ("effort_res_el15_fb25_p340_clv55", "tandem_prod_el10_fb25_p325_clv50", "pole_unlock_er_25_25"):
                for lidx, opp in b["raw_opps_by_stream"].get(sk, []):
                    sr = row_idx.get((d, sk, int(lidx)))
                    atm = (opp.strikes or {}).get("ATM")
                    if sr is None or not atm:
                        continue
                    spot = float(opp.trigger_price or 0.0)
                    ask = float(atm.get("ask", 0.0) or 0.0)
                    bid = float(atm.get("bid", 0.0) or 0.0)
                    delta = abs(float(atm.get("delta", 0.5) or 0.5))
                    gamma = max(0.0, float(atm.get("gamma", 0.0) or 0.0))
                    theta = float(atm.get("theta", 0.0) or 0.0)
                    if spot <= 0 or ask <= 0:
                        continue
                    sp_pct = (ask - bid) / ask if bid > 0 else 0.015
                    omega = (spot * delta) / ask
                    lam_g = (spot * spot * gamma) / ask
                    # Exact theoretical ATM move on 1.0x ATR spot move
                    dS_atr = spot * float(sr["atr_pct"])
                    exp_opt_1atr = (delta * dS_atr + 0.5 * gamma * dS_atr * dS_atr) / ask
                    net_after_cost = exp_opt_1atr - (sp_pct + 0.0024)
                    # Realized 30m ATM option potential proxy using spot MFE_30m & live Greeks
                    dS_mfe = spot * max(0.0, float(sr["mfe_30m"]))
                    opt_mfe_pct = (delta * dS_mfe + 0.5 * gamma * dS_mfe * dS_mfe) / ask
                    opt_net_win = 1 if (opt_mfe_pct > (sp_pct + 0.015) and int(sr["inv_15m"]) == 0) else 0

                    req_atr_greeks = solve_dynamic_atr_min(spot, ask, sp_pct, delta, gamma, theta)
                    req_atr_lin = solve_dynamic_atr_min(spot, ask, sp_pct, delta, 0.0, theta)

                    records_by_split[split].append({
                        "date": d, "sk": sk, "rvol": float(sr["rvol"]), "atr_pct": float(sr["atr_pct"]),
                        "c_over_s": ask / spot, "spread_pct": sp_pct, "delta": delta, "gamma": gamma,
                        "omega": omega, "lam_g": lam_g, "net_1atr": net_after_cost,
                        "opt_mfe_pct": opt_mfe_pct, "opt_net_win": opt_net_win,
                        "req_atr_greeks": req_atr_greeks, "req_atr_lin": req_atr_lin,
                    })

    summary: Dict[str, Any] = {}
    for split, recs in records_by_split.items():
        if not recs:
            continue
        arr_atr = np.array([r["atr_pct"] for r in recs])
        arr_om = np.array([r["omega"] for r in recs])
        arr_req_g = np.array([r["req_atr_greeks"] for r in recs])
        arr_req_l = np.array([r["req_atr_lin"] for r in recs])
        arr_win = np.array([r["opt_net_win"] for r in recs])
        arr_mfe = np.array([r["opt_mfe_pct"] for r in recs])
        arr_rvol = np.array([r["rvol"] for r in recs])

        # Bucket comparison: High Omega (cheap/high-delta) vs Low Omega (expensive/slow) when rVOL >= 2.5
        mask_rv = arr_rvol >= 2.5
        q_om = np.median(arr_om[mask_rv])
        pass_stat = mask_rv & (arr_atr >= 0.0025)
        pass_dyn = mask_rv & (arr_atr >= arr_req_g)
        pass_lin = mask_rv & (arr_atr >= arr_req_l)
        summary[split] = {
            "n": len(recs),
            "med_c_over_s": round(float(np.median([r["c_over_s"] for r in recs])), 4),
            "med_omega": round(float(np.median(arr_om)), 2),
            "med_req_atr_greeks": round(float(np.median(arr_req_g)) * 100.0, 3),
            "med_req_atr_lin": round(float(np.median(arr_req_l)) * 100.0, 3),
            "rv25_all_win_pct": round(float(np.mean(arr_win[mask_rv])) * 100.0, 2),
            "static_025_n": int(np.sum(pass_stat)),
            "static_025_win_pct": round(float(np.mean(arr_win[pass_stat])) * 100.0, 2),
            "static_025_med_mfe_pct": round(float(np.median(arr_mfe[pass_stat])) * 100.0, 2),
            "dyn_greeks_n": int(np.sum(pass_dyn)),
            "dyn_greeks_win_pct": round(float(np.mean(arr_win[pass_dyn])) * 100.0, 2),
            "dyn_greeks_med_mfe_pct": round(float(np.median(arr_mfe[pass_dyn])) * 100.0, 2),
            "dyn_lin_n": int(np.sum(pass_lin)),
            "dyn_lin_win_pct": round(float(np.mean(arr_win[pass_lin])) * 100.0, 2),
            "high_omega_lt025_win_pct": round(float(np.mean(arr_win[mask_rv & (arr_om >= q_om) & (arr_atr < 0.0025)])) * 100.0, 2) if np.any(mask_rv & (arr_om >= q_om) & (arr_atr < 0.0025)) else 0.0,
            "low_omega_lt025_win_pct": round(float(np.mean(arr_win[mask_rv & (arr_om < q_om) & (arr_atr < 0.0025)])) * 100.0, 2) if np.any(mask_rv & (arr_om < q_om) & (arr_atr < 0.0025)) else 0.0,
        }

    with open(os.path.join(M2_DATA_DIR, "stage2a_live_greeks_audit.json"), "w") as f:
        json.dump(summary, f, indent=2)
    print(json.dumps(summary, indent=2))
    return summary


def build_dec04_causal_preds() -> None:
    """
    Re-fit REG_RIDGE & REG_HGBR strictly on date <= 2026-12-03 (including Dec 03 overnight)
    to predict 2026-12-04 out-of-sample cleanly alongside the frozen <= Dec 02 model.
    """
    base_pq = pl.read_parquet(os.path.join(PRIOR_DATA_DIR, "part1b_all_signals.parquet")).filter(
        pl.col("stream_key").is_in(["e10_el15_fb25_p345_clv75", "effort_res_el15_fb25_p340_clv55", "tandem_prod_el10_fb25_p325_clv50"])
    ).to_dicts()
    bc_pq = pl.read_parquet(os.path.join(PT_DATA_DIR, "track_bc_signals.parquet")).to_dicts()
    blind_pq = pl.read_parquet(os.path.join(PT_DATA_DIR, "blind_control_signals.parquet")).to_dicts()

    train_up_to_dec03: Dict[str, List[Dict[str, Any]]] = {}
    dec04_rows: Dict[str, List[Dict[str, Any]]] = {}
    for r in (base_pq + bc_pq + blind_pq):
        sk = r["stream_key"]
        if r["date"] <= "2026-12-03":
            train_up_to_dec03.setdefault(sk, []).append(r)
        elif r["date"] == "2026-12-04":
            dec04_rows.setdefault(sk, []).append(r)

    dec04_preds: Dict[tuple, Dict[int, Dict[str, float]]] = {}
    for sk, tr_rows in sorted(train_up_to_dec03.items()):
        te_rows = dec04_rows.get(sk, [])
        if not te_rows or len(tr_rows) < 50:
            continue
        X_tr = extract_feature_matrix(tr_rows)
        X_te = extract_feature_matrix(te_rows)
        y_mfe = np.array([max(0.0, float(r.get("mfe_30m", 0.0))) for r in tr_rows], dtype=np.float64)
        y_mae = np.array([max(0.0, abs(float(r.get("mae_before_peak", 0.0)))) for r in tr_rows], dtype=np.float64)
        y_t = np.array([min(1800.0, max(120.0, float(r.get("t_to_peak", 600.0) or 600.0))) for r in tr_rows], dtype=np.float64)
        is_w = np.array([int(r.get("tp_03_03", 0)) == 1 for r in tr_rows], dtype=bool)
        if np.sum(is_w) < 20:
            continue

        models = {
            "REG_RIDGE": (
                RidgeModel(alpha=15.0).fit(X_tr, y_mfe),
                RidgeModel(alpha=15.0).fit(X_tr[is_w], y_mae[is_w]),
                RidgeModel(alpha=15.0).fit(X_tr[is_w], y_t[is_w]),
            ),
            "REG_HGBR": (
                ShallowGBDT(n_estimators=24, max_depth=3, lr=0.12, min_leaf=20, tau=None).fit(X_tr, y_mfe),
                ShallowGBDT(n_estimators=24, max_depth=3, lr=0.12, min_leaf=15, tau=0.80).fit(X_tr[is_w], y_mae[is_w]),
                ShallowGBDT(n_estimators=20, max_depth=3, lr=0.12, min_leaf=15, tau=None).fit(X_tr[is_w], y_t[is_w]),
            ),
        }
        for fam, (mm, ma, mt) in models.items():
            pm = np.clip(mm.predict(X_te), 0.0020, 0.0350)
            pdd = np.clip(ma.predict(X_te) * (1.5 if fam == "REG_RIDGE" else 1.0), 0.0015, 0.0150)
            pt = np.clip(mt.predict(X_te), 180.0, 1800.0)
            dec04_preds[(sk, fam)] = {
                int(te_rows[k]["local_idx"]): {
                    "pred_mfe_spot": float(pm[k]),
                    "pred_mae_spot": float(pdd[k]),
                    "pred_time_sec": float(pt[k]),
                    "is_model_oos": 1.0,
                }
                for k in range(len(te_rows))
            }
    with open(os.path.join(M2_DATA_DIR, "dec04_refit_preds.pkl"), "wb") as f:
        pickle.dump(dec04_preds, f, protocol=pickle.HIGHEST_PROTOCOL)
    print(f"[STAGE 2A] Saved Dec 04 overnight-refit preds for {len(dec04_preds)//2} streams.")


if __name__ == "__main__":
    run_stage2a_audit()
    build_dec04_causal_preds()
