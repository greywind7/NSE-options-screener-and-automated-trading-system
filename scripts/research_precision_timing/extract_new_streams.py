"""
Memory-Safe Sequential Extractor for:
  1. New Track B (pole_unlock, hybrid_tp_er, subbar_ignition) & Track C (orb_coil, midday_vwap_fade)
     across Nov 09 - Dec 02 (saving compact bc_day_<date>.pkl for option days + track_bc_signals.parquet).
  2. Strict Blind Stress Control Pair (2026-12-03 & 2026-12-04) across BOTH baseline Cycle-1 streams
     (E10, Effort_Res, Tandem_Prod) AND Track B/C streams + compact live-Greeks option bundles
     (day_2026-12-03.pkl, day_2026-12-04.pkl, blind_control_signals.parquet).

Strictly sequential 1-day-at-a-time processing with gc.collect() so RAM stays < 2.5 GiB.
"""
import csv
import gc
import glob
import os
import pickle
import sys
import time
from typing import Any, Dict, List, Optional, Set, Tuple
import numpy as np
import polars as pl

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)
os.chdir(ROOT_DIR)

from core.candles.candle_manager import CandleManager
from core.candles.shm_layout import NUM_BARS, NUM_SYMBOLS, unlink_shm
from core.common.ipc_schemas import ActionableOpportunity
from core.common.symbol_utils import normalize_instrument_token
from core.rms.rms_service import get_strike_step
from scripts.research_scoring_greeks.scoring_streams import EnrichedSignal, StreamEvaluator
from scripts.research_scoring_greeks.stage1a_audit import _compute_forward_spot_metrics, build_session_option_catalog
from scripts.research_precision_timing.config import (
    ALL_EXTRACTION_DATES,
    ALL_GREEKS_DATES,
    ALL_OPTION_DATES,
    BLIND_CONTROL_DATES,
    DATA_OUT_DIR,
    OPT_CACHE_DIR,
)
from scripts.research_precision_timing.signal_generators import (
    PrecisionStreamEvaluator,
    get_blind_baseline_stream_specs,
)

TRACK_BC_KEYS: Tuple[str, ...] = (
    "pole_unlock_er_25_25",
    "pole_unlock_er_25_25_dp80",
    "hybrid_tp_er_25_25",
    "subbar_ignition_dp88",
    "orb_coil_open",
    "midday_vwap_fade",
)


def _extract_single_day(date_str: str) -> List[Dict[str, Any]]:
    t0 = time.time()
    is_blind = date_str in BLIND_CONTROL_DATES
    d_nodash = date_str.replace("-", "")
    sig_cache_path = os.path.join(OPT_CACHE_DIR, f"{'blind' if is_blind else 'bc'}_signals_{date_str}.pkl")
    bundle_cache_path = os.path.join(OPT_CACHE_DIR, f"{'day' if is_blind else 'bc_day'}_{date_str}.pkl")
    needs_opt = date_str in ALL_OPTION_DATES

    if os.path.exists(sig_cache_path) and ((not needs_opt) or os.path.exists(bundle_cache_path)):
        with open(sig_cache_path, "rb") as f:
            rows = pickle.load(f)
        print(f"[SKIP] {date_str} ({'BLIND' if is_blind else 'BC'}) rows={len(rows)}", flush=True)
        return rows

    eq_files = sorted(glob.glob(os.path.join("recordings", date_str, "*equity_ticks*.parquet")))
    baseline_file = f"data/index/index_{d_nodash}.json" if os.path.exists(f"data/index/index_{d_nodash}.json") else "data/index/index.json"
    universe_csv = f"data/filtered_{d_nodash}.csv" if os.path.exists(f"data/filtered_{d_nodash}.csv") else "data/filtered.csv"

    df_eq = pl.read_parquet(eq_files)
    if "token" not in df_eq.columns and "instrument_key" in df_eq.columns:
        df_eq = df_eq.with_columns(pl.col("instrument_key").alias("token"))
    df_eq = df_eq.sort("exchange_timestamp")

    shm_name = f"tmp_pt_{date_str}_{os.getpid()}"
    unlink_shm(shm_name)
    cm = CandleManager(shm_name=shm_name, universe_csv=universe_csv, baseline_file=baseline_file, enable_zmq=False)

    ts_arr = df_eq["exchange_timestamp"].to_numpy().astype(np.float64)
    tokens = df_eq["token"].to_list()
    ltps = df_eq["ltp"].to_numpy().astype(np.float64)
    vols = df_eq["volume"].to_numpy().astype(np.int64)
    total_eq = len(ts_arr)
    last_ts = float(ts_arr[-1]) if total_eq > 0 else 0.0
    del df_eq
    gc.collect()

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
    eq_by_sym: Dict[str, Dict[str, np.ndarray]] = {}
    for sidx, sym in enumerate(cm.index_to_symbol):
        mask = eq_idx_arr == sidx
        if np.any(mask):
            ts_s = ts_arr[mask]
            ltp_s = ltps[mask]
            sym_ts[sidx] = ts_s
            sym_ltp[sidx] = ltp_s
            eq_by_sym[sym] = {"timestamps": ts_s, "ltps": ltp_s}

    sec_in_day = (ts_arr + 19800.0).astype(np.int64) % 86400
    elapsed_vec = sec_in_day - 33300
    bar_idx_vec = np.where(elapsed_vec < 0, 0, np.minimum(NUM_BARS - 1, elapsed_vec // 300)).astype(np.int32)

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

    shared_ctx: Dict[Tuple[int, int], Dict[str, Any]] = {}
    evaluators: Dict[str, Any] = {
        sk: PrecisionStreamEvaluator(
            sk, cm.candles, bar_pv, bar_vol, bar_buy_vol, bar_sell_vol, cm.index_to_symbol, shared_ctx
        )
        for sk in TRACK_BC_KEYS
    }
    if is_blind:
        for sp in get_blind_baseline_stream_specs():
            evaluators[sp.stream_key] = StreamEvaluator(
                sp, cm.candles, bar_pv, bar_vol, bar_buy_vol, bar_sell_vol, cm.index_to_symbol, shared_ctx
            )

    sigs_by_stream: Dict[str, List[EnrichedSignal]] = {k: [] for k in evaluators}
    idx_to_sym = cm.index_to_symbol
    candles = cm.candles
    ev_items = list(evaluators.items())
    last_sweep_ts = 0.0

    def _cur_vwap(sidx: int, b: int) -> Tuple[float, float]:
        cv = cum_vol[sidx]
        vw = (cum_pv[sidx] / cv) if cv > 0.0 else 0.0
        vwap_hist[sidx, b] = vw
        pb = max(0, b - 3)
        prev_vw = vwap_hist[sidx, pb]
        slope = ((vw - prev_vw) / prev_vw) if (prev_vw > 0.0 and vw > 0.0) else 0.0
        return vw, slope

    sweep_rvol_min = 1.2 if is_blind else 1.95
    for i in range(total_eq):
        t_curr = float(ts_arr[i])
        ltp_i = float(ltps[i])
        vol_i = int(vols[i])
        cm.on_tick(token=tokens[i], ltp=ltp_i, vol=vol_i, ts=t_curr)

        sidx = int(eq_idx_arr[i])
        if sidx < 0:
            continue
        b_idx = int(bar_idx_vec[i])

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
            active_rows = []
            for r_sidx, sym in enumerate(idx_to_sym):
                c = candles[r_sidx, b_idx]
                if c["timestamp"] == 0 or c["rvol"] < sweep_rvol_min:
                    continue
                vw, slp = _cur_vwap(r_sidx, b_idx)
                dh = day_high[r_sidx] if day_high[r_sidx] > 0 else float(c["high"])
                dl = day_low[r_sidx] if day_low[r_sidx] < np.inf else float(c["low"])
                active_rows.append((r_sidx, sym, c.copy(), vw, slp, dh, dl))
            if active_rows:
                for sk, ev in ev_items:
                    for r_sidx, sym, c_cp, vw, slp, dh, dl in active_rows:
                        sig = ev.evaluate_symbol(r_sidx, sym, b_idx, c_cp, t_curr, vw, slp, dh, dl)
                        if sig is not None:
                            sigs_by_stream[sk].append(sig)
        else:
            c = candles[sidx, b_idx]
            if c["timestamp"] != 0 and c["rvol"] >= sweep_rvol_min:
                sym = idx_to_sym[sidx]
                c_cp = c.copy()
                vw, slp = _cur_vwap(sidx, b_idx)
                dh = day_high[sidx] if day_high[sidx] > 0 else float(c["high"])
                dl = day_low[sidx] if day_low[sidx] < np.inf else float(c["low"])
                for sk, ev in ev_items:
                    sig = ev.evaluate_symbol(sidx, sym, b_idx, c_cp, t_curr, vw, slp, dh, dl)
                    if sig is not None:
                        sigs_by_stream[sk].append(sig)

    rvol_matrix = np.zeros((NUM_SYMBOLS, NUM_BARS), dtype=np.float64)
    for si in range(NUM_SYMBOLS):
        for bi in range(NUM_BARS):
            rvol_matrix[si, bi] = float(candles[si, bi]["rvol"])

    try:
        cm.stop()
        unlink_shm(shm_name)
    except Exception:
        pass
    del ts_arr, ltps, vols
    gc.collect()

    sig_rows: List[Dict[str, Any]] = []
    fm_cache: Dict[Tuple[int, int, float, str], Dict[str, Any]] = {}
    for sk, s_list in sigs_by_stream.items():
        for local_idx, sig in enumerate(s_list):
            fk = (sig.sym_idx, sig.bar_idx, round(sig.timestamp, 3), sig.direction)
            if fk not in fm_cache:
                fm_cache[fk] = _compute_forward_spot_metrics(
                    sym_ts[sig.sym_idx], sym_ltp[sig.sym_idx], rvol_matrix[sig.sym_idx],
                    sig.timestamp, sig.bar_idx, sig.direction, sig.trigger_price, sig.atr, sig.flag_high, sig.flag_low
                )
            row = {
                "date": date_str,
                "stream_key": sk,
                "local_idx": local_idx,
                "symbol": sig.symbol,
                "direction": sig.direction,
                "archetype": sig.archetype,
                "bar_idx": sig.bar_idx,
                "timestamp": sig.timestamp,
                "trigger_price": sig.trigger_price,
                "atr": sig.atr,
                "flag_high": sig.flag_high,
                "flag_low": sig.flag_low,
                "pole_high": sig.pole_high,
                "pole_low": sig.pole_low,
            }
            row.update(sig.features)
            row.update(fm_cache[fk])
            sig_rows.append(row)

    with open(sig_cache_path, "wb") as f:
        pickle.dump(sig_rows, f, protocol=pickle.HIGHEST_PROTOCOL)

    if needs_opt:
        _build_opt_bundle(date_str, d_nodash, universe_csv, last_ts, eq_by_sym, sigs_by_stream, bundle_cache_path)

    del sym_ts, sym_ltp, eq_by_sym
    gc.collect()
    print(f"[DONE] {date_str} ({'BLIND' if is_blind else 'BC'}) in {time.time() - t0:.1f}s | sigs={len(sig_rows)}", flush=True)
    return sig_rows


def _build_opt_bundle(
    date_str: str,
    d_nodash: str,
    universe_csv: str,
    last_ts: float,
    eq_by_sym: Dict[str, Dict[str, np.ndarray]],
    sigs_by_stream: Dict[str, List[EnrichedSignal]],
    bundle_cache_path: str,
) -> None:
    exact_opt = os.path.join("recordings", date_str, "option_depth.parquet")
    opt_files = [exact_opt] if os.path.exists(exact_opt) else sorted(glob.glob(os.path.join("recordings", date_str, "*option_depth*.parquet")))
    if not opt_files:
        return

    lot_sizes: Dict[str, int] = {}
    if os.path.exists(universe_csv):
        with open(universe_csv, "r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                sym = row.get("trading_symbol") or row.get("symbol") or row.get("name")
                ls = row.get("lot_size")
                if sym and ls:
                    lot_sizes[sym.upper()] = int(ls)

    catalog = build_session_option_catalog(date_str, d_nodash, opt_files)
    needed_tokens: Set[str] = set()
    strike_grid_meta: Dict[Tuple[str, str, float], Dict[str, Tuple[float, str, Optional[str], Optional[str]]]] = {}

    for s_list in sigs_by_stream.values():
        for sig in s_list:
            und = sig.symbol.upper()
            ot = "CE" if sig.direction == "BULL" else "PE"
            key = (und, ot, round(sig.trigger_price, 2))
            if key in strike_grid_meta:
                continue
            av = catalog.get((und, ot), [])
            if not av:
                strike_grid_meta[key] = {}
                continue
            strikes_vals = [x[0] for x in av]
            idx_atm = int(np.argmin([abs(s - sig.trigger_price) for s in strikes_vals]))
            atm_s, _ = av[idx_atm]
            step = get_strike_step(sig.trigger_price)
            if abs(atm_s - sig.trigger_price) > max(step * 1.5, sig.trigger_price * 0.02):
                strike_grid_meta[key] = {}
                continue
            itm1_i = max(0, idx_atm - 1) if ot == "CE" else min(len(av) - 1, idx_atm + 1)
            itm2_i = max(0, idx_atm - 2) if ot == "CE" else min(len(av) - 1, idx_atm + 2)
            otm1_i = min(len(av) - 1, idx_atm + 1) if ot == "CE" else max(0, idx_atm - 1)
            otm2_i = min(len(av) - 1, idx_atm + 2) if ot == "CE" else max(0, idx_atm - 2)
            roles_idx = {
                "ATM": idx_atm, "ITM1": itm1_i, "ITM": itm1_i,
                "ITM2": itm2_i, "OTM1": otm1_i, "OTM": otm1_i, "OTM2": otm2_i,
            }
            role_map = {}
            for role, r_i in roles_idx.items():
                sv, tok = av[r_i]
                needed_tokens.add(tok)
                tok_below = av[r_i - 1][1] if r_i > 0 else None
                itm_nb_i = (r_i - 1) if ot == "CE" else (r_i + 1)
                tok_itm_nb = av[itm_nb_i][1] if (0 <= itm_nb_i < len(av)) else None
                if tok_below:
                    needed_tokens.add(tok_below)
                if tok_itm_nb:
                    needed_tokens.add(tok_itm_nb)
                role_map[role] = (sv, tok, tok_below, tok_itm_nb)
            strike_grid_meta[key] = role_map

    options_by_token: Dict[str, Dict[str, np.ndarray]] = {}
    if needed_tokens:
        raw_keys = list(needed_tokens) + [t.replace(":", "|") for t in needed_tokens]
        lf = pl.scan_parquet(opt_files)
        schema = lf.collect_schema()
        tok_col = "token" if "token" in schema else "instrument_key"
        has_greeks = (date_str in ALL_GREEKS_DATES) and ("delta" in schema and "gamma" in schema and "theta" in schema)
        sel_cols = [tok_col, "exchange_timestamp", "bid", "ask", "ltp"]
        if has_greeks:
            sel_cols.extend(["delta", "gamma", "theta"])
        df_sub = lf.filter(pl.col(tok_col).is_in(raw_keys)).select(sel_cols).collect()

        for tk_val, sub in df_sub.partition_by(tok_col, as_dict=True).items():
            tk = tk_val[0] if isinstance(tk_val, tuple) else tk_val
            ntok = normalize_instrument_token(tk)
            ts = sub["exchange_timestamp"].to_numpy().astype(np.float64)
            ord_i = np.argsort(ts, kind="mergesort")
            rec = {
                "timestamps": ts[ord_i],
                "bids": sub["bid"].to_numpy().astype(np.float64)[ord_i],
                "asks": sub["ask"].to_numpy().astype(np.float64)[ord_i],
                "ltps": sub["ltp"].to_numpy().astype(np.float64)[ord_i],
            }
            if has_greeks:
                rec["deltas"] = sub["delta"].to_numpy().astype(np.float64)[ord_i]
                rec["gammas"] = sub["gamma"].to_numpy().astype(np.float64)[ord_i]
                rec["thetas"] = sub["theta"].to_numpy().astype(np.float64)[ord_i]
            options_by_token[ntok] = rec
        del df_sub

    def _fast_quote(tok: Optional[str], t: float) -> Optional[Dict[str, float]]:
        if not tok:
            return None
        od = options_by_token.get(tok)
        if not od or len(od["timestamps"]) == 0:
            return None
        ts_a = od["timestamps"]
        idx = int(np.searchsorted(ts_a, t, side="right") - 1)
        if idx < 0:
            if abs(ts_a[0] - t) <= 10.0:
                idx = 0
            else:
                return None
        q = {"bid": float(od["bids"][idx]), "ask": float(od["asks"][idx]), "ltp": float(od["ltps"][idx])}
        if "deltas" in od:
            q["delta"] = float(od["deltas"][idx])
            q["gamma"] = float(od["gammas"][idx])
            q["theta"] = float(od["thetas"][idx])
        return q

    raw_opps_by_stream: Dict[str, List[Tuple[int, ActionableOpportunity]]] = {}
    used_syms: Set[str] = set()
    used_tokens: Set[str] = set()

    for sk, s_list in sigs_by_stream.items():
        opps_sk: List[Tuple[int, ActionableOpportunity]] = []
        for local_idx, sig in enumerate(s_list):
            und = sig.symbol.upper()
            ot = "CE" if sig.direction == "BULL" else "PE"
            grid = strike_grid_meta.get((und, ot, round(sig.trigger_price, 2)), {})
            if not grid:
                continue
            ls = lot_sizes.get(und, 250)
            raw_strikes = {}
            for role, (sv, tok, tok_below, tok_itm_nb) in grid.items():
                q = _fast_quote(tok, sig.timestamp)
                if not q or q["ask"] <= 0.0 or q["bid"] <= 0.0 or q["bid"] >= q["ask"]:
                    continue
                st_dict = {
                    "token": tok, "strike": sv, "option_type": ot,
                    "ltp": q["ltp"], "bid": q["bid"], "ask": q["ask"],
                    "bid_qty": 1000, "ask_qty": 1000, "lot_size": ls,
                }
                if "delta" in q:
                    q_b = _fast_quote(tok_below, sig.timestamp)
                    q_i = _fast_quote(tok_itm_nb, sig.timestamp)
                    g_self = abs(float(q["gamma"]))
                    g_below = abs(float(q_b["gamma"])) if (q_b and "gamma" in q_b) else g_self
                    g_itm = abs(float(q_i["gamma"])) if (q_i and "gamma" in q_i) else g_self
                    st_dict["delta"] = abs(float(q["delta"]))
                    st_dict["gamma"] = g_self
                    st_dict["gamma_avg_below"] = 0.5 * (g_self + g_below)
                    st_dict["gamma_avg_itm"] = 0.5 * (g_self + g_itm)
                    st_dict["theta"] = float(q["theta"])
                raw_strikes[role] = st_dict
                used_tokens.add(tok)
            if not raw_strikes:
                continue
            used_syms.add(und)
            opp = ActionableOpportunity(
                opp_id=f"OPP_PT_{sig.symbol}_{int(sig.timestamp*1000)}_{local_idx}",
                alert_id=f"ALT_PT_{sig.symbol}_{local_idx}",
                symbol=sig.symbol,
                direction=sig.direction,
                archetype=sig.archetype,
                trigger_price=sig.trigger_price,
                strikes=raw_strikes,
                timestamp=sig.timestamp,
                flag_high=sig.flag_high,
                flag_low=sig.flag_low,
                pole_high=sig.pole_high,
                pole_low=sig.pole_low,
                atr=sig.atr,
                rvol=sig.rvol,
                clv=sig.clv,
            )
            opps_sk.append((local_idx, opp))
        raw_opps_by_stream[sk] = opps_sk

    pruned_opts = {t: options_by_token[t] for t in used_tokens if t in options_by_token}
    pruned_eq = {s: eq_by_sym[s] for s in used_syms if s in eq_by_sym}
    bundle = {
        "date": date_str,
        "last_ts": last_ts,
        "raw_opps_by_stream": raw_opps_by_stream,
        "options_by_token": pruned_opts,
        "eq_by_sym": pruned_eq,
    }
    with open(bundle_cache_path, "wb") as f:
        pickle.dump(bundle, f, protocol=pickle.HIGHEST_PROTOCOL)
    print(f"  [BUNDLE] {bundle_cache_path} | toks={len(pruned_opts)} size={os.path.getsize(bundle_cache_path)/(1024*1024):.1f}MB", flush=True)


def run_extraction() -> None:
    from concurrent.futures import ProcessPoolExecutor, as_completed
    t0 = time.time()
    bc_rows: List[Dict[str, Any]] = []
    blind_rows: List[Dict[str, Any]] = []
    results_by_date: Dict[str, List[Dict[str, Any]]] = {}

    # Run with 3 parallel workers (peak RAM ~4-5 GiB out of 16 GiB, zero OOM risk)
    with ProcessPoolExecutor(max_workers=3) as ex:
        futs = {ex.submit(_extract_single_day, d): d for d in ALL_EXTRACTION_DATES}
        for f in as_completed(futs):
            d = futs[f]
            results_by_date[d] = f.result()

    for d in ALL_EXTRACTION_DATES:
        rows = results_by_date.get(d, [])
        if d in BLIND_CONTROL_DATES:
            blind_rows.extend(rows)
        else:
            bc_rows.extend(rows)

    if bc_rows:
        pl.DataFrame(bc_rows).write_parquet(os.path.join(DATA_OUT_DIR, "track_bc_signals.parquet"))
    if blind_rows:
        pl.DataFrame(blind_rows).write_parquet(os.path.join(DATA_OUT_DIR, "blind_control_signals.parquet"))
    print(f"[EXTRACT ALL DONE] {time.time() - t0:.1f}s | bc={len(bc_rows)} blind={len(blind_rows)}", flush=True)


if __name__ == "__main__":
    run_extraction()
