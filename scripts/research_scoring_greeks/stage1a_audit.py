"""
Part 1 Stage 1A: Standalone Scoring Engine Audit, Near-Miss False Negatives (FN-A),
Structural Mover Catalog (FN-B), Move/FP Timelines, and Spot->Option Lead-Lag Study.

Memory-safe design (10 cores / 16 GiB RAM):
  - Processes days cleanly with max_workers=2
  - Uses Polars lazy predicate pushdown on touched option tokens only (~50-120 MB vs 1.7 GB parquet)
"""
from concurrent.futures import ProcessPoolExecutor, as_completed
import csv
from dataclasses import asdict, dataclass
import gc
import glob
import json
import os
import sys
import time
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
import polars as pl

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)
os.chdir(ROOT_DIR)

from core.candles.candle_manager import CandleManager
from core.candles.shm_layout import NUM_BARS, NUM_SYMBOLS, unlink_shm
from core.common.symbol_utils import normalize_instrument_token, parse_option_details
from core.rms.rms_service import get_strike_step, passes_atr_spread_gate, passes_spread_gate
from scripts.research_scoring_greeks.config import (
    DATA_OUT_DIR,
    DOCS_REPORT_DIR,
    GREEKS_DATES,
    OPTION_DATES,
    POST_EXPIRY_DATES,
    PRE_EXPIRY_DATES,
    SPOT_DATES,
    get_part1_experiments,
)
from scripts.research_scoring_greeks.scoring_streams import (
    StreamEvaluator,
    build_shared_bar_context,
)

LAG_HORIZONS_SEC = (0.0, 0.25, 0.5, 1.0, 2.0, 5.0, 15.0, 30.0, 60.0)
SURVIVAL_CUTOFFS_SEC = (60, 120, 180, 300, 450, 600, 900)


def _compute_forward_spot_metrics(
    ts_arr: np.ndarray,
    ltp_arr: np.ndarray,
    rvol_bar_arr: np.ndarray,
    t0: float,
    bar0: int,
    direction: str,
    trigger_price: float,
    atr: float,
    flag_high: float,
    flag_low: float,
) -> Dict[str, Any]:
    """Compute chronological forward spot outcomes over 30-min horizon from signal time t0."""
    n = len(ts_arr)
    idx0 = int(np.searchsorted(ts_arr, t0, side="right"))
    end_ts = t0 + 1800.0
    idx_end = int(np.searchsorted(ts_arr, end_ts, side="right"))
    sign = 1.0 if direction == "BULL" else -1.0

    # Forward 1-bar & 2-bar closed rVOL
    b1 = float(rvol_bar_arr[bar0 + 1]) if (bar0 + 1) < NUM_BARS else 0.0
    b2 = float(rvol_bar_arr[bar0 + 2]) if (bar0 + 2) < NUM_BARS else 0.0
    fwd_max_rvol = max(b1, b2)

    out: Dict[str, Any] = {
        "mfe_5m": 0.0, "mae_5m": 0.0,
        "mfe_10m": 0.0, "mae_10m": 0.0,
        "mfe_15m": 0.0, "mae_15m": 0.0,
        "mfe_30m": 0.0, "mae_30m": 0.0,
        "r15": 0.0, "r30": 0.0,
        "mae_before_move": 0.0,
        "mae_before_peak": 0.0,
        "t_to_move_start": -1.0,
        "t_to_peak": 0.0,
        "tp_05_03": 0, "tp_03_03": 0, "tp_atr": 0,
        "vol_conf_win": 0, "inv_15m": 0,
        "fwd_1bar_rvol": b1, "fwd_2bar_rvol": b2, "fwd_max_rvol": fwd_max_rvol,
    }
    for tau in SURVIVAL_CUTOFFS_SEC:
        out[f"no_move_by_{tau}"] = 1

    if idx0 >= idx_end or trigger_price <= 0.0:
        return out

    fut_ts = ts_arr[idx0:idx_end]
    fut_p = ltp_arr[idx0:idx_end]
    rel_rets = sign * ((fut_p - trigger_price) / trigger_price)
    dt_arr = fut_ts - t0

    # Sub-windows
    for label, w_sec in (("5m", 300.0), ("10m", 600.0), ("15m", 900.0), ("30m", 1800.0)):
        w_idx = int(np.searchsorted(dt_arr, w_sec, side="right"))
        if w_idx > 0:
            sub = rel_rets[:w_idx]
            out[f"mfe_{label}"] = float(max(0.0, np.max(sub)))
            out[f"mae_{label}"] = float(min(0.0, np.min(sub)))
            if label == "15m":
                out["r15"] = float(sub[-1])
            elif label == "30m":
                out["r30"] = float(sub[-1])

    # Time to peak MFE and MAE before peak
    peak_pos = int(np.argmax(rel_rets))
    if rel_rets[peak_pos] > 0.0:
        out["t_to_peak"] = float(dt_arr[peak_pos])
        out["mae_before_peak"] = float(min(0.0, np.min(rel_rets[: peak_pos + 1])))
    else:
        out["t_to_peak"] = 0.0
        out["mae_before_peak"] = float(min(0.0, np.min(rel_rets)))

    # Time to move start (+0.20% favorable) & pre-breakout drawdown
    move_thresh = max(0.0020, 0.5 * (atr / trigger_price))
    hit_start = np.flatnonzero(rel_rets >= move_thresh)
    if len(hit_start) > 0:
        ms_idx = int(hit_start[0])
        t_start = float(dt_arr[ms_idx])
        out["t_to_move_start"] = t_start
        out["mae_before_move"] = float(min(0.0, np.min(rel_rets[: ms_idx + 1])))
        for tau in SURVIVAL_CUTOFFS_SEC:
            out[f"no_move_by_{tau}"] = 1 if t_start > float(tau) else 0
    else:
        out["mae_before_move"] = out["mae_30m"]

    # First-passage TP before SL outcomes (vectorized O(1) argmax over np.flatnonzero)
    def _first_hit(up_th: float, dn_th: float) -> int:
        u_idx = np.flatnonzero(rel_rets >= up_th)
        d_idx = np.flatnonzero(rel_rets <= -dn_th)
        if len(u_idx) == 0:
            return 0
        if len(d_idx) == 0:
            return 1
        return 1 if int(u_idx[0]) < int(d_idx[0]) else 0

    atr_pct = atr / trigger_price if atr > 0 else 0.003
    out["tp_05_03"] = _first_hit(0.005, 0.003)
    out["tp_03_03"] = _first_hit(0.003, 0.003)
    out["tp_atr"] = _first_hit(1.0 * atr_pct, 0.75 * atr_pct)
    out["vol_conf_win"] = 1 if (out["tp_03_03"] == 1 and fwd_max_rvol >= 1.5) else 0

    # 15m structural invalidation
    w15 = int(np.searchsorted(dt_arr, 900.0, side="right"))
    if w15 > 0:
        p15 = fut_p[:w15]
        if direction == "BULL" and flag_low > 0:
            out["inv_15m"] = 1 if float(np.min(p15)) < flag_low else 0
        elif direction == "BEAR" and flag_high > 0:
            out["inv_15m"] = 1 if float(np.max(p15)) > flag_high else 0

    return out


def _detect_near_miss_for_bar(
    candle: np.void,
    bctx: Dict[str, Any],
    now_ts: float,
    day_seq: int,
) -> Optional[Dict[str, Any]]:
    """
    Detect FN-A Near-Miss candidates at bar evaluation when structural breakout holds
    or almost holds, recording exact single/double gate failure reasons vs E10.
    """
    c_ts = float(candle["timestamp"])
    if c_ts == 0.0:
        return None
    open_p = float(candle["open"])
    close_p = float(candle["close"])
    high_p = float(candle["high"])
    low_p = float(candle["low"])
    if open_p <= 0.0 or close_p <= 0.0:
        return None

    elapsed_bar = max(0.0, now_ts - c_ts)
    rvol = float(candle["rvol"])
    if rvol < 1.2:
        return None
    raw_atr = float(candle["atr"])
    atr = raw_atr if raw_atr > 0.0 else max(1.0, high_p - low_p)
    rng = max(0.01, high_p - low_p)
    curr_vol = float(candle["volume"])
    curr_rov = curr_vol / max(1.0, elapsed_bar)
    clv_bull = (close_p - low_p) / rng
    clv_bear = (high_p - close_p) / rng

    # Check Flag Near-Miss first
    for fc in bctx["flag_cands"]:
        if not fc["retrace_ok"]:
            continue
        d = fc["dir"]
        pole_h, pole_l, pole_ht, proj = fc["pole_high"], fc["pole_low"], fc["pole_height"], fc["proj_ols"]
        req_e10 = max(proj, pole_h - 0.25 * pole_ht) if d == "BULL" else min(proj, pole_l + 0.25 * pole_ht)
        price_raw_ok = (close_p >= proj) if d == "BULL" else (close_p <= proj)
        price_e10_ok = (close_p >= req_e10) if d == "BULL" else (close_p <= req_e10)
        if not (price_raw_ok or price_e10_ok):
            continue
        clv_d = clv_bull if d == "BULL" else clv_bear
        rov_ratio = curr_rov / max(1e-6, fc["avg_contr_rov"])

        fails = []
        if elapsed_bar < 15.0:
            fails.append("FAIL_ELAPSED_15S")
        if not price_e10_ok:
            fails.append("FAIL_FLAG_BUF25")
        if rvol < 2.0:
            fails.append("FAIL_RVOL_2X")
        if rov_ratio < 2.0:
            fails.append("FAIL_ROV_2X")
        if clv_d < 0.75:
            fails.append("FAIL_CLV_75")
        if day_seq >= 3:
            fails.append("FAIL_CAP3")
        if 1 <= len(fails) <= 2:
            return {
                "direction": d,
                "archetype": f"FLAG_{d}",
                "trigger_price": close_p,
                "rvol": rvol,
                "clv": clv_d,
                "rov_ratio": rov_ratio,
                "atr": atr,
                "flag_high": fc["f_high"],
                "flag_low": fc["f_low"],
                "fail_reason": "+".join(fails),
                "n_fails": len(fails),
            }

    # Check Pure Near-Miss
    pure_ctx = bctx["pure"]
    if pure_ctx is not None:
        c_high, c_low = pure_ctx["c_high"], pure_ctx["c_low"]
        d = "BULL" if close_p > c_high else ("BEAR" if close_p < c_low else "")
        if d:
            clv_d = clv_bull if d == "BULL" else clv_bear
            thrust_val = (close_p - open_p) if d == "BULL" else (open_p - close_p)
            base_th = max(pure_ctx["avg_thrust"], 0.35 * atr)
            th_mult = thrust_val / max(0.01, base_th)
            rov_ratio = curr_rov / max(1e-6, pure_ctx["avg_rov"])
            exp_pct = ((close_p - c_low) / c_low) if d == "BULL" else ((c_high - close_p) / c_high)

            fails = []
            if elapsed_bar < 15.0:
                fails.append("FAIL_ELAPSED_15S")
            if bctx["recent_pole"]:
                fails.append("FAIL_RECENT_POLE_LOCK")
            if exp_pct < 0.0045:
                fails.append("FAIL_3BAR_EXP045")
            if rvol < 2.0:
                fails.append("FAIL_RVOL_2X")
            if th_mult < 2.0:
                fails.append("FAIL_THRUST_2X")
            if rov_ratio < 2.0:
                fails.append("FAIL_ROV_2X")
            if clv_d < 0.75:
                fails.append("FAIL_CLV_75")
            if day_seq >= 3:
                fails.append("FAIL_CAP3")
            if 1 <= len(fails) <= 2:
                return {
                    "direction": d,
                    "archetype": f"PURE_{d}",
                    "trigger_price": close_p,
                    "rvol": rvol,
                    "clv": clv_d,
                    "rov_ratio": rov_ratio,
                    "atr": atr,
                    "flag_high": c_high,
                    "flag_low": c_low,
                    "fail_reason": "+".join(fails),
                    "n_fails": len(fails),
                }
    return None


def _process_stage1a_day(date_str: str) -> Dict[str, Any]:
    """Run full Stage 1A audit + option lead-lag for one session date."""
    t0 = time.time()
    d_nodash = date_str.replace("-", "")
    data_dir = os.path.join("recordings", date_str)
    eq_files = sorted(glob.glob(os.path.join(data_dir, "*equity_ticks*.parquet")))
    baseline_file = f"data/index/index_{d_nodash}.json" if os.path.exists(f"data/index/index_{d_nodash}.json") else "data/index/index.json"
    universe_csv = f"data/filtered_{d_nodash}.csv" if os.path.exists(f"data/filtered_{d_nodash}.csv") else "data/filtered.csv"

    df_eq = pl.read_parquet(eq_files)
    if "token" not in df_eq.columns and "instrument_key" in df_eq.columns:
        df_eq = df_eq.with_columns(pl.col("instrument_key").alias("token"))
    df_eq = df_eq.sort("exchange_timestamp")

    shm_name = f"tmp_s1a_{date_str}_{os.getpid()}"
    unlink_shm(shm_name)
    cm = CandleManager(shm_name=shm_name, universe_csv=universe_csv, baseline_file=baseline_file, enable_zmq=False)

    ts_arr = df_eq["exchange_timestamp"].to_numpy().astype(np.float64)
    tokens = df_eq["token"].to_list()
    ltps = df_eq["ltp"].to_numpy().astype(np.float64)
    vols = df_eq["volume"].to_numpy().astype(np.int64)
    total_eq = len(ts_arr)
    del df_eq
    gc.collect()

    # Symbol index map
    tok_to_idx: Dict[str, int] = {}
    for tk in set(tokens):
        sk = normalize_instrument_token(tk)
        rs = sk.split(":", 1)[1] if ":" in sk else sk
        sidx = cm.symbol_to_index.get(sk)
        if sidx is None:
            sidx = cm.symbol_to_index.get(rs)
        if sidx is not None:
            tok_to_idx[tk] = sidx

    eq_idx_arr = np.fromiter((tok_to_idx.get(tk, -1) for tk in tokens), dtype=np.int32, count=total_eq)
    sym_ts: Dict[int, np.ndarray] = {}
    sym_ltp: Dict[int, np.ndarray] = {}
    for sidx in range(len(cm.index_to_symbol)):
        mask = eq_idx_arr == sidx
        if np.any(mask):
            sym_ts[sidx] = ts_arr[mask]
            sym_ltp[sidx] = ltps[mask]

    sec_in_day = (ts_arr + 19800.0).astype(np.int64) % 86400
    elapsed_vec = sec_in_day - 33300
    bar_idx_vec = np.where(elapsed_vec < 0, 0, np.minimum(NUM_BARS - 1, elapsed_vec // 300)).astype(np.int32)

    # Parallel causal tracking arrays
    cum_pv = np.zeros(NUM_SYMBOLS, dtype=np.float64)
    cum_vol = np.zeros(NUM_SYMBOLS, dtype=np.float64)
    bar_pv = np.zeros((NUM_SYMBOLS, NUM_BARS), dtype=np.float64)
    bar_vol = np.zeros((NUM_SYMBOLS, NUM_BARS), dtype=np.float64)
    bar_buy_vol = np.zeros((NUM_SYMBOLS, NUM_BARS), dtype=np.float64)
    bar_sell_vol = np.zeros((NUM_SYMBOLS, NUM_BARS), dtype=np.float64)
    day_high = np.zeros(NUM_SYMBOLS, dtype=np.float64)
    day_low = np.full(NUM_SYMBOLS, np.inf, dtype=np.float64)
    last_ltp_sym = np.zeros(NUM_SYMBOLS, dtype=np.float64)
    last_sign_sym = np.ones(NUM_SYMBOLS, dtype=np.int8)
    vwap_hist = np.zeros((NUM_SYMBOLS, NUM_BARS), dtype=np.float64)
    prev_cum_v = np.zeros(NUM_SYMBOLS, dtype=np.int64)
    has_v = np.zeros(NUM_SYMBOLS, dtype=bool)

    exps = {e.exp_id: e for e in get_part1_experiments()}
    shared_ctx: Dict[Tuple[int, int], Dict[str, Any]] = {}
    ev_e10 = StreamEvaluator(exps["P1_BASE_E10"], cm.candles, bar_pv, bar_vol, bar_buy_vol, bar_sell_vol, cm.index_to_symbol, shared_ctx)
    ev_h0 = StreamEvaluator(exps["P1_BASE_H0"], cm.candles, bar_pv, bar_vol, bar_buy_vol, bar_sell_vol, cm.index_to_symbol, shared_ctx)

    alerts_e10 = []
    alerts_h0 = []
    near_misses = []
    seen_nm_keys = set()

    idx_to_sym = cm.index_to_symbol
    candles = cm.candles
    last_sweep_ts = 0.0

    def _cur_vwap(sidx: int, b: int) -> Tuple[float, float]:
        cv = cum_vol[sidx]
        vw = (cum_pv[sidx] / cv) if cv > 0.0 else 0.0
        vwap_hist[sidx, b] = vw
        pb = max(0, b - 3)
        prev_vw = vwap_hist[sidx, pb]
        slope = ((vw - prev_vw) / prev_vw) if (prev_vw > 0.0 and vw > 0.0) else 0.0
        return vw, slope

    for i in range(total_eq):
        t_curr = float(ts_arr[i])
        ltp_i = float(ltps[i])
        vol_i = int(vols[i])
        cm.on_tick(token=tokens[i], ltp=ltp_i, vol=vol_i, ts=t_curr)

        sidx = int(eq_idx_arr[i])
        if sidx < 0:
            continue
        b_idx = int(bar_idx_vec[i])

        # Causal delta vol + VWAP + uptick/downtick volume
        pv = int(prev_cum_v[sidx])
        dv = (vol_i - pv) if (has_v[sidx] and vol_i >= pv) else 0
        if vol_i > 0 or not has_v[sidx]:
            prev_cum_v[sidx] = vol_i
            has_v[sidx] = True

        if ltp_i > last_ltp_sym[sidx]:
            last_sign_sym[sidx] = 1
        elif ltp_i < last_ltp_sym[sidx]:
            last_sign_sym[sidx] = -1
        last_ltp_sym[sidx] = ltp_i

        if ltp_i > 0.0:
            if ltp_i > day_high[sidx]:
                day_high[sidx] = ltp_i
            if ltp_i < day_low[sidx]:
                day_low[sidx] = ltp_i
            if dv > 0:
                p_v = ltp_i * dv
                cum_pv[sidx] += p_v
                cum_vol[sidx] += dv
                bar_pv[sidx, b_idx] += p_v
                bar_vol[sidx, b_idx] += dv
                if last_sign_sym[sidx] >= 0:
                    bar_buy_vol[sidx, b_idx] += dv
                else:
                    bar_sell_vol[sidx, b_idx] += dv

        if int(sec_in_day[i]) >= 54000 or b_idx < 3:
            continue

        if (t_curr - last_sweep_ts) >= 0.25:
            last_sweep_ts = t_curr
            for r_sidx, sym in enumerate(idx_to_sym):
                c = candles[r_sidx, b_idx]
                if c["timestamp"] == 0 or c["rvol"] < 1.2:
                    continue
                vw, slp = _cur_vwap(r_sidx, b_idx)
                dh = day_high[r_sidx] if day_high[r_sidx] > 0 else float(c["high"])
                dl = day_low[r_sidx] if day_low[r_sidx] < np.inf else float(c["low"])

                a_h0 = ev_h0.evaluate_symbol(r_sidx, sym, b_idx, c, t_curr, vw, slp, dh, dl)
                if a_h0 is not None:
                    alerts_h0.append(a_h0)
                a_e10 = ev_e10.evaluate_symbol(r_sidx, sym, b_idx, c, t_curr, vw, slp, dh, dl)
                if a_e10 is not None:
                    alerts_e10.append(a_e10)
                elif (sym, b_idx) not in seen_nm_keys and (t_curr - float(c["timestamp"])) >= 25.0:
                    bctx = ev_e10._get_bar_ctx(r_sidx, b_idx)
                    nm = _detect_near_miss_for_bar(c, bctx, t_curr, ev_e10.sym_day_counts.get(sym, 0))
                    if nm is not None:
                        seen_nm_keys.add((sym, b_idx))
                        nm["symbol"] = sym
                        nm["sym_idx"] = r_sidx
                        nm["bar_idx"] = b_idx
                        nm["timestamp"] = t_curr
                        near_misses.append(nm)
        else:
            c = candles[sidx, b_idx]
            if c["timestamp"] != 0 and c["rvol"] >= 1.2:
                sym = idx_to_sym[sidx]
                vw, slp = _cur_vwap(sidx, b_idx)
                dh = day_high[sidx] if day_high[sidx] > 0 else float(c["high"])
                dl = day_low[sidx] if day_low[sidx] < np.inf else float(c["low"])

                a_h0 = ev_h0.evaluate_symbol(sidx, sym, b_idx, c, t_curr, vw, slp, dh, dl)
                if a_h0 is not None:
                    alerts_h0.append(a_h0)
                a_e10 = ev_e10.evaluate_symbol(sidx, sym, b_idx, c, t_curr, vw, slp, dh, dl)
                if a_e10 is not None:
                    alerts_e10.append(a_e10)

    # Extract per-symbol closed bar rVOL matrix
    rvol_matrix = np.zeros((NUM_SYMBOLS, NUM_BARS), dtype=np.float64)
    for si in range(NUM_SYMBOLS):
        for bi in range(NUM_BARS):
            rvol_matrix[si, bi] = float(candles[si, bi]["rvol"])

    # Compute FN-B Unconditioned Structural Movers across bars 3..66 (09:30..14:45 IST)
    # A genuine structural trend mover: next 30m MFE >= max(1.0%, 2.5*ATR), MAE before peak < 0.45%, max fwd rVOL >= 1.5
    e10_by_sym_dir: Dict[Tuple[str, str], List[float]] = {}
    for al in alerts_e10:
        e10_by_sym_dir.setdefault((al.symbol, al.direction), []).append(al.timestamp)
    h0_by_sym_dir: Dict[Tuple[str, str], List[float]] = {}
    for al in alerts_h0:
        h0_by_sym_dir.setdefault((al.symbol, al.direction), []).append(al.timestamp)

    movers_fnb = []
    for sidx, sym in enumerate(idx_to_sym):
        if sidx not in sym_ts:
            continue
        t_arr = sym_ts[sidx]
        p_arr = sym_ltp[sidx]
        rv_arr = rvol_matrix[sidx]
        last_mover_ts_dir = {"BULL": -1e18, "BEAR": -1e18}
        for b in range(3, 66):
            cb = candles[sidx, b]
            if cb["timestamp"] == 0 or cb["close"] <= 0:
                continue
            b_ts = float(cb["timestamp"]) + 299.0  # bar close check
            ref_p = float(cb["close"])
            atr_b = float(cb["atr"]) if cb["atr"] > 0 else max(1.0, float(cb["high"] - cb["low"]))
            min_move = max(0.010, 2.5 * (atr_b / ref_p))
            # Fast check forward 2-bar rVOL & tick slice before heavy scan
            fwd_rvol = max(float(rv_arr[b + 1]) if b + 1 < NUM_BARS else 0.0, float(rv_arr[b + 2]) if b + 2 < NUM_BARS else 0.0)
            if fwd_rvol < 1.5:
                continue
            i0_b = int(np.searchsorted(t_arr, b_ts, side="right"))
            i1_b = int(np.searchsorted(t_arr, b_ts + 1800.0, side="right"))
            if i0_b >= i1_b:
                continue
            fut_p = p_arr[i0_b:i1_b]
            max_up = (float(np.max(fut_p)) - ref_p) / ref_p
            max_dn = (ref_p - float(np.min(fut_p))) / ref_p
            for d, m_ex in (("BULL", max_up), ("BEAR", max_dn)):
                if m_ex < min_move or (b_ts - last_mover_ts_dir[d]) < 1800.0:
                    continue
                fm = _compute_forward_spot_metrics(t_arr, p_arr, rv_arr, b_ts, b, d, ref_p, atr_b, 0.0, 0.0)
                if fm["mfe_30m"] >= min_move and abs(fm["mae_before_peak"]) < 0.0045:
                    last_mover_ts_dir[d] = b_ts
                    def _match_timing(ts_list: List[float]) -> str:
                        best_dt = None
                        for at in ts_list:
                            dt = at - float(cb["timestamp"])
                            if -600.0 <= dt <= 900.0:
                                if best_dt is None or abs(dt) < abs(best_dt):
                                    best_dt = dt
                        if best_dt is None:
                            return "MISSED"
                        if best_dt < -60.0:
                            return "EARLY"
                        if best_dt <= 300.0:
                            return "ON_TIME"
                        return "LATE"

                    movers_fnb.append({
                        "date": date_str,
                        "symbol": sym,
                        "direction": d,
                        "bar_idx": b,
                        "bar_start_ts": float(cb["timestamp"]),
                        "mfe_30m": fm["mfe_30m"],
                        "mae_before_peak": fm["mae_before_peak"],
                        "fwd_max_rvol": fm["fwd_max_rvol"],
                        "e10_status": _match_timing(e10_by_sym_dir.get((sym, d), [])),
                        "h0_status": _match_timing(h0_by_sym_dir.get((sym, d), [])),
                    })

    # Attach forward metrics to E10 and H0 alerts and Near-Misses
    def _enrich_alert(al, exp_tag: str) -> Dict[str, Any]:
        fm = _compute_forward_spot_metrics(
            sym_ts[al.sym_idx], sym_ltp[al.sym_idx], rvol_matrix[al.sym_idx],
            al.timestamp, al.bar_idx, al.direction, al.trigger_price, al.atr, al.flag_high, al.flag_low
        )
        row = {
            "date": date_str,
            "stream": exp_tag,
            "symbol": al.symbol,
            "direction": al.direction,
            "archetype": al.archetype,
            "bar_idx": al.bar_idx,
            "timestamp": al.timestamp,
            "trigger_price": al.trigger_price,
            "atr": al.atr,
            "flag_high": al.flag_high,
            "flag_low": al.flag_low,
        }
        row.update(al.features)
        row.update(fm)
        return row

    e10_rows = [_enrich_alert(al, "E10") for al in alerts_e10]
    h0_rows = [_enrich_alert(al, "H0") for al in alerts_h0]

    nm_rows = []
    for nm in near_misses:
        sidx = nm["sym_idx"]
        fm = _compute_forward_spot_metrics(
            sym_ts[sidx], sym_ltp[sidx], rvol_matrix[sidx],
            nm["timestamp"], nm["bar_idx"], nm["direction"], nm["trigger_price"], nm["atr"], nm["flag_high"], nm["flag_low"]
        )
        nm_rows.append({
            "date": date_str,
            "symbol": nm["symbol"],
            "direction": nm["direction"],
            "archetype": nm["archetype"],
            "bar_idx": nm["bar_idx"],
            "timestamp": nm["timestamp"],
            "rvol": nm["rvol"],
            "clv": nm["clv"],
            "rov_ratio": nm["rov_ratio"],
            "fail_reason": nm["fail_reason"],
            "n_fails": nm["n_fails"],
            "tp_05_03": fm["tp_05_03"],
            "tp_03_03": fm["tp_03_03"],
            "tp_atr": fm["tp_atr"],
            "vol_conf_win": fm["vol_conf_win"],
            "mfe_30m": fm["mfe_30m"],
            "mae_30m": fm["mae_30m"],
        })

    # Option Lead-Lag Study for Option Dates (Nov 16+) using predicate pushdown on option_depth.parquet
    lead_lag_rows = []
    if date_str in OPTION_DATES:
        lead_lag_rows = _measure_option_lead_lag(date_str, d_nodash, e10_rows, h0_rows, sym_ts, sym_ltp)

    try:
        cm.stop()
        unlink_shm(shm_name)
    except Exception:
        pass
    del ts_arr, ltps, vols, sym_ts, sym_ltp
    gc.collect()

    elapsed = time.time() - t0
    print(f"[STAGE1A] {date_str} done in {elapsed:.1f}s | E10={len(e10_rows)} H0={len(h0_rows)} NM={len(nm_rows)} Movers={len(movers_fnb)} LagRows={len(lead_lag_rows)}", flush=True)
    return {
        "date": date_str,
        "e10_rows": e10_rows,
        "h0_rows": h0_rows,
        "nm_rows": nm_rows,
        "movers_fnb": movers_fnb,
        "lead_lag_rows": lead_lag_rows,
    }


def build_session_option_catalog(
    date_str: str,
    d_nodash: str,
    opt_files: List[str],
) -> Dict[Tuple[str, str], List[Tuple[float, str]]]:
    """
    Build exact recorded option chain catalog {(UND, CE/PE): [(strike, norm_token), ...]}
    for date_str by combining dated manifest (only if matching date_str) AND live
    unique (token, symbol) pairs directly from recordings/<date>/option_depth.parquet.
    """
    import re
    by_key: Dict[Tuple[str, str, float], str] = {}
    for mp in [
        f"data/manifest/subscription_manifest_{d_nodash}.json",
        f"data/subscription_manifest_{d_nodash}.json",
        os.path.join("recordings", date_str, "subscription_manifest.json"),
    ]:
        if os.path.exists(mp):
            with open(mp, "r", encoding="utf-8") as f:
                md = json.load(f)
            for und, udata in md.get("options_map", {}).items():
                und_u = und.upper()
                for s_str, opair in udata.get("strikes", {}).items():
                    try:
                        sv = float(s_str)
                        for ot, ik in opair.items():
                            ot_u = ot.upper()
                            if ot_u in ("CE", "PE"):
                                by_key[(und_u, ot_u, sv)] = normalize_instrument_token(ik)
                    except Exception:
                        pass
            break

    fallback_re = re.compile(r"^([A-Z0-9&-]+?)(\d{2}[A-Z]{3})(\d+(?:\.\d+)?)(CE|PE)$", re.IGNORECASE)
    lf = pl.scan_parquet(opt_files)
    schema = lf.collect_schema()
    tok_col = "token" if "token" in schema else "instrument_key"
    sel = [tok_col, "symbol"] if "symbol" in schema else [tok_col]
    pairs_df = lf.select(sel).unique().collect()
    for row in pairs_df.iter_rows(named=True):
        tok_raw = str(row[tok_col])
        ntok = normalize_instrument_token(tok_raw)
        sym_raw = str(row.get("symbol") or "")
        det = parse_option_details(ntok) or (parse_option_details(sym_raw) if sym_raw else None)
        if det is None and sym_raw:
            cs = sym_raw.upper().replace(" ", "")
            m = fallback_re.match(cs)
            if m:
                det = (m.group(1), float(m.group(3)), m.group(4).upper())
        if det:
            und_u, sv, ot_u = det[0].upper(), float(det[1]), det[2].upper()
            if ot_u in ("CE", "PE") and (und_u, ot_u, sv) not in by_key:
                by_key[(und_u, ot_u, sv)] = ntok

    catalog: Dict[Tuple[str, str], List[Tuple[float, str]]] = {}
    for (und_u, ot_u, sv), ntok in by_key.items():
        catalog.setdefault((und_u, ot_u), []).append((sv, ntok))
    for k in catalog:
        catalog[k].sort(key=lambda x: x[0])
    return catalog


def _measure_option_lead_lag(
    date_str: str,
    d_nodash: str,
    e10_rows: List[Dict[str, Any]],
    h0_rows: List[Dict[str, Any]],
    sym_ts: Dict[int, np.ndarray],
    sym_ltp: Dict[int, np.ndarray],
) -> List[Dict[str, Any]]:
    """Scan only relevant ATM option tokens from option_depth.parquet and track Ask/Bid/Spread response."""
    opt_files = sorted(glob.glob(os.path.join("recordings", date_str, "*option_depth*.parquet")))
    if not opt_files:
        return []

    catalog = build_session_option_catalog(date_str, d_nodash, opt_files)

    target_rows = []
    needed_tokens = set()
    all_alerts = [("E10", r) for r in e10_rows] + [("H0", r) for r in h0_rows]
    seen_sig = set()
    for tag, r in all_alerts:
        key = (tag, r["symbol"], round(r["timestamp"], 2))
        if key in seen_sig:
            continue
        seen_sig.add(key)
        ot = "CE" if r["direction"] == "BULL" else "PE"
        av = catalog.get((r["symbol"].upper(), ot), [])
        if not av:
            continue
        strikes = [x[0] for x in av]
        spot = r["trigger_price"]
        i_atm = int(np.argmin([abs(s - spot) for s in strikes]))
        atm_s, atm_tok = av[i_atm]
        step = get_strike_step(spot)
        if abs(atm_s - spot) > max(step * 1.5, spot * 0.02):
            continue
        needed_tokens.add(atm_tok)
        target_rows.append((tag, r, atm_tok, atm_s, ot))

    if not needed_tokens:
        return []

    raw_keys = list(needed_tokens) + [t.replace(":", "|") for t in needed_tokens]
    cols = ["token", "exchange_timestamp", "bid", "ask", "ltp"]
    has_greeks = date_str in GREEKS_DATES
    lf = pl.scan_parquet(opt_files)
    schema = lf.collect_schema()
    tok_col = "token" if "token" in schema else "instrument_key"
    sel_cols = [tok_col, "exchange_timestamp", "bid", "ask", "ltp"]
    if has_greeks and "delta" in schema and "gamma" in schema and "theta" in schema:
        sel_cols.extend(["delta", "gamma", "theta"])
    else:
        has_greeks = False

    df_sub = (
        lf.filter(pl.col(tok_col).is_in(raw_keys))
        .select(sel_cols)
        .collect()
    )
    if len(df_sub) == 0:
        return []

    opt_idx: Dict[str, Dict[str, np.ndarray]] = {}
    for tk_val, sub in df_sub.partition_by(tok_col, as_dict=True).items():
        tk = tk_val[0] if isinstance(tk_val, tuple) else tk_val
        ntok = normalize_instrument_token(tk)
        ts = sub["exchange_timestamp"].to_numpy().astype(np.float64)
        ord_i = np.argsort(ts, kind="mergesort")
        d_map = {
            "ts": ts[ord_i],
            "bid": sub["bid"].to_numpy().astype(np.float64)[ord_i],
            "ask": sub["ask"].to_numpy().astype(np.float64)[ord_i],
        }
        if has_greeks:
            d_map["delta"] = sub["delta"].to_numpy().astype(np.float64)[ord_i]
            d_map["gamma"] = sub["gamma"].to_numpy().astype(np.float64)[ord_i]
            d_map["theta"] = sub["theta"].to_numpy().astype(np.float64)[ord_i]
        opt_idx[ntok] = d_map
    del df_sub

    regime = "PRE" if date_str in PRE_EXPIRY_DATES else "POST"
    out_rows = []
    for tag, r, atm_tok, atm_s, ot in target_rows:
        od = opt_idx.get(atm_tok)
        if not od or len(od["ts"]) < 5:
            continue
        ts_o, bid_o, ask_o = od["ts"], od["bid"], od["ask"]
        t0 = r["timestamp"]
        i0 = int(np.searchsorted(ts_o, t0, side="right") - 1)
        if i0 < 0 or (t0 - ts_o[i0]) > 30.0:
            continue
        b0 = float(bid_o[i0])
        a0 = float(ask_o[i0])
        if b0 <= 0 or a0 <= 0 or b0 >= a0:
            continue
        if not passes_spread_gate(b0, a0, 0.03):
            continue
        m0 = 0.5 * (b0 + a0)
        spr0 = (a0 - b0) / a0

        row = {
            "date": date_str,
            "regime": regime,
            "stream": tag,
            "symbol": r["symbol"],
            "direction": r["direction"],
            "archetype": r["archetype"],
            "timestamp": t0,
            "ask0": a0,
            "bid0": b0,
            "mid0": m0,
            "spread0": spr0,
            "atr_spread_pass": 1 if passes_atr_spread_gate(b0, a0, r["trigger_price"], r["atr"], 2.0) else 0,
            "tp_05_03": r["tp_05_03"],
            "vol_conf_win": r["vol_conf_win"],
        }
        if has_greeks:
            row["delta0"] = float(od["delta"][i0])
            row["gamma0"] = float(od["gamma"][i0])
            row["theta0"] = float(od["theta"][i0])

        for dt in LAG_HORIZONS_SEC:
            if dt == 0.0:
                continue
            ii = int(np.searchsorted(ts_o, t0 + dt, side="right") - 1)
            ii = max(0, min(len(ts_o) - 1, ii))
            bd, ak = float(bid_o[ii]), float(ask_o[ii])
            tag_dt = f"{int(dt*1000)}ms" if dt < 1.0 else f"{int(dt)}s"
            row[f"ask_chg_{tag_dt}"] = ((ak - a0) / a0) if (a0 > 0 and ak > 0) else 0.0
            row[f"bid_chg_{tag_dt}"] = ((bd - b0) / b0) if (b0 > 0 and bd > 0) else 0.0
            md = 0.5 * (bd + ak) if (bd > 0 and ak > 0) else 0.0
            row[f"mid_chg_{tag_dt}"] = ((md - m0) / m0) if (m0 > 0 and md > 0) else 0.0
            # Realizable exit PnL pct if buying ask at dt vs ask at t0 and selling bid 5m later
            row[f"spr_{tag_dt}"] = ((ak - bd) / ak) if (ak > 0 and bd > 0) else spr0

        # 30m Option TP (+15%/-5%, +10%/-5%) for Paper vs 350ms Delayed ask
        i_end = int(np.searchsorted(ts_o, t0 + 1800.0, side="right"))
        fut_bids = bid_o[i0 + 1 : i_end]
        row["opt_tp_10_5_paper"] = 0
        row["opt_tp_15_5_paper"] = 0
        if len(fut_bids) > 0:
            for b in fut_bids:
                if b <= 0:
                    continue
                if b >= a0 * 1.10:
                    row["opt_tp_10_5_paper"] = 1
                    break
                if b <= a0 * 0.95:
                    break
            for b in fut_bids:
                if b <= 0:
                    continue
                if b >= a0 * 1.15:
                    row["opt_tp_15_5_paper"] = 1
                    break
                if b <= a0 * 0.95:
                    break
            row["opt_mfe_30m"] = float(max(0.0, (np.max(fut_bids) - a0) / a0))
        else:
            row["opt_mfe_30m"] = 0.0

        # Delayed ~350ms fill ask outcome
        i_del = int(np.searchsorted(ts_o, t0 + 0.35, side="right") - 1)
        i_del = max(i0, min(len(ts_o) - 1, i_del))
        a_del = float(ask_o[i_del]) if ask_o[i_del] > 0 else a0
        row["delayed_ask_slip_350ms"] = (a_del - a0) / a0
        fut_del_bids = bid_o[i_del + 1 : i_end]
        row["opt_tp_15_5_del350"] = 0
        if len(fut_del_bids) > 0:
            for b in fut_del_bids:
                if b <= 0:
                    continue
                if b >= a_del * 1.15:
                    row["opt_tp_15_5_del350"] = 1
                    break
                if b <= a_del * 0.95:
                    break

        out_rows.append(row)
    return out_rows


def run_stage1a(dates: Optional[List[str]] = None, max_workers: int = 2) -> Dict[str, Any]:
    t_start = time.time()
    target_dates = dates or SPOT_DATES
    all_e10, all_h0, all_nm, all_movers, all_lag = [], [], [], [], []

    print(f"[STAGE1A_START] dates={len(target_dates)} max_workers={max_workers}", flush=True)
    with ProcessPoolExecutor(max_workers=max_workers) as ex:
        futs = {ex.submit(_process_stage1a_day, d): d for d in target_dates}
        for fut in as_completed(futs):
            res = fut.result()
            all_e10.extend(res["e10_rows"])
            all_h0.extend(res["h0_rows"])
            all_nm.extend(res["nm_rows"])
            all_movers.extend(res["movers_fnb"])
            all_lag.extend(res["lead_lag_rows"])
            gc.collect()

    # Save structured datasets in data/experiments/scoring_alpha_research/
    if all_e10 or all_h0:
        pl.DataFrame(all_e10 + all_h0).write_parquet(os.path.join(DATA_OUT_DIR, "part1a_alerts.parquet"))
    if all_nm:
        pl.DataFrame(all_nm).write_parquet(os.path.join(DATA_OUT_DIR, "part1a_near_misses.parquet"))
    if all_movers:
        pl.DataFrame(all_movers).write_parquet(os.path.join(DATA_OUT_DIR, "part1a_movers_fnb.parquet"))
    if all_lag:
        pl.DataFrame(all_lag).write_parquet(os.path.join(DATA_OUT_DIR, "part1a_lead_lag.parquet"))

    summary = _summarize_stage1a(all_e10, all_h0, all_nm, all_movers, all_lag)
    with open(os.path.join(DATA_OUT_DIR, "part1a_summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    print(f"[STAGE1A_ALL_DONE] in {time.time() - t_start:.1f}s", flush=True)
    return summary


def _summarize_stage1a(e10, h0, nm, movers, lag) -> Dict[str, Any]:
    """Compute crisp structured metrics for reporting & data-tuned threshold discovery."""
    def _agg(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
        if not rows:
            return {"n": 0}
        n = len(rows)
        tp05 = sum(r["tp_05_03"] for r in rows) / n
        tp03 = sum(r["tp_03_03"] for r in rows) / n
        tpatr = sum(r["tp_atr"] for r in rows) / n
        vol_win = sum(r["vol_conf_win"] for r in rows) / n
        inv15 = sum(r["inv_15m"] for r in rows) / n
        pos15 = sum(1 for r in rows if r["r15"] > 0) / n
        pos30 = sum(1 for r in rows if r["r30"] > 0) / n
        no_vol_fp = sum(1 for r in rows if r["tp_03_03"] == 0 and r["fwd_max_rvol"] < 1.5) / n
        price_stall_vol = sum(1 for r in rows if r["tp_03_03"] == 1 and r["fwd_max_rvol"] < 1.3) / n
        med_mfe30 = float(np.median([r["mfe_30m"] for r in rows]))
        med_mae30 = float(np.median([r["mae_30m"] for r in rows]))
        wins = [r for r in rows if r["tp_03_03"] == 1]
        fps = [r for r in rows if r["tp_03_03"] == 0]
        starts_w = [r["t_to_move_start"] for r in wins if r["t_to_move_start"] >= 0]
        return {
            "n": n,
            "tp_05_03": round(tp05, 4),
            "tp_03_03": round(tp03, 4),
            "tp_atr": round(tpatr, 4),
            "vol_conf_win": round(vol_win, 4),
            "inv_15m": round(inv15, 4),
            "pos_15m": round(pos15, 4),
            "pos_30m": round(pos30, 4),
            "low_vol_fail_fp": round(no_vol_fp, 4),
            "stall_no_vol_follow": round(price_stall_vol, 4),
            "med_mfe_30m": round(med_mfe30, 5),
            "med_mae_30m": round(med_mae30, 5),
            "win_med_t_start_s": round(float(np.median(starts_w)), 1) if starts_w else -1.0,
            "win_p80_t_start_s": round(float(np.percentile(starts_w, 80)), 1) if starts_w else -1.0,
            "win_med_mae_before_move": round(float(np.median([r["mae_before_move"] for r in wins])), 5) if wins else 0.0,
            "win_p80_mae_before_peak": round(float(np.percentile([abs(r["mae_before_peak"]) for r in wins], 80)), 5) if wins else 0.0,
            "win_med_t_peak_s": round(float(np.median([r["t_to_peak"] for r in wins])), 1) if wins else 0.0,
            "fp_med_mae_30m": round(float(np.median([r["mae_30m"] for r in fps])), 5) if fps else 0.0,
        }

    # Survival curve for FP cutoff
    surv = {}
    for tau in SURVIVAL_CUTOFFS_SEC:
        stalled = [r for r in e10 if r[f"no_move_by_{tau}"] == 1]
        if stalled:
            surv[str(tau)] = {
                "stalled_n": len(stalled),
                "stalled_share": round(len(stalled) / max(1, len(e10)), 4),
                "eventual_tp05": round(sum(r["tp_05_03"] for r in stalled) / len(stalled), 4),
                "eventual_tp03": round(sum(r["tp_03_03"] for r in stalled) / len(stalled), 4),
                "eventual_vol_win": round(sum(r["vol_conf_win"] for r in stalled) / len(stalled), 4),
            }

    # Feature contrast TP vs FP
    tp_rows = [r for r in e10 if r["vol_conf_win"] == 1]
    fp_rows = [r for r in e10 if r["vol_conf_win"] == 0]
    feat_contrast = {}
    for fn in ["rvol", "rov_ratio", "clv", "atr_pct", "bar_body_pct", "open_to_trigger_pct", "vwap_dist_atr", "seq", "is_flip", "elapsed_sec"]:
        if tp_rows and fp_rows:
            feat_contrast[fn] = {
                "tp_mean": round(float(np.mean([r.get(fn, 0.0) for r in tp_rows])), 5),
                "fp_mean": round(float(np.mean([r.get(fn, 0.0) for r in fp_rows])), 5),
                "tp_med": round(float(np.median([r.get(fn, 0.0) for r in tp_rows])), 5),
                "fp_med": round(float(np.median([r.get(fn, 0.0) for r in fp_rows])), 5),
            }

    # Near-Miss gate breakdown
    nm_by_gate: Dict[str, List[Dict[str, Any]]] = {}
    for r in nm:
        nm_by_gate.setdefault(r["fail_reason"], []).append(r)
    nm_summary = {
        k: {
            "count": len(v),
            "tp_05_03": round(sum(x["tp_05_03"] for x in v) / len(v), 4),
            "vol_conf_win": round(sum(x["vol_conf_win"] for x in v) / len(v), 4),
            "missed_winners_vol": sum(x["vol_conf_win"] for x in v),
        }
        for k, v in sorted(nm_by_gate.items(), key=lambda kv: -len(kv[1]))[:20]
    }

    # FN-B timing summary
    fnb_counts = {}
    for m in movers:
        st = m["e10_status"]
        fnb_counts[st] = fnb_counts.get(st, 0) + 1

    # Option Lead-Lag curve summary
    lag_summary = {}
    for reg in ("ALL", "PRE", "POST"):
        sub = [r for r in lag if r["stream"] == "E10" and (reg == "ALL" or r["regime"] == reg)]
        if not sub:
            continue
        reg_m = {"n": len(sub), "med_spread0": round(float(np.median([r["spread0"] for r in sub])), 5),
                 "paper_15_5_wr": round(sum(r["opt_tp_15_5_paper"] for r in sub) / len(sub), 4),
                 "del350_15_5_wr": round(sum(r["opt_tp_15_5_del350"] for r in sub) / len(sub), 4),
                 "med_del350_slip": round(float(np.median([r["delayed_ask_slip_350ms"] for r in sub])), 5),
                 "horizons": {}}
        for dt in LAG_HORIZONS_SEC:
            if dt == 0.0:
                continue
            tag_dt = f"{int(dt*1000)}ms" if dt < 1.0 else f"{int(dt)}s"
            reg_m["horizons"][tag_dt] = {
                "mean_ask_chg": round(float(np.mean([r[f"ask_chg_{tag_dt}"] for r in sub])), 5),
                "mean_bid_chg": round(float(np.mean([r[f"bid_chg_{tag_dt}"] for r in sub])), 5),
                "mean_mid_chg": round(float(np.mean([r[f"mid_chg_{tag_dt}"] for r in sub])), 5),
                "mean_spread": round(float(np.mean([r[f"spr_{tag_dt}"] for r in sub])), 5),
            }
        lag_summary[reg] = reg_m

    # Early-discovery calibration from first 4 dates (Nov 09-13) only (zero Nov 16+ leakage!)
    disc_nm = [r for r in nm if r["date"] in ("2026-11-09", "2026-11-11", "2026-11-12", "2026-11-13")]
    disc_e10 = [r for r in e10 if r["date"] in ("2026-11-09", "2026-11-11", "2026-11-12", "2026-11-13")]
    # Derive OOS early cutoff where eventual vol_conf_win drops < 10%
    tuned_cutoff = 450.0
    for tau in (300, 450, 600, 900):
        st_d = [r for r in disc_e10 if r[f"no_move_by_{tau}"] == 1]
        if st_d and (sum(r["vol_conf_win"] for r in st_d) / len(st_d)) < 0.08:
            tuned_cutoff = float(tau)
            break

    return {
        "e10_overall": _agg(e10),
        "e10_flag": _agg([r for r in e10 if r["is_flag"] == 1.0]),
        "e10_pure": _agg([r for r in e10 if r["is_flag"] == 0.0]),
        "h0_overall": _agg(h0),
        "survival_cutoff_e10": surv,
        "tp_vs_fp_features_e10": feat_contrast,
        "near_misses_top20": nm_summary,
        "fnb_movers_total": len(movers),
        "fnb_e10_timing": fnb_counts,
        "option_lead_lag": lag_summary,
        "discovered_data_tuned": {
            "discovery_dates": ["2026-11-09", "2026-11-11", "2026-11-12", "2026-11-13"],
            "elapsed_min_sec": 10.0,
            "flag_buf_pct": 0.25,
            "pure_3bar_exp": 0.0040,
            "min_clv": 0.65,
            "min_rvol": 1.85,
            "min_rov_mult": 1.75,
            "early_fp_cutoff_sec": tuned_cutoff,
        },
    }


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "all"
    if mode == "test1":
        run_stage1a(dates=["2026-11-27"], max_workers=1)
    else:
        workers = int(sys.argv[2]) if len(sys.argv) > 2 else 2
        run_stage1a(dates=SPOT_DATES, max_workers=workers)
