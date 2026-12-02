"""
Analyze 45 experiments x 8 clean sessions (2026-11-16..2026-11-26) and print complete stats + generate SIMULATION_HYPOTHESIS_REPORT.md.
"""
import json
import os
import sys
from typing import Any, Dict, List, Tuple
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_45_experiments as r45
from common.tracks.factory import get_enabled_track_names

DATES = r45.CLEAN_DATES
RESULTS_DIR = r45.RESULTS_DIR

PRE_EXPIRY_DATES = [d for d in DATES if d <= "2026-11-23"]
POST_EXPIRY_DATES = [d for d in DATES if d >= "2026-11-25"]

_v1_cur = get_enabled_track_names(track_profile="v1")
_v2_cur = get_enabled_track_names(track_profile="v2")
V1_TRACKS = _v1_cur + [
    t for t in [
        "fixed_target_ATM", "fixed_target_ITM", "fixed_target_OTM",
        "composite_shared_ATM", "composite_shared_ITM", "composite_shared_OTM",
    ] if t not in _v1_cur
]
V2_TRACKS = _v2_cur + [
    t for t in [
        "delta_scalp_ITM2", "gamma_runner_OTM2",
    ] if t not in _v2_cur
]
ALL_TRACKS = V1_TRACKS + [t for t in V2_TRACKS if t not in V1_TRACKS]

REGIMES = {
    "TREND": ["2026-11-17", "2026-11-18", "2026-11-19", "2026-11-20"],
    "CHOP": ["2026-11-16", "2026-11-25"],
    "EXPIRY": ["2026-11-23", "2026-11-26"],
}


def compute_max_dd(daily_pnls: List[float]) -> float:
    cum = 0.0
    peak = 0.0
    max_dd = 0.0
    for p in daily_pnls:
        cum += p
        if cum > peak:
            peak = cum
        dd = peak - cum
        if dd > max_dd:
            max_dd = dd
    return max_dd


def fmt_inr(v: float, signed: bool = False) -> str:
    if signed:
        sign = "+" if v >= 0 else "-"
        return f"{sign}₹{abs(v):,.0f}"
    return f"₹{v:,.0f}"


def fmt_k(v: float, signed: bool = True) -> str:
    sign = "+" if v >= 0 else "-"
    return f"{sign}{abs(v)/1000.0:.1f}k" if signed else f"{v/1000.0:.1f}k"


def load_all() -> Tuple[List[r45.ExpConfig], Dict[str, Dict[str, Any]]]:
    exps = r45.build_all_45_experiments()
    data_by_date: Dict[str, Dict[str, Any]] = {}
    for d in DATES:
        path = os.path.join(RESULTS_DIR, f"results_{d}.json")
        with open(path, "r", encoding="utf-8") as f:
            data_by_date[d] = json.load(f)
    return exps, data_by_date


def _compute_window_stats(
    exps: List[r45.ExpConfig],
    data: Dict[str, Dict[str, Any]],
    dates: List[str],
    active_tracks: List[str],
    active_v1: List[str],
    active_v2: List[str],
) -> List[Dict[str, Any]]:
    stats = []
    for e in exps:
        eid = e.exp_id
        opps = sum(data[d][eid]["opps"] for d in dates)
        p_daily, d_daily = [], []
        p_v1_daily, p_v2_daily = [], []
        d_v1_daily, d_v2_daily = [], []
        p_tr = p_w = p_be = p_l = 0
        d_tr = d_w = d_be = d_l = 0
        p_gp = p_brok = p_net = 0.0
        d_gp = d_brok = d_net = 0.0
        p_v1 = p_v2 = d_v1 = d_v2 = 0.0
        track_p = {tr: [] for tr in active_tracks}
        track_d = {tr: [] for tr in active_tracks}

        for dt in dates:
            pm = data[dt][eid]["modes"]["paper"]
            dm = data[dt][eid]["modes"]["paper_delayed"]
            dp = sum(pm[t]["net_pnl"] for t in active_tracks)
            dd_day = sum(dm[t]["net_pnl"] for t in active_tracks)
            dv1p = sum(pm[t]["net_pnl"] for t in active_v1)
            dv2p = sum(pm[t]["net_pnl"] for t in active_v2)
            dv1d = sum(dm[t]["net_pnl"] for t in active_v1)
            dv2d = sum(dm[t]["net_pnl"] for t in active_v2)
            p_daily.append(dp)
            d_daily.append(dd_day)
            p_v1_daily.append(dv1p)
            p_v2_daily.append(dv2p)
            d_v1_daily.append(dv1d)
            d_v2_daily.append(dv2d)
            p_v1 += dv1p
            p_v2 += dv2p
            d_v1 += dv1d
            d_v2 += dv2d
            for t in active_tracks:
                tp = pm[t]
                td = dm[t]
                p_tr += tp["trades"]; p_w += tp["wins"]; p_be += tp["bes"]; p_l += tp["losses"]
                p_gp += tp["gross_pnl"]; p_brok += tp["brokerage"]; p_net += tp["net_pnl"]
                d_tr += td["trades"]; d_w += td["wins"]; d_be += td["bes"]; d_l += td["losses"]
                d_gp += td["gross_pnl"]; d_brok += td["brokerage"]; d_net += td["net_pnl"]
                track_p[t].append(tp["net_pnl"])
                track_d[t].append(td["net_pnl"])

        stats.append({
            "exp": e,
            "opps": opps,
            "p_tr": p_tr, "d_tr": d_tr,
            "p_wr": (p_w / p_tr * 100.0) if p_tr else 0.0,
            "d_wr": (d_w / d_tr * 100.0) if d_tr else 0.0,
            "p_gp": p_gp, "p_brok": p_brok, "p_net": p_net,
            "d_gp": d_gp, "d_brok": d_brok, "d_net": d_net,
            "p_dd": compute_max_dd(p_daily), "d_dd": compute_max_dd(d_daily),
            "p_green": sum(1 for x in p_daily if x > 0),
            "d_green": sum(1 for x in d_daily if x > 0),
            "p_v1": p_v1, "p_v2": p_v2, "d_v1": d_v1, "d_v2": d_v2,
            "p_daily": dict(zip(dates, p_daily)),
            "d_daily": dict(zip(dates, d_daily)),
            "track_p": track_p,
            "track_d": track_d,
        })
    return stats


def _summarize_tracks(
    stats: List[Dict[str, Any]],
    active_tracks: List[str],
    n_days: int,
) -> List[Dict[str, Any]]:
    n_exps = len(stats)
    tr_rows = []
    for t in active_tracks:
        prof = "v1" if t in V1_TRACKS else "v2"
        p_tots, d_tots, p_dds, p_greens, d_greens, all_day_vals = [], [], [], [], [], []
        for r in stats:
            arr_p = r["track_p"][t]
            arr_d = r["track_d"][t]
            p_tots.append(sum(arr_p))
            d_tots.append(sum(arr_d))
            p_dds.append(compute_max_dd(arr_p))
            p_greens.append(sum(1 for x in arr_p if x > 0))
            d_greens.append(sum(1 for x in arr_d if x > 0))
            all_day_vals.extend(arr_p)
        tr_rows.append({
            "prof": prof, "track": t,
            "pos_p": sum(1 for x in p_tots if x > 0),
            "pos_d": sum(1 for x in d_tots if x > 0),
            "avg_p": float(np.mean(p_tots)),
            "med_p": float(np.median(p_tots)),
            "avg_d": float(np.mean(d_tots)),
            "min_p": float(min(p_tots)),
            "max_p": float(max(p_tots)),
            "avg_green": float(np.mean(p_greens)),
            "avg_green_d": float(np.mean(d_greens)),
            "avg_dd": float(np.mean(p_dds)),
            "max_dd": float(max(p_dds)),
            "worst_day": float(min(all_day_vals)),
            "best_day": float(max(all_day_vals)),
        })
    tr_rows.sort(key=lambda x: x["avg_p"], reverse=True)
    return tr_rows


def summarize() -> None:
    exps, data = load_all()
    sample_tracks = set(data[DATES[0]][exps[0].exp_id]["modes"]["paper"].keys())
    active_tracks = [t for t in ALL_TRACKS if t in sample_tracks] + [t for t in sorted(sample_tracks) if t not in ALL_TRACKS]
    active_v1 = [t for t in V1_TRACKS if t in sample_tracks]
    active_v2 = [t for t in V2_TRACKS if t in sample_tracks]

    windows = []
    if POST_EXPIRY_DATES:
        windows.append(("POST-EXPIRY (RANKING WINDOW)", POST_EXPIRY_DATES))
    if PRE_EXPIRY_DATES:
        windows.append(("PRE / NEAR-EXPIRY (VERIFICATION WINDOW)", PRE_EXPIRY_DATES))
    windows.append(("COMBINED FULL PERIOD", DATES))

    stats_by_label = {}
    for label, w_dates in windows:
        st = _compute_window_stats(exps, data, w_dates, active_tracks, active_v1, active_v2)
        stats_by_label[label] = (w_dates, st)

    # Primary sort key: Post-expiry Net P&L (Paper) when available
    post_key = "POST-EXPIRY (RANKING WINDOW)"
    post_by_id = {r["exp"].exp_id: r for r in stats_by_label.get(post_key, (DATES, []))[1]}
    pre_by_id = {r["exp"].exp_id: r for r in stats_by_label.get("PRE / NEAR-EXPIRY (VERIFICATION WINDOW)", (DATES, []))[1]}

    rank_dates, rank_stats = stats_by_label.get(post_key, stats_by_label["COMBINED FULL PERIOD"])
    rank_stats_sorted = sorted(rank_stats, key=lambda x: x["p_net"], reverse=True)
    n_days_r = len(rank_dates)
    n_exps = len(exps)

    print(f"=== POST-EXPIRY RANKED LEADERBOARD ({rank_dates[0]}..{rank_dates[-1]}, {n_days_r}d | {n_exps} EXPS | {len(active_tracks)} TRACKS) ===")
    for idx, r in enumerate(rank_stats_sorted, 1):
        eid = r["exp"].exp_id
        ret_dd = r["p_net"] / r["p_dd"] if r["p_dd"] > 0 else float("inf")
        pre_r = pre_by_id.get(eid)
        pre_str = f" | PreP={pre_r['p_net']:+9.0f} (G={pre_r['p_green']}/{len(PRE_EXPIRY_DATES)}, D={pre_r['d_net']:+9.0f})" if pre_r else ""
        print(
            f"{idx:2d}. {eid:<32s} | opps={r['opps']:4d} tr={r['p_tr']:5d} WR={r['p_wr']:4.1f}% Brok={r['p_brok']:8.0f} "
            f"| PostP={r['p_net']:+9.0f} (DD={r['p_dd']:7.0f}, G={r['p_green']}/{n_days_r}, R/D={ret_dd:4.1f}) "
            f"| PostD={r['d_net']:+9.0f} (DD={r['d_dd']:7.0f}){pre_str}"
        )

    print(f"\n=== TRACK CONSISTENCY RANKED BY POST-EXPIRY AVG PAPER PNL ({len(POST_EXPIRY_DATES)}d Post vs {len(PRE_EXPIRY_DATES)}d Pre Verification) ===")
    tr_post = _summarize_tracks(stats_by_label[post_key][1], active_tracks, len(POST_EXPIRY_DATES)) if POST_EXPIRY_DATES else []
    tr_pre_map = {x["track"]: x for x in (_summarize_tracks(stats_by_label["PRE / NEAR-EXPIRY (VERIFICATION WINDOW)"][1], active_tracks, len(PRE_EXPIRY_DATES)) if PRE_EXPIRY_DATES else [])}
    for idx, tr in enumerate(tr_post, 1):
        pre = tr_pre_map.get(tr["track"])
        pre_s = f" | Pre: AvgP={pre['avg_p']:+8.0f} AvgD={pre['avg_d']:+8.0f} Pos={pre['pos_p']}/{n_exps}" if pre else ""
        print(
            f"{idx:2d}. [{tr['prof']}] {tr['track']:<36s} | Post: Pos={tr['pos_p']:2d}/{n_exps}(D:{tr['pos_d']:2d}) "
            f"AvgP={tr['avg_p']:+8.0f} AvgD={tr['avg_d']:+8.0f} Grn={tr['avg_green']:.2f}/{len(POST_EXPIRY_DATES)} MaxDD={tr['max_dd']:7.0f}{pre_s}"
        )


if __name__ == "__main__":
    summarize()
