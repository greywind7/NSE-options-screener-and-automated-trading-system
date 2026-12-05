"""
Aggregation and Diagnostic Summary Extractor for Precision Timing, Capital Compartments (50k-250k),
Selective Regressions, Live Greeks & Blind Control (Dec 03-04).
"""
from collections import defaultdict
import glob
import json
import math
import os
import sys
from typing import Any, Dict, List, Optional
import numpy as np

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)
os.chdir(ROOT_DIR)

from scripts.research_precision_timing.config import (
    ACCUSCORE_CORE_8,
    BLIND_CONTROL_DATES,
    BUDGET_TIERS,
    DATA_OUT_DIR,
    GREEKS_MAIN_DATES,
    OPTION_MAIN_DATES,
    POST_EXPIRY_DATES,
    PRE_EXPIRY_DATES,
    RUNS_DIR,
)


def load_all_sim_runs() -> Dict[str, Dict[str, Any]]:
    """Return merged {date_str: {job_key: record}} from all checkpoint JSONs in runs/."""
    merged: Dict[str, Dict[str, Any]] = defaultdict(dict)
    for fp in sorted(glob.glob(os.path.join(RUNS_DIR, "*.json"))):
        with open(fp, "r", encoding="utf-8") as f:
            d_map = json.load(f)
        for jk, rec in d_map.items():
            d = rec["date"]
            merged[d][jk] = rec
    return merged


def aggregate_config(
    runs_by_date: Dict[str, Dict[str, Any]],
    dates: List[str],
    jk: str,
    track_subset: Optional[frozenset] = None,
) -> Optional[Dict[str, Any]]:
    p_net = p_gross = p_brok = 0.0
    d_net = d_gross = d_brok = 0.0
    p_tr = p_w = p_be = d_tr = d_w = 0
    p_att = p_stv = d_att = d_stv = 0
    p_grn = d_grn = opps = 0
    p_peak = p_cum = p_dd = 0.0
    d_peak = d_cum = d_dd = 0.0
    daily_p: Dict[str, float] = {}
    daily_d: Dict[str, float] = {}
    budget = 250_000
    days_found = 0

    for d in sorted(dates):
        rec = runs_by_date.get(d, {}).get(jk)
        if not rec:
            continue
        days_found += 1
        budget = int(rec.get("budget", 250_000))
        opps += int(rec.get("opps", 0))
        pm = {k: v for k, v in rec["modes"].get("paper", {}).items() if (track_subset is None or k in track_subset)}
        dm = {k: v for k, v in rec["modes"].get("paper_delayed", {}).items() if (track_subset is None or k in track_subset)}

        dpn = sum(t["net_pnl"] for t in pm.values())
        dpg = sum(t["gross_pnl"] for t in pm.values())
        dpb = sum(t["brokerage"] for t in pm.values())
        ddn = sum(t["net_pnl"] for t in dm.values())
        ddg = sum(t["gross_pnl"] for t in dm.values())
        ddb = sum(t["brokerage"] for t in dm.values())

        daily_p[d] = dpn; daily_d[d] = ddn
        p_net += dpn; p_gross += dpg; p_brok += dpb
        d_net += ddn; d_gross += ddg; d_brok += ddb
        p_tr += sum(t["trades"] for t in pm.values())
        p_w += sum(t["wins"] for t in pm.values())
        p_be += sum(t["bes"] for t in pm.values())
        d_tr += sum(t["trades"] for t in dm.values())
        d_w += sum(t["wins"] for t in dm.values())
        p_att += sum(t.get("attempted", 0) for t in pm.values())
        p_stv += sum(t.get("starved", 0) for t in pm.values())
        d_att += sum(t.get("attempted", 0) for t in dm.values())
        d_stv += sum(t.get("starved", 0) for t in dm.values())
        if dpn > 0: p_grn += 1
        if ddn > 0: d_grn += 1
        p_cum += dpn; p_peak = max(p_peak, p_cum); p_dd = max(p_dd, p_peak - p_cum)
        d_cum += ddn; d_peak = max(d_peak, d_cum); d_dd = max(d_dd, d_peak - d_cum)

    if days_found == 0:
        return None
    n_trks = len(track_subset) if track_subset else 23
    tot_cap = float(budget * n_trks)
    return {
        "days": days_found,
        "opps": opps,
        "budget": budget,
        "n_tracks": n_trks,
        "p_trades": p_tr, "p_wins": p_w, "p_wr": round(p_w / max(1, p_tr) * 100.0, 1),
        "p_gross": round(p_gross, 2), "p_brok": round(p_brok, 2), "p_net": round(p_net, 2),
        "p_dd": round(p_dd, 2), "p_dd_pct": round(p_dd / tot_cap * 100.0, 2),
        "p_roic_pct": round(p_net / tot_cap * 100.0, 2),
        "p_grn": p_grn,
        "p_fee_pct": round((p_brok / p_gross * 100.0) if p_gross > 0 else 999.0, 1),
        "p_starved_pct": round((p_stv / max(1, p_att)) * 100.0, 1),
        "d_trades": d_tr, "d_wins": d_w, "d_wr": round(d_w / max(1, d_tr) * 100.0, 1),
        "d_gross": round(d_gross, 2), "d_brok": round(d_brok, 2), "d_net": round(d_net, 2),
        "d_dd": round(d_dd, 2), "d_dd_pct": round(d_dd / tot_cap * 100.0, 2),
        "d_roic_pct": round(d_net / tot_cap * 100.0, 2),
        "d_grn": d_grn,
        "d_ret_pct": round((d_net / p_net * 100.0) if p_net > 0 else 0.0, 1),
        "d_starved_pct": round((d_stv / max(1, d_att)) * 100.0, 1),
        "daily_p": daily_p,
        "daily_d": daily_d,
    }


def compute_trackwise_precision_matrix(
    runs_by_date: Dict[str, Dict[str, Any]],
    dates: List[str],
    job_keys: List[str],
    top_jk: Optional[str] = None,
) -> List[Dict[str, Any]]:
    sample_day = next((d for d in dates if d in runs_by_date and runs_by_date[d]), None)
    if not sample_day:
        return []
    sample_jk = next((jk for jk in job_keys if jk in runs_by_date[sample_day]), None)
    if not sample_jk:
        return []
    tracks = sorted(runs_by_date[sample_day][sample_jk]["modes"]["paper"].keys())
    n_days = max(1, len(dates))
    rows = []

    for tr in tracks:
        p_nets, d_nets = [], []
        p_wins_l, p_bes_l, p_tr_l = [], [], []
        p_grns, top1s, p_att_l, p_stv_l = [], [], [], []
        pos_p = pos_d = 0
        for jk in job_keys:
            pn_d, dn_d = [], []
            pw = pb = pt = pa = ps = 0
            for d in sorted(dates):
                rec = runs_by_date.get(d, {}).get(jk)
                if not rec: continue
                pm = rec["modes"]["paper"].get(tr)
                dm = rec["modes"]["paper_delayed"].get(tr)
                if pm:
                    pn_d.append(float(pm["net_pnl"]))
                    pw += int(pm["wins"]); pb += int(pm["bes"]); pt += int(pm["trades"])
                    pa += int(pm.get("attempted", 0)); ps += int(pm.get("starved", 0))
                if dm:
                    dn_d.append(float(dm["net_pnl"]))
            if not pn_d:
                continue
            sp, sd = sum(pn_d), sum(dn_d)
            p_nets.append(sp); d_nets.append(sd)
            if sp > 0: pos_p += 1
            if sd > 0: pos_d += 1
            p_wins_l.append(pw); p_bes_l.append(pb); p_tr_l.append(pt)
            p_att_l.append(pa); p_stv_l.append(ps)
            p_grns.append(sum(1 for x in pn_d if x > 0))
            pos_vals = [x for x in pn_d if x > 0]
            top1s.append((max(pos_vals) / sum(pos_vals)) if pos_vals else 1.0)

        if not p_nets:
            continue
        avg_p = float(np.mean(p_nets)); avg_d = float(np.mean(d_nets))
        avg_wins = float(np.mean(p_wins_l)); avg_tr = float(np.mean(p_tr_l))
        wr = (sum(p_wins_l) / max(1, sum(p_tr_l))) * 100.0
        avg_grn = float(np.mean(p_grns)); avg_top1 = float(np.mean(top1s)) * 100.0
        expect_tr = (avg_p / avg_tr) if avg_tr > 0 else 0.0
        starv_pct = (sum(p_stv_l) / max(1, sum(p_att_l))) * 100.0

        norm_wins = max(0.2, min(2.2, (avg_wins / max(1.0, 20.0 * n_days))))
        wr_factor = max(0.3, (wr / 25.0) ** 0.75)
        grn_factor = max(0.15, avg_grn / n_days)
        disp_factor = max(0.4, 1.0 - 0.35 * (avg_top1 / 100.0))
        if avg_p >= 0:
            del_bonus = 1.0 + 0.25 * max(-0.4, min(1.0, avg_d / max(1000.0, avg_p)))
            accu = (avg_p / 1000.0) * wr_factor * math.sqrt(norm_wins) * grn_factor * disp_factor * del_bonus
        else:
            accu = (avg_p / 1000.0) / max(0.5, wr_factor)

        top_info = None
        if top_jk:
            tp_s = sum(runs_by_date[d][top_jk]["modes"]["paper"][tr]["net_pnl"] for d in dates if top_jk in runs_by_date.get(d, {}) and tr in runs_by_date[d][top_jk]["modes"]["paper"])
            td_s = sum(runs_by_date[d][top_jk]["modes"]["paper_delayed"][tr]["net_pnl"] for d in dates if top_jk in runs_by_date.get(d, {}) and tr in runs_by_date[d][top_jk]["modes"]["paper_delayed"])
            tw = sum(runs_by_date[d][top_jk]["modes"]["paper"][tr]["wins"] for d in dates if top_jk in runs_by_date.get(d, {}) and tr in runs_by_date[d][top_jk]["modes"]["paper"])
            tt = sum(runs_by_date[d][top_jk]["modes"]["paper"][tr]["trades"] for d in dates if top_jk in runs_by_date.get(d, {}) and tr in runs_by_date[d][top_jk]["modes"]["paper"])
            top_info = {"p": tp_s, "d": td_s, "wins": tw, "trades": tt, "wr": (tw / tt * 100.0) if tt else 0.0}

        profile = "v1" if tr.startswith(("fast_momentum", "trend_pullback_ATM", "trend_pullback_ITM", "trend_pullback_OTM", "trend_pullback_runner")) else "v2"
        rows.append({
            "track": tr, "profile": profile, "n_cfgs": len(p_nets), "pos_p": pos_p, "pos_d": pos_d,
            "avg_p": avg_p, "avg_d": avg_d, "avg_wins": avg_wins, "avg_trades": avg_tr,
            "wr": wr, "expect_tr": expect_tr, "avg_grn": avg_grn, "avg_top1": avg_top1,
            "starv_pct": round(starv_pct, 1), "accu_score": round(accu, 2), "top_info": top_info,
        })

    rows.sort(key=lambda r: r["accu_score"], reverse=True)
    for i, r in enumerate(rows, 1): r["accu_rank"] = i
    for i, r in enumerate(sorted(rows, key=lambda x: x["avg_p"], reverse=True), 1): r["raw_rank"] = i
    return rows


if __name__ == "__main__":
    runs = load_all_sim_runs()
    print("Dates loaded:", sorted(runs.keys()))
    for d in sorted(runs.keys()):
        print(f"  {d}: {len(runs[d])} configs")
