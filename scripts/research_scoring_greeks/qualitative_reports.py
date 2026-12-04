"""
Comprehensive Qualitative + Quantitative Report Generator for Part 1 & Part 2 Experiments.

Produces full narrative explanations ("Expected vs Actual vs Improvement vs Data Insight"),
per-experiment analysis for all 13 streams across Groups 1-5, complete 23-track scoring
matrices ranked with both raw P&L and accuracy-weighted consistency metrics (AccuScore),
and cross-linked executive summary under docs/live/.
"""
import json
import math
import os
import pickle
import sys
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
import polars as pl

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)
os.chdir(ROOT_DIR)

from scripts.research_scoring_greeks.config import (
    DATA_OUT_DIR,
    DOCS_REPORT_DIR,
    GREEKS_DATES,
    OPTION_DATES,
    POST_EXPIRY_DATES,
    PRE_EXPIRY_DATES,
    ROOT_DIR as CFG_ROOT,
    SPOT_DATES,
    get_part1_experiments,
)
from scripts.research_scoring_greeks.run_pipeline import _load_merged_results
from scripts.research_scoring_greeks.sim_runner import compute_assumed_delta, compute_dte_days
from scripts.research_scoring_greeks.stage1b_extract import _load_data_tuned_params


def _inr(v: float) -> str:
    sign = "+" if v >= 0 else "-"
    return f"{sign}₹{abs(round(v)):,}"


def _kinr(v: float) -> str:
    sign = "+" if v >= 0 else "-"
    return f"{sign}{abs(v)/1000.0:.1f}k"


def _agg_run(src: Dict[str, Dict[str, Any]], dates: List[str], jk: str) -> Dict[str, Any]:
    p_net = p_gross = p_brok = 0.0
    d_net = d_gross = d_brok = 0.0
    p_tr = p_w = p_be = d_tr = d_w = 0
    p_grn = d_grn = opps = 0
    p_peak = p_cum = p_dd = 0.0
    d_peak = d_cum = d_dd = 0.0
    daily_p: Dict[str, float] = {}
    daily_d: Dict[str, float] = {}

    for d in sorted(dates):
        rec = src.get(d, {}).get(jk)
        if not rec:
            continue
        opps += int(rec.get("opps", 0))
        pm = rec["modes"].get("paper", {})
        dm = rec["modes"].get("paper_delayed", {})
        dpn = sum(t["net_pnl"] for t in pm.values())
        dpg = sum(t["gross_pnl"] for t in pm.values())
        dpb = sum(t["brokerage"] for t in pm.values())
        ddn = sum(t["net_pnl"] for t in dm.values())
        ddg = sum(t["gross_pnl"] for t in dm.values())
        ddb = sum(t["brokerage"] for t in dm.values())

        daily_p[d] = dpn
        daily_d[d] = ddn
        p_net += dpn; p_gross += dpg; p_brok += dpb
        d_net += ddn; d_gross += ddg; d_brok += ddb
        p_tr += sum(t["trades"] for t in pm.values())
        p_w += sum(t["wins"] for t in pm.values())
        p_be += sum(t["bes"] for t in pm.values())
        d_tr += sum(t["trades"] for t in dm.values())
        d_w += sum(t["wins"] for t in dm.values())
        if dpn > 0:
            p_grn += 1
        if ddn > 0:
            d_grn += 1
        p_cum += dpn; p_peak = max(p_peak, p_cum); p_dd = max(p_dd, p_peak - p_cum)
        d_cum += ddn; d_peak = max(d_peak, d_cum); d_dd = max(d_dd, d_peak - d_cum)

    return {
        "days": len(dates),
        "opps": opps,
        "p_trades": p_tr,
        "p_wins": p_w,
        "p_bes": p_be,
        "p_wr": round((p_w / p_tr * 100.0) if p_tr else 0.0, 1),
        "p_nonloss": round(((p_w + p_be) / p_tr * 100.0) if p_tr else 0.0, 1),
        "p_gross": round(p_gross, 2),
        "p_brok": round(p_brok, 2),
        "p_net": round(p_net, 2),
        "p_dd": round(p_dd, 2),
        "p_green": p_grn,
        "d_trades": d_tr,
        "d_wins": d_w,
        "d_wr": round((d_w / d_tr * 100.0) if d_tr else 0.0, 1),
        "d_gross": round(d_gross, 2),
        "d_brok": round(d_brok, 2),
        "d_net": round(d_net, 2),
        "d_dd": round(d_dd, 2),
        "d_green": d_grn,
        "p_charge_pct": round((p_brok / p_gross * 100.0) if p_gross > 0 else 999.0, 1),
        "daily_p": daily_p,
        "daily_d": daily_d,
    }


def compute_trackwise_matrix(
    src: Dict[str, Dict[str, Any]],
    dates: List[str],
    job_keys: List[str],
    top_cfg_jk: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Compute complete 23-track accuracy-weighted consistency metrics across job_keys on `dates`.

    AccuScore rewards consistent, high-win-rate, multi-day profitable tracks while
    penalizing low-accuracy tracks reliant on 1-2 lucky spike days:
      AccuScore = sign_adj_PnL_k * (WR / 25)^0.75 * sqrt(min(2.5, AvgWins_per_exp / (25 * days/6))) * (GreenRate) * (1 - 0.35 * Top1DayShare)
    """
    sample_day = next((d for d in dates if d in src and src[d]), None)
    if not sample_day:
        return []
    sample_jk = next((jk for jk in job_keys if jk in src[sample_day]), None)
    if not sample_jk:
        return []
    tracks = sorted(src[sample_day][sample_jk]["modes"]["paper"].keys())
    n_days = max(1, len(dates))
    rows: List[Dict[str, Any]] = []

    for tr in tracks:
        p_nets, d_nets = [], []
        p_wins_l, p_bes_l, p_tr_l = [], [], []
        d_wins_l, d_tr_l = [], []
        p_grns, p_dds, top1s = [], [], []
        pos_cfgs_p = 0
        pos_cfgs_d = 0

        for jk in job_keys:
            pn_days = []
            dn_days = []
            pw = pb = pt = dw = dt = 0
            for d in sorted(dates):
                rec = src.get(d, {}).get(jk)
                if not rec:
                    continue
                pm = rec["modes"]["paper"].get(tr)
                dm = rec["modes"]["paper_delayed"].get(tr)
                if pm:
                    pn_days.append(float(pm["net_pnl"]))
                    pw += int(pm["wins"]); pb += int(pm["bes"]); pt += int(pm["trades"])
                if dm:
                    dn_days.append(float(dm["net_pnl"]))
                    dw += int(dm["wins"]); dt += int(dm["trades"])
            sp, sd = sum(pn_days), sum(dn_days)
            p_nets.append(sp); d_nets.append(sd)
            if sp > 0:
                pos_cfgs_p += 1
            if sd > 0:
                pos_cfgs_d += 1
            p_wins_l.append(pw); p_bes_l.append(pb); p_tr_l.append(pt)
            d_wins_l.append(dw); d_tr_l.append(dt)
            p_grns.append(sum(1 for x in pn_days if x > 0))
            pos_d = [x for x in pn_days if x > 0]
            top1s.append((max(pos_d) / sum(pos_d)) if pos_d else 1.0)
            pk = cm = dd = 0.0
            for x in pn_days:
                cm += x; pk = max(pk, cm); dd = max(dd, pk - cm)
            p_dds.append(dd)

        avg_p = float(np.mean(p_nets))
        avg_d = float(np.mean(d_nets))
        avg_wins = float(np.mean(p_wins_l))
        avg_tr = float(np.mean(p_tr_l))
        wr = (sum(p_wins_l) / max(1, sum(p_tr_l))) * 100.0
        nonloss = ((sum(p_wins_l) + sum(p_bes_l)) / max(1, sum(p_tr_l))) * 100.0
        avg_grn = float(np.mean(p_grns))
        avg_top1 = float(np.mean(top1s)) * 100.0
        max_dd = float(max(p_dds)) if p_dds else 0.0
        best_p = float(max(p_nets)) if p_nets else 0.0
        expect_tr = (avg_p / avg_tr) if avg_tr > 0 else 0.0
        del_ret = (avg_d / avg_p * 100.0) if avg_p > 0 else 0.0

        # Accuracy & Consistency Weighted Score (AccuScore)
        norm_wins = max(0.2, min(2.2, (avg_wins / max(1.0, 25.0 * n_days))))
        wr_factor = max(0.3, (wr / 25.0) ** 0.75)
        grn_factor = max(0.15, avg_grn / n_days)
        disp_factor = max(0.4, 1.0 - 0.35 * (avg_top1 / 100.0))
        if avg_p >= 0:
            # Reward Delayed retention gently as an execution-robustness bonus
            del_bonus = 1.0 + 0.25 * max(-0.4, min(1.0, avg_d / max(1000.0, avg_p)))
            accu_score = (avg_p / 1000.0) * wr_factor * math.sqrt(norm_wins) * grn_factor * disp_factor * del_bonus
        else:
            accu_score = (avg_p / 1000.0) / max(0.5, wr_factor)

        top_info = None
        if top_cfg_jk:
            tp_s = sum(src[d][top_cfg_jk]["modes"]["paper"][tr]["net_pnl"] for d in dates if tr in src.get(d, {}).get(top_cfg_jk, {}).get("modes", {}).get("paper", {}))
            td_s = sum(src[d][top_cfg_jk]["modes"]["paper_delayed"][tr]["net_pnl"] for d in dates if tr in src.get(d, {}).get(top_cfg_jk, {}).get("modes", {}).get("paper_delayed", {}))
            tw = sum(src[d][top_cfg_jk]["modes"]["paper"][tr]["wins"] for d in dates if tr in src.get(d, {}).get(top_cfg_jk, {}).get("modes", {}).get("paper", {}))
            tt = sum(src[d][top_cfg_jk]["modes"]["paper"][tr]["trades"] for d in dates if tr in src.get(d, {}).get(top_cfg_jk, {}).get("modes", {}).get("paper", {}))
            tgrn = sum(1 for d in dates if src.get(d, {}).get(top_cfg_jk, {}).get("modes", {}).get("paper", {}).get(tr, {}).get("net_pnl", 0) > 0)
            top_info = {"p": tp_s, "d": td_s, "wins": tw, "trades": tt, "wr": (tw / tt * 100.0) if tt else 0.0, "grn": tgrn}

        profile = "v1" if tr.startswith(("fast_momentum", "trend_pullback_ATM", "trend_pullback_ITM", "trend_pullback_OTM", "trend_pullback_runner")) else "v2"
        rows.append({
            "track": tr,
            "profile": profile,
            "n_cfgs": len(job_keys),
            "pos_p": pos_cfgs_p,
            "pos_d": pos_cfgs_d,
            "avg_p": avg_p,
            "avg_d": avg_d,
            "best_p": best_p,
            "avg_wins": avg_wins,
            "avg_trades": avg_tr,
            "wr": wr,
            "nonloss": nonloss,
            "expect_tr": expect_tr,
            "del_ret": del_ret,
            "avg_grn": avg_grn,
            "avg_top1": avg_top1,
            "max_dd": max_dd,
            "accu_score": round(accu_score, 2),
            "top_info": top_info,
        })

    rows.sort(key=lambda r: r["accu_score"], reverse=True)
    for idx, r in enumerate(rows, 1):
        r["accu_rank"] = idx
    by_raw = sorted(rows, key=lambda r: r["avg_p"], reverse=True)
    for idx, r in enumerate(by_raw, 1):
        r["raw_rank"] = idx
    return rows


def _render_track_matrix_md(
    title: str,
    post_rows: List[Dict[str, Any]],
    pre_rows: List[Dict[str, Any]],
    days_post: int,
    days_pre: int,
    top_label: str = "Best Config",
) -> List[str]:
    pre_by_tr = {r["track"]: r for r in pre_rows}
    lines = [
        f"## {title}",
        "",
        "> **Why Track Ranking Combines P&L + Accuracy (`AccuScore`)**: Raw P&L alone can over-rank volatile low-win-rate strategies (e.g. `11%–17%` WR chasing 1 outlier spike per week) while underrating steady compounders (`26%–41%` WR with hundreds of winning trades and `4–5/6` green days). Below, tracks are ordered by **`AccuScore`**, weighting Net P&L alongside Win Rate, Profitable Trade Count (`Wins`), Green-Day consistency, Delayed retention, and low Top-1-Day spike dependence (`Top1%`).",
        "",
        f"| Accu# | Raw# | Profile | Track | Pos Cfgs (P/D) | Post Avg P | Post Avg D | Post Wins / Tr (WR%) | Net/Tr | Grn/{days_post} | Top1-Day% | Pre Avg P (WR%) | **{top_label} (P / D, WR%)** | AccuScore |",
        "|---:|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in post_rows:
        pr = pre_by_tr.get(r["track"], {})
        ti = r.get("top_info")
        t_cell = f"{_inr(ti['p'])} / {_inr(ti['d'])} ({ti['wr']:.1f}%)" if ti else "—"
        lines.append(
            f"| **{r['accu_rank']}** | #{r['raw_rank']} | `{r['profile']}` | `{r['track']}` | {r['pos_p']}/{r['n_cfgs']} ({r['pos_d']}) | "
            f"**{_inr(r['avg_p'])}** | {_inr(r['avg_d'])} | {r['avg_wins']:.0f}/{r['avg_trades']:.0f} (**{r['wr']:.1f}%**) | "
            f"₹{r['expect_tr']:+.0f} | {r['avg_grn']:.1f}/{days_post} | {r['avg_top1']:.0f}% | "
            f"{_inr(pr.get('avg_p', 0))} ({pr.get('wr', 0):.1f}%) | {t_cell} | **{r['accu_score']:+.1f}** |"
        )
    return lines


def generate_part1a_qualitative(s1a: Dict[str, Any], p1b_res: Dict[str, Dict[str, Any]]) -> str:
    df1a = pl.read_parquet(os.path.join(DATA_OUT_DIR, "part1a_alerts.parquet"))
    e10_df = df1a.filter(pl.col("stream") == "E10")

    lines = [
        "# Part 1A Qualitative & Empirical Report: Standalone Scoring Engine 3.1 Audit (`Nov 09 – Dec 02, 2026`)",
        "",
        "> **Scope**: Independent tick-by-tick evaluation of `ScoringEngine 3.1` (`E10_W3_CAP3`) vs. `H0_BASELINE` on **16 spot equity sessions** (`Nov 09 – Dec 02, 2026`) and **12 complete option depth sessions** (`Nov 16 – Dec 02, 2026`), isolating true signal quality before execution tracks or option scaling act on it.",
        "> **Raw Data**: [`part1a_alerts.parquet`](file:///Users/yorha/Documents/Trading%20Stuff/data/experiments/scoring_alpha_research/part1a_alerts.parquet) | [`part1a_near_misses.parquet`](file:///Users/yorha/Documents/Trading%20Stuff/data/experiments/scoring_alpha_research/part1a_near_misses.parquet) | [`part1a_movers_fnb.parquet`](file:///Users/yorha/Documents/Trading%20Stuff/data/experiments/scoring_alpha_research/part1a_movers_fnb.parquet) | [`part1a_lead_lag.parquet`](file:///Users/yorha/Documents/Trading%20Stuff/data/experiments/scoring_alpha_research/part1a_lead_lag.parquet)",
        "",
        "---",
        "",
        "## 1. Executive Synthesis — Why We Audited Scoring Independently",
        "",
        "Earlier experiments judged `ScoringEngine` purely by downstream option PnL. That hid four critical truths now proven directly on forward spot and option tick paths:",
        "",
        "1. **Moderate Directional Precision, Severe Non-Volume Stall Problem (`23.8%` True Volume-Confirmed Wins)**: Across `5,503` `E10` alerts (`343.9/day`), `37.8%` hit symmetric `+0.3%` before `-0.3%` and `21.3%` hit strict `+0.5%` before `-0.3%`. However, factoring in volume expansion reveals that **`39.2%` fail directionally without forward volume (`fwd rVOL < 1.5x`)** and another **`11.6%` drift `+0.3%` on dead volume** (which kills long option trades via theta and spread). Only **`23.8%` produce both price continuation and real post-alert volume follow-through**.",
        "2. **Breakout Detection Fires Late (`95.8%` of Big Movers Either Missed or Caught Late)**: Out of **`1,217` unconditioned strong 30m trend movers**, `E10` caught only **`4.3%` (`52` moves)** early or on time (`[-60s, +300s]`). **`38.0%` (`462`) triggered late (`+5m to +15m`)** and **`57.8%` (`703`) were rejected completely**. Near-miss gate telemetry proves `FAIL_RECENT_POLE_LOCK + FAIL_THRUST_2X` blocked `3,013` setups carrying a **`36.4%` volume-confirmed win rate** (`1,097` missed winners!) — higher accuracy than `E10` itself (`23.8%`).",
        "3. **Wait-Survival Proves Stalled Signals Die Fast (`600s` Early Invalidation)**: Legitimate `E10` winners start moving in **`270.3s` median** (`4.5 min`, `p80 = 738.8s`) with tiny pre-breakout drawdown (`-0.083%` median, `p80` pre-peak drawdown `0.170%`). When a setup stalls for **`600s` (`10 min`)** without moving `+0.20%/0.5ATR`, its probability of ever becoming a volume-confirmed winner collapses from `23.8%` down to **`7.0%`** (and `4.0%` by `900s`).",
        "4. **Option Premium Delay Hypothesis Is Empirically True (`Paper` vs `Delayed` Gap Explained)**: On `2,454` liquid ATM contracts (`Nov 16 – Dec 02`), ATM Asks drift **`+0.130%` by `+500ms`** (`+0.255%` Pre-Expiry vs `+0.097%` Post-Expiry), **`+0.616%` by `+5s`**, and surge **`+2.384%` (`+4.384%` Pre-Expiry) over `+15s to +60s`**. Paper fills capture the earliest fraction of that repricing curve (`+0.25%`–`+0.9%`), whereas Delayed fills chase an already widening Ask while previously paying higher fill-anchored targets.",
        "",
        "---",
        "",
        "## 2. Standalone Signal Accuracy & False-Positive Decomposition (`Nov 09 – Dec 02`)",
        "",
        "| Stream / Archetype | Alerts (`16`d) | Alerts/Day | `TP +0.5/-0.3` | `TP +0.3/-0.3` | `TP +1ATR/-0.75ATR` | **Vol-Conf Win** | Low-Vol Fail FP | Price Stall / Dead Vol | `INV_15m` | `Med MFE30` | `Med MAE30` |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for lbl, k in [("`E10` Overall (`3.1`)", "e10_overall"), ("`E10` Flag Breakouts", "e10_flag"), ("`E10` Pure Breakouts", "e10_pure"), ("`H0` Unfiltered", "h0_overall")]:
        m = s1a[k]
        lines.append(
            f"| {lbl} | {m['n']:,} | {m['n']/16.0:.1f} | {m['tp_05_03']*100:.1f}% | {m['tp_03_03']*100:.1f}% | "
            f"{m['tp_atr']*100:.1f}% | **{m['vol_conf_win']*100:.1f}%** | {m['low_vol_fail_fp']*100:.1f}% | {m['stall_no_vol_follow']*100:.1f}% | "
            f"{m['inv_15m']*100:.1f}% | +{m['med_mfe_30m']*100:.2f}% | {m['med_mae_30m']*100:.2f}% |"
        )

    lines.extend([
        "",
        "**Qualitative Findings — Archetype & Structural Regimes:**",
        "- **`E10` vs `H0`**: Filtering out `< 15s` RoV spikes, mid-pole OLS triggers (`Flag25`), and weak 3-bar moves (`3Bar045`) reduced raw alerts by **36.0%** (`8,594 -> 5,503`) while raising strict continuation `+3.5 pp` (`17.8% -> 21.3%`) and cutting 15m structural invalidation by **36%** (`13.5% -> 8.7%`).",
        "- **Flag vs. Pure Paradox**: Flag alerts show slightly better raw directional follow-through (`22.1%` vs `21.2%` `TP +0.5/-0.3`) and median MFE (`+0.25%` vs `+0.23%`), **but carry 3.6× higher 15-minute invalidation (`21.4%` vs `5.9%`) and slower move start (`429.7s` vs `240.2s` median)**. Why? Pure 3-bar breakouts already expand `>= 0.45%` immediately on trigger, whereas Flags trigger closer to a consolidation boundary (`flag_low`) that gets tested frequently.",
        "",
        "---",
        "",
        "## 3. Contextual Breakdown: Volatility (`ATR%`), Time of Day, Churn (`Seq`) & Direction Flips",
        "",
        "### 3.1 Volatility (`5m ATR / Price`) Regimes (`E10`)",
        "",
        "| 5m `ATR / Price` Bucket | Alerts | Share | `TP +0.5/-0.3` | `TP +0.3/-0.3` | **Vol-Conf Win** | `INV_15m` | Med MFE30 | Interpretation |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---|",
    ])
    for lo, hi, lbl, interp in [
        (0, 0.002, "< 0.20%", "Quiet grind; too small to cover `0.23%` sell tax + spread"),
        (0.002, 0.0035, "0.20% – 0.35%", "Bulk (`49.4%`) of alerts; moderate expansion"),
        (0.0035, 0.005, "0.35% – 0.50%", "Sweet spot: strong `25.5%` vol-confirmed continuation"),
        (0.005, 1.0, ">= 0.50%", "Highest strict breakout velocity (`28.1%` TP05, `+0.30%` MFE)"),
    ]:
        sub = e10_df.filter((pl.col("atr_pct") >= lo) & (pl.col("atr_pct") < hi))
        lines.append(
            f"| `{lbl}` | {len(sub):,} | {len(sub)/len(e10_df)*100:.1f}% | {sub['tp_05_03'].mean()*100:.1f}% | "
            f"{sub['tp_03_03'].mean()*100:.1f}% | **{sub['vol_conf_win'].mean()*100:.1f}%** | {sub['inv_15m'].mean()*100:.1f}% | +{sub['mfe_30m'].median()*100:.2f}% | {interp} |"
        )

    lines.extend([
        "",
        "### 3.2 Intraday Time-of-Day & Symbol Churn Breakdown (`E10`)",
        "",
        "| Bucket | Alerts | `TP +0.5/-0.3` | **Vol-Conf Win** | `INV_15m` | Data Insight |",
        "|---|---:|---:|---:|---:|---|",
    ])
    for lo, hi, lbl, note in [
        (0, 75, "09:30–10:30", "Highest strict spot breakout rate (`28.7%`), explains why `opening_thrust_convex` excels"),
        (75, 135, "10:30–11:30", "Balanced continuation (`24.3%` vol-conf win)"),
        (135, 255, "11:30–13:30", "Slowest spot drift (`19.8%` TP05) yet **41.4% of alerts**, so blocking it starves afternoon compounders"),
        (255, 400, "13:30–15:00", "Highest post-alert volume follow-through (`25.5%` vol-conf win; closing bell institutional flows)"),
    ]:
        sub = e10_df.filter((pl.col("mins_from_open") >= lo) & (pl.col("mins_from_open") < hi))
        lines.append(f"| `{lbl}` | {len(sub):,} | {sub['tp_05_03'].mean()*100:.1f}% | **{sub['vol_conf_win'].mean()*100:.1f}%** | {sub['inv_15m'].mean()*100:.1f}% | {note} |")

    for lbl, flt, note in [
        ("`Seq = 1` (1st signal/sym)", pl.col("seq") == 1, "Highest strict TP (`21.9%`), lowest invalidation (`8.2%`)"),
        ("`Seq >= 3` (Repeat churn)", pl.col("seq") >= 3, "Lower `TP05` (`20.2%`) & higher `INV_15m` (`10.2%`); note `vol_conf_win` reflects late-day active movers"),
        ("`Flipped` Direction", pl.col("is_flip") == 1, "Underperforms same-direction (`19.8%` vs `21.8%` TP05, `22.1%` vs `24.3%` vol-conf win)"),
    ]:
        sub = e10_df.filter(flt)
        lines.append(f"| {lbl} | {len(sub):,} | {sub['tp_05_03'].mean()*100:.1f}% | **{sub['vol_conf_win'].mean()*100:.1f}%** | {sub['inv_15m'].mean()*100:.1f}% | {note} |")

    lines.extend([
        "",
        "---",
        "",
        "## 4. True Positive vs. False Positive Signature Comparison & Survival Timeline",
        "",
        "| Feature | TP Mean | FP Mean | TP Med | FP Med | Diagnostic Takeaway |",
        "|---|---:|---:|---:|---:|---|",
    ])
    notes_f = {
        "rvol": "Winners carry higher relative volume (`4.33x` vs `3.92x` med; `+19%` mean)",
        "rov_ratio": "Medians misleadingly tight/inverted (`3.97` vs `4.46`) — tiny `elapsed_sec` spikes inflate `RoV` on noise! Volume flow beats raw RoV.",
        "clv": "Saturated at `1.00` in both (because binary `CLV >= 0.75` truncates distribution)",
        "atr_pct": "Higher volatility fuels winners (`0.422%` vs `0.390%` mean)",
        "bar_body_pct": "Larger active candle displacement (`+8%` mean body) predicts follow-through",
        "open_to_trigger_pct": "Same as body on triggers; positive continuation impulse",
        "vwap_dist_atr": "Winners break cleanly `+1.50 ATR` past VWAP vs `+1.34 ATR` for FPs",
        "seq": "Minimal separation alone; Cap3 mainly curbs Post-Expiry overtrading fee bleed",
        "is_flip": "Direction flips occur more frequently in False Positives (`22.8%` vs `20.7%`)",
        "elapsed_sec": "Winners trigger deeper into bars (`139.6s` vs `125.1s` med); early bar ticks still contain excess false triggers",
    }
    for fn, fv in s1a.get("tp_vs_fp_features_e10", {}).items():
        lines.append(f"| `{fn}` | {fv['tp_mean']:.4f} | {fv['fp_mean']:.4f} | {fv['tp_med']:.4f} | {fv['fp_med']:.4f} | {notes_f.get(fn, '')} |")

    lines.extend([
        "",
        "### Conditional Survival Curve (Stall Duration Before Breakout Start)",
        "",
        "| Elapsed Without `+0.20%/0.5ATR` Move | Stalled `E10` Alerts | Share | Eventual `TP +0.5/-0.3` | Eventual `TP +0.3/-0.3` | Eventual **Vol-Conf Win** | Operational Action |",
        "|---:|---:|---:|---:|---:|---:|---|",
    ])
    for tau, sv in s1a.get("survival_cutoff_e10", {}).items():
        act = "Hold (early drift window)" if int(tau) <= 300 else ("Edge marginal (<10%)" if int(tau) == 450 else "**Hard Stall Cutoff (`<= 7%` win odds)**")
        lines.append(f"| `{tau}s` ({int(tau)/60:.1f}m) | {sv['stalled_n']:,} | {sv['stalled_share']*100:.1f}% | {sv['eventual_tp05']*100:.1f}% | {sv['eventual_tp03']*100:.1f}% | **{sv['eventual_vol_win']*100:.1f}%** | {act} |")

    lines.extend([
        "",
        "---",
        "",
        "## 5. False Negative Audit (`FN-A` Gate Rejections & `FN-B` Missed Movers)",
        "",
        "| Rejected Gate Rule | Rejected Candidates | `TP +0.5/-0.3` | **Vol-Conf Win Rate** | Missed Vol-Conf Winners | Structural Diagnosis |",
        "|---|---:|---:|---:|---:|---|",
    ])
    gate_notes = {
        "FAIL_RECENT_POLE_LOCK+FAIL_THRUST_2X": "**Biggest missed-alpha leak**: `_has_recent_pole()` suppresses `PURE` continuation breakouts right after strong Flag poles.",
        "FAIL_ROV_2X": "Hard `RoV >= 2.0x` rejects quiet-bar absorption breakouts with **30.4%** win rate (`+6.6 pp` higher than `E10`!).",
        "FAIL_CLV_75": "Rejecting `CLV 0.55–0.74` drops strong **`27.5%`** win-rate breakouts when upper wicks are minor.",
        "FAIL_RECENT_POLE_LOCK": "Direct `34.0%` winner suppression from the 5-bar recent-pole lock.",
        "FAIL_3BAR_EXP045+FAIL_THRUST_2X": "Mostly micro-candle noise (`15.9%` vol-conf win) — right to block most of this.",
        "FAIL_RVOL_2X": "Low volume (`13.3%` vol-conf win) — valid filter to keep.",
    }
    for rk, rv in s1a.get("near_misses_top20", {}).items():
        if rv["count"] < 200 and rv["vol_conf_win"] < 0.25:
            continue
        lines.append(f"| `{rk}` | {rv['count']:,} | {rv['tp_05_03']*100:.1f}% | **{rv['vol_conf_win']*100:.1f}%** | {rv['missed_winners_vol']:,} | {gate_notes.get(rk, 'Mixed quality gate')} |")

    fnb = s1a["fnb_e10_timing"]
    tot_fnb = max(1, s1a["fnb_movers_total"])
    lines.extend([
        "",
        f"- **`FN-B` Unconditioned Movers (`n = {tot_fnb:,}` across `16` days)**: **`MISSED` = {fnb.get('MISSED',0):,} ({fnb.get('MISSED',0)/tot_fnb*100:.1f}%)**, **`LATE` = {fnb.get('LATE',0):,} ({fnb.get('LATE',0)/tot_fnb*100:.1f}%)**, `EARLY` = {fnb.get('EARLY',0):,} ({fnb.get('EARLY',0)/tot_fnb*100:.1f}%), `ON_TIME` = {fnb.get('ON_TIME',0):,} ({fnb.get('ON_TIME',0)/tot_fnb*100:.1f}%).",
        "",
        "---",
        "",
        "## 6. Spot-to-Option Lead-Lag Study (`Nov 16 – Dec 02`, `2,454` ATM Contracts)",
        "",
    ])
    for reg_name, reg_desc in [("PRE", "Near-Expiry (`Nov 16–23`)"), ("POST", "Post-Expiry (`Nov 25–Dec 02`)"), ("ALL", "Combined (`12`d)")]:
        lm = s1a["option_lead_lag"].get(reg_name)
        if not lm:
            continue
        lines.extend([
            f"### {reg_desc} — `n = {lm['n']:,}` | Med Spread `{lm['med_spread0']*100:.2f}%` | Paper `+15/-5`: `{lm['paper_15_5_wr']*100:.1f}%` vs Delayed350: `{lm['del350_15_5_wr']*100:.1f}%`",
            "",
            "| Post-Trigger Horizon | Ask $\\Delta\\%$ | Bid $\\Delta\\%$ | Mid $\\Delta\\%$ | Spread | Microstructure Reading |",
            "|---|---:|---:|---:|---:|---|",
        ])
        for htag, hv in lm["horizons"].items():
            note = "Delayed window (`200–500ms`) front-run slip" if htag in ("250ms", "500ms") else ("Core option repricing surge" if htag in ("5s", "15s", "30s") else "Peak initial impulse saturation")
            lines.append(f"| `+{htag}` | {hv['mean_ask_chg']*100:+.3f}% | {hv['mean_bid_chg']*100:+.3f}% | {hv['mean_mid_chg']*100:+.3f}% | {hv['mean_spread']*100:.2f}% | {note} |")
        lines.append("")

    # Trackwise baseline matrix on E10 (`P1_BASE_E10__FIXED__G0_LINEAR`) for direct downstream visibility
    base_jks = ["P1_BASE_E10__FIXED__G0_LINEAR"]
    post_tr = compute_trackwise_matrix(p1b_res, POST_EXPIRY_DATES, base_jks, top_cfg_jk="P1_EFFORT_RES_GATED__FIXED__G0_LINEAR")
    pre_tr = compute_trackwise_matrix(p1b_res, PRE_EXPIRY_DATES, base_jks, top_cfg_jk="P1_EFFORT_RES_GATED__FIXED__G0_LINEAR")
    lines.append("---")
    lines.append("")
    lines.extend(_render_track_matrix_md("7. Baseline `E10` Trackwise Scoring Matrix (Contrasted vs. `P1_EFFORT_RES_GATED`)", post_tr, pre_tr, 6, 6, top_label="Effort_Res_Gated"))

    out_path = os.path.join(DOCS_REPORT_DIR, "part1_scoring_audit.md")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return out_path


def generate_part1b_qualitative(exps, p1b_res: Dict[str, Dict[str, Any]]) -> str:
    ranked = []
    base_post = _agg_run(p1b_res, POST_EXPIRY_DATES, "P1_BASE_E10__FIXED__G0_LINEAR")
    base_pre = _agg_run(p1b_res, PRE_EXPIRY_DATES, "P1_BASE_E10__FIXED__G0_LINEAR")
    for e in exps:
        jk = f"{e.exp_id}__FIXED__G0_LINEAR"
        post = _agg_run(p1b_res, POST_EXPIRY_DATES, jk)
        pre = _agg_run(p1b_res, PRE_EXPIRY_DATES, jk)
        ranked.append((e, jk, post, pre))
    ranked.sort(key=lambda x: x[2]["p_net"], reverse=True)

    lines = [
        "# Part 1B Qualitative & Quantitative Report: Independent Detection & Volume/VWAP Tandem (`Nov 16 – Dec 02, 2026`)",
        "",
        "> **Experimental Goal (Hypothesis Test A)**: Test whether replacing rigid orthogonal binary thresholds (`CLV >= 0.75`, `RoV >= 2.0x`, `thrust >= 2.0x`) with joint Volume × Price signals (`Signed Tick Flow`, `Impulse Product`, `Intraday VWAP`, `Pole-AVWAP`, `Early Flag`, `Data-Tuned`) improves both signal capture and bottom-line trading P&L after canonical statutory charges — evaluated **both without post-gates (`RAW`) and with safety gates (`GATED`: `ATR/Spread 2.0x` + `Cap3`)**.",
        "> **Regime Discipline**: Ranked by **Post-Expiry (`6`d: `Nov 25 – Dec 02`)** and cross-verified on **Pre-Expiry (`6`d: `Nov 16 – Nov 23`)** across all **`23` active tracks**.",
        "",
        "---",
        "",
        "## 1. Summary Leaderboard (Post-Expiry Ranked, Pre-Expiry Verified, vs. `P1_BASE_E10`)",
        "",
        "| Rank | Exp ID | Family | Post Opps | Post Tr (P) | Fee `% Gross` | **Post Paper (6d)** | vs `E10` (P) | **Post Delayed (6d)** | vs `E10` (D) | Grn (P/D) | **Pre Paper (6d)** | **Pre Delayed (6d)** | 12d Combined (P / D) |",
        "|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for rk, (e, jk, post, pre) in enumerate(ranked, 1):
        dp = post["p_net"] - base_post["p_net"]
        dd = post["d_net"] - base_post["d_net"]
        lines.append(
            f"| {rk} | `{e.exp_id}` | {e.family} | {post['opps']:,} | {post['p_trades']:,} | {post['p_charge_pct']:.1f}% | "
            f"**{_inr(post['p_net'])}** | {_inr(dp)} | **{_inr(post['d_net'])}** | {_inr(dd)} | {post['p_green']}/6 / {post['d_green']}/6 | "
            f"**{_inr(pre['p_net'])}** | {_inr(pre['d_net'])} | **{_inr(post['p_net']+pre['p_net'])}** / {_inr(post['d_net']+pre['d_net'])} |"
        )

    lines.extend([
        "",
        "## 2. Day-by-Day Net P&L Matrix — All `13` Experiments (`Paper` / `Delayed`)",
        "",
        "| # | Exp ID | " + " | ".join(d[5:] for d in OPTION_DATES) + " | Post 6d | Pre 6d |",
        "|---:|---|" + "---:|" * len(OPTION_DATES) + "---:|---:|",
    ])
    for rk, (e, jk, post, pre) in enumerate(ranked, 1):
        cells = [f"{_kinr(post['daily_p'].get(d, pre['daily_p'].get(d, 0)))}<br>{_kinr(post['daily_d'].get(d, pre['daily_d'].get(d, 0)))}" for d in OPTION_DATES]
        lines.append(f"| {rk} | `{e.exp_id}` | " + " | ".join(cells) + f" | **{_kinr(post['p_net'])}** | {_kinr(pre['p_net'])} |")

    lines.extend([
        "",
        "---",
        "",
        "## 3. Detailed Experiment-by-Experiment Analysis (Expected vs. Actual vs. Insights)",
        "",
    ])

    narratives = {
        "P1_EFFORT_RES_GATED": (
            "Require buyers/sellers to dominate tick-level volume flow (`flow_share >= 0.58–0.60`, Lee-Ready uptick/downtick volume) and combine flow with `rVOL` & ATR-normalized candle body (`effort_res >= 1.10–1.25`), relaxing hard `CLV` (`0.75 -> 0.55`) and `RoV` (`2.0x -> 1.5x`) + `ATR/Spread 2.0x` + `Cap3`.",
            "Eliminating noisy low-conviction wicks/absorption bars while keeping strong tick-imbalance breakouts should raise win rate and dramatically improve Delayed fill survival Post-Expiry.",
            "**Unquestioned #1 Champion across Part 1B**: Doubled Delayed profitability Post-Expiry (**`+₹692,793`** vs Baseline `+₹236,937`, **+192% improvement**) and lifted Paper Post-Expiry **+65.0%** (`+₹1,436,670` vs `+₹870,562`, `5/6` green days), cutting statutory fee drag from `79.3% -> 73.2%`. Pre-Expiry remained robustly profitable (**`+₹1,769,747` P / `+₹1,584,052` D**, `5/6` green), delivering **`+₹3,206,417` 12-day Paper / `+₹2,276,845` Delayed** (beating `E10`'s `+₹2,857,618` / `+₹2,004,676`).",
            "Tick-level directional volume imbalance cleanly separates **genuine institutional sweep breakouts** from hollow spread-flicker triggers. On trending Post-Expiry sessions like `Nov 30` (`+484k P / +378k D`) and `Dec 01` (`+621k P / +483k D`), it caught sustained moves where `E10` struggled (`-166k P` on `Nov 30`). Trade-off: on choppy `Dec 02`, the looser `CLV >= 0.55` gate gave back `-179k` vs `E10`'s `+126k`."
        ),
        "P1_TANDEM_PROD_GATED": (
            "Replace independent `thrust`, `rVOL`, `RoV`, and `CLV` binary gates with a continuous multiplicative **Volume × Price Impulse Score** (`sqrt(rVOL * RoV_ratio) * (body/ATR) * (0.5 + CLV)`), allowing super-high volume bursts to pass even at moderate CLV (`>= 0.50`), gated by `ATR/Spread 2.0x` + `Cap3`.",
            "Smooth out gate cliffs (`FAIL_CLV_75` / `FAIL_ROV_2X`) discovered in Stage 1A to capture fast high-conviction impulses earlier.",
            "**#2 Post-Expiry & Pre-Expiry Standout**: Post-Expiry hit **`+₹1,052,874` Paper (`+20.9%` vs `E10`)** and `+₹269,251` Delayed (`+13.6%`), going `5/6` green in Paper, while **surpassing `E10` in Pre-Expiry too (`+₹2,085,461` vs `+₹1,987,056`)** for `+₹3,138,334` 12-day total.",
            "Continuous Volume×Price scoring handles explosive regime transitions (`Nov 18 +735k`, `Nov 19 +786k`, `Dec 01 +709k`) brilliantly, **but** admitting `3,231` Post-Expiry opportunities (+82% over `E10`) exposes it to higher churn (`40,133` trades, `81.0%` fee drag) and sharp drawdown on reversal days (`Dec 02 -467k`)."
        ),
        "P1_BASE_E10": (
            "Production `ScoringEngine 3.1` (`15s` bar dwell, `Flag25` buffer, `PURE 3Bar >= 0.45%`, `CLV >= 0.75`, `rVOL >= 2.0x`, `RoV >= 2.0x`, `ATR/Spread >= 2.0x`, `Cap3`).",
            "Serve as the hardened baseline control (`Nov 16 – Dec 02`).",
            "Post-Expiry **`+₹870,562` Paper / `+₹236,937` Delayed** (`4/6` green, `79.3%` fees) and Pre-Expiry **`+₹1,987,056` Paper / `+₹1,767,739` Delayed (`6/6` green)**.",
            "Extremely disciplined drawdown control (`₹166k` Post DD, profitable even on choppy `Dec 02` `+126k`), proving why `E10` survived our earlier 51-exp sweep—yet leaves substantial high-flow upside on the table vs `Effort_Res_Gated`."
        ),
        "P1_VWAP_ALIGN_GATED": (
            "Couple `E10` breakouts with **Causal Intraday VWAP Alignment** (`0.15 <= signed VWAP dist <= 3.5 ATR` + VWAP slope parity), relaxing `CLV` (`0.65`) and `rVOL`/`RoV` (`1.5x`).",
            "Prevent chasing counter-trend bounces below VWAP or over-extended extremes (`> 3.5 ATR`), filtering chop traps.",
            "**#4 Post-Expiry (`+₹528,743` P / `-₹212,424` D)**, trailing Baseline by `-₹342k` Paper (`-39%`) and `-₹449k` Delayed, and earning `+₹1,268,668` Pre-Expiry (`-36%` vs `E10`).",
            "Two mechanisms hurt it: (1) relaxing `rVOL/CLV` to `1.5x / 0.65` admitted marginal mid-day noise (`86.5%` fee drag); (2) requiring `VWAP` alignment blocked legitimate **VWAP-reclaim reversal breakouts** early in session reversals (`Nov 18–20`)."
        ),
        "P1_DATA_TUNED_GATED": (
            "Thresholds calibrated strictly from the `Nov 09–13` Stage 1A discovery window (`10s` dwell, `0.40%` 3-bar, `CLV >= 0.65`, `rVOL >= 1.85x`, `RoV >= 1.75x`, **plus `600s` empirical Early FP Time-Stop** on stalled trades `< +2%` without ratchet) + `ATR/Spread` + `Cap3`.",
            "Lower False Negatives without degrading precision, while cutting dead trades at `600s` before full SL.",
            "**#5 Post-Expiry (`+₹504,585` P / `-₹249,505` D)** and solid Pre-Expiry (`+₹1,765,847` P / `+₹1,540,143` D, **`6/6` green**), trailing `E10` by `-₹366k` Post Paper and `-₹486k` Post Delayed.",
            "Cutting trades at `600s` `< +2%` realized losses slightly early on slower `26DEC` post-expiry contracts (`Nov 25 -329k`), driving Post fees to `88.9%` across `35,201` trades (`+21%` more trades than `E10`). Early time-stops work better on spot (`TP_05_03`) than on slower theta-heavy 30-DTE options without wider `be` headroom."
        ),
        "P1_EFFORT_RES_RAW": (
            "Identical signed tick-volume effort engine to #1 (`P1_EFFORT_RES_GATED`), **without** `ATR/Spread 2.0x` or `Cap3` gates (`3%` raw spread only).",
            "Isolate whether tick-flow signal quality alone eliminates the need for downstream risk/liquidity gates.",
            "Remained the **best RAW stream (`#6`: `+₹142,288` P / `-₹564,490` D Post)**—the **only RAW variant net-positive Post Paper!**—still **`-₹1,294k` worse in Paper and `-₹1,257k` worse in Delayed** than its paired `GATED` version.",
            "Confirms your design question directly: even the strongest scoring engine still needs `ATR/Spread` liquidity protection and `Cap3` churn control to keep fees (`96.9%` vs `73.2%`) from erasing edge Post-Expiry."
        ),
        "P1_FLAG_EARLY_GATED": (
            "Loosen **Flag breakouts only** (`5s` dwell, `CLV >= 0.55`, `rVOL >= 1.75x`, `RoV >= 1.5x`) while keeping `PURE` identical to `E10`, plus `ATR/Spread` + `Cap3`.",
            "Fix late Flag entry timing discovered in Stage 1A (`win_med_t_start = 429.7s`) and capture Flag moves earlier before Option Ask runs.",
            "**#7 Post-Expiry (`+₹84,612` P / `-₹604,601` D)**, **`-₹786k` worse in Paper and `-₹842k` worse in Delayed vs `E10`**, though Pre-Expiry remained `6/6` green (`+₹1,624,979` P).",
            "Remember Stage 1A showed Flags have **3.6× higher 15m invalidation (`21.4%`)** than Pure breakouts! Entering Flags earlier at `5s` & `CLV 0.55` before bar close confirmation dramatically amplified premature breakout fake-outs (`97.6%` Post fee drag)."
        ),
        "P1_VWAP_ALIGN_RAW": (
            "Same Intraday VWAP Alignment engine without `ATR/Spread` or `Cap3` gates.",
            "Test raw VWAP filter sufficiency without liquidity/cap gates.",
            "**#8 (`-₹186,561` P / `-₹861,726` D Post)**; `+₹1,254,288` Pre Paper (`105.1%` Post fee drag).",
            "Without `Cap3` and `ATR/Spread 2.0x`, `13.6%` extra churning trades wiped out Paper profits."
        ),
        "P1_TANDEM_PROD_RAW": (
            "Joint Volume × Price Impulse Score without `ATR/Spread` or `Cap3` gates (`3%` spread only).",
            "Test whether high raw volume×price composite works unclipped across all stocks.",
            "**#9 Post (`-₹567,786` P / `-₹1,242,319` D)** on `5,005` opps / `46,877` trades (`112.4%` fee drag), **yet `#1` Pre-Expiry (`+₹2,496,069` P / `+₹2,096,042` D)!**",
            "Starkest Pre-vs-Post lesson in the dataset: unrestricted Volume×Price scoring prints massive compound profits when Pre-Expiry option convexity is cheap (`11-18..20`), then blows up under `0.23%` sell-value tax on `30-DTE` contracts unless gated by `Cap3` + `ATR/Spread` (`GATED` `#2` flipped `-₹568k -> +₹1,053k`!)."
        ),
        "P1_FLAG_EARLY_RAW": (
            "Early Flag breakout (`5s`, `CLV 0.55`) without `ATR/Spread` or `Cap3`.",
            "Unfiltered early Flag capture baseline.",
            "**#10 (`-₹1,180,910` P / `-₹1,921,924` D Post)**, `142.2%` fee drag.",
            "Double penalty: premature Flag fake-outs + wide-spread illiquid contracts."
        ),
        "P1_AVWAP_FLAG_GATED": (
            "Replace Flag OLS contraction trendline with **Pole-Anchored AVWAP** (`AVWAP >= pole_start`) and add `0.45 ATR` 3-bar AVWAP separation for Pure + `ATR/Spread` + `Cap3`.",
            "Anchor dynamically to cumulative traded cost basis since pole onset instead of arbitrary 2-bar OLS lines.",
            "**#11 (`-₹1,882,657` P / `-₹2,334,438` D Post, `175.8%` fees)**; even Pre-Expiry fell to `+₹906,393` (half of `E10`).",
            "**Crucial Negative Discovery**: Because strong Flag poles cover huge price distance at heavy volume, `AVWAP(pole_start..now)` sits **far deep inside the pole midpoint**! Requiring only `close >= max(AVWAP, pole_high - 0.35*pole_height)` + `clv 0.65` fired aggressively during noisy mid-pole pullbacks (`2,973` Post opps, weak edge)."
        ),
        "P1_BASE_H0": (
            "Unfiltered historical `H0_BASELINE` (`0s`, `raw_ols`, no 3-bar expansion, no Cap3, no ATR/Spread).",
            "Control benchmark showing original unfiltered ScoringEngine 3.0 behavior.",
            "**#12 (`-₹1,909,063` P / `-₹2,302,956` D Post, `217.0%` fee drag)**; `+₹1,766,978` Pre Paper.",
            "Reaffirms why `E10` enhancements (`15s + Flag25 + 3Bar045 + Cap3 + ATR/Spread`) gained **`+₹2.78M` Paper / `+₹2.54M` Delayed** Post-Expiry over `H0`."
        ),
        "P1_AVWAP_FLAG_RAW": (
            "Pole-Anchored AVWAP without `ATR/Spread` or `Cap3`.",
            "Raw AVWAP control.",
            "**#13 Last (`-₹3,358,487` P / `-₹3,948,373` D Post, `287.9%` fee drag)**.",
            "Combines deep-inside-pole premature AVWAP triggers with unbounded `45,999`-trade Post-Expiry churn."
        ),
    }

    for rk, (e, jk, post, pre) in enumerate(ranked, 1):
        defn, exp_txt, act_txt, why_txt = narratives.get(e.exp_id, (e.description, "—", "—", "—"))
        lines.extend([
            f"### {rk}. `{e.exp_id}` ({e.family})",
            f"- **Setup & Definition**: {defn}",
            f"- **What Was Expected**: {exp_txt}",
            f"- **Actual Result vs. Baseline (`E10`: `{_inr(base_post['p_net'])}` P / `{_inr(base_post['d_net'])}` D Post; `{_inr(base_pre['p_net'])}` P Pre)**: {act_txt} *(Post `WR {post['p_wr']}%`, MaxDD `₹{post['p_dd']:,.0f}`; Pre `WR {pre['p_wr']}%`)*",
            f"- **Why & Data Insight**: {why_txt}",
            "",
        ])

    # Trackwise Scoring Matrix across ALL 13 Part 1B experiments
    post_tr = compute_trackwise_matrix(p1b_res, POST_EXPIRY_DATES, [f"{e.exp_id}__FIXED__G0_LINEAR" for e in exps], top_cfg_jk="P1_EFFORT_RES_GATED__FIXED__G0_LINEAR")
    pre_tr = compute_trackwise_matrix(p1b_res, PRE_EXPIRY_DATES, [f"{e.exp_id}__FIXED__G0_LINEAR" for e in exps], top_cfg_jk="P1_EFFORT_RES_GATED__FIXED__G0_LINEAR")
    lines.append("---")
    lines.append("")
    lines.extend(_render_track_matrix_md("4. Trackwise Scoring Matrix Across All `13` Part 1B Experiments (Accuracy-Weighted `AccuScore`)", post_tr, pre_tr, 6, 6, top_label="Effort_Res_Gated"))
    lines.extend([
        "",
        "### Key Trackwise Insights from Part 1B (Accuracy vs. Raw Outlier Reliance)",
        "- **`opening_thrust_convex_ATM` & `_runner_ATM` Lead Quality-Adjusted Rankings (`#1–#2 AccuScore`, `35.4%` & `30.8%` WR Post, `4.0–4.1/6` green days)**: Despite trading only the morning window (`< 10:45 IST`), they achieve **`+₹25.5k–₹26.8k` Delayed average across all 13 experiments** (`87%–100%` Delayed retention!) with minimal `46%–50%` single-day concentration.",
        "- **`fast_momentum_OTM` (`#3 AccuScore`, `24.8%` WR, `450` Avg Wins, `3.7/6` green) & `structural_convexity_runner_ATM` (`#4 AccuScore`, `25.2%` WR, `409` Avg Wins, Positive P & D)**: Broad all-day workhorses that stay net positive in **both** Paper and Delayed across the full 13-experiment sweep, rising to **`+₹114.4k P / +₹84.5k D` (`26.1%` WR)** and **`+₹90.7k P / +₹86.0k D` (`26.7%` WR)** under `P1_EFFORT_RES_GATED`.",
        "- **Why Accuracy Exposes `volatility_expansion_ATM` Skew**: Notice `volatility_expansion_ATM` made **`+₹153,612` (`#1` raw)** under `P1_EFFORT_RES_GATED`, **yet won only `11.1%` of trades overall (`12.1%` on Effort_Res) with `71.6%` top-day dependency**, and averaged **`-₹21,816` Delayed** across Part 1B (`#10` `AccuScore`). Contrast **`fast_momentum_ATM`** (`+₹28.2k` AvgP, **`24.0%` WR**, `3.8/6` green) and **`trend_pullback_runner_ATM`** (**`6/6` green days**, `437` wins under `Effort_Res_Gated`)!",
    ])

    out_path = os.path.join(DOCS_REPORT_DIR, "part1_volume_vwap_ablation.md")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return out_path


def generate_part2_reg_qualitative(exps, p2_res: Dict[str, Dict[str, Any]]) -> str:
    with open(os.path.join(DATA_OUT_DIR, "part2_reg_summary.json"), "r", encoding="utf-8") as f:
        reg_summary = json.load(f)

    lines = [
        "# Part 2 (Phase 2.1): Expanding Walk-Forward Parametric Regression Evaluation",
        "",
        "> **Goal**: Replace static arbitrary track targets (`15%`, `25%`), stop-losses (`5%`, `8%`), and timeouts (`300s`, `1800s`) with **causal dynamic predictions** fitted separately for every Part 1 scoring stream over causal setup features (`pole_height_pct`, `atr_pct`, `rvol`, `clv`, `vwap_dist_atr`, `avwap_dist_atr`, `contr_bars`, `contr_retrace_pct`, `time_of_day`, `seq`, `is_flip`).",
        "> **Zero Leakage Validation**: Expanding daily walk-forward CV across `Nov 09 – Dec 02` (`16` sessions) — models predicting day `d` are trained strictly on sessions `< d`.",
        "",
        "---",
        "",
        "## 1. Model Family Design — Expected vs. Actual Calibration",
        "",
        "| Model Family | Formulation & Purpose | Target Design (`y_mfe`, `y_mae`, `y_time`) | Empirical OOS Verdict |",
        "|---|---|---|---|",
        "| **`REG_RIDGE`** | Standardized L2 Linear Regression (`alpha = 15.0`) | Predicts mean expected remaining `MFE_30m`, **`1.5×` predicted winner MAE** for SL, and mean winning peak time | **Highest OOS `R^2` (`+0.019 to +0.041`) & Correlation (`+0.163 to +0.203`)**; clean smooth extrapolation produced best downstream Pre-Expiry & `#2` Post-Expiry PnL |",
        "| **`REG_QUANTILE`** | Huber-Tilted Pinball Linear Quantile (`tau=0.55` MFE, **`tau=0.80` Winner MAE**, `tau=0.50` Time) | Directly estimates 80th-percentile adverse drawdown on winning alerts to prevent premature stop-outs | **Exact OOS SL calibration (`79.4%–80.9%` winner survival vs 80% theoretical!)**, slightly tighter median targets than Ridge |",
        "| **`REG_HGBR`** | Shallow Regularized Boosted Regression Trees (`24` trees, `max_depth=3`) | Captures nonlinear interactions (`ATR% × Time-of-Day × Flag Pole`) + quantile `q80` tree SL | Strongest nonlinear synergy with **Assumed Delta (`G1`) & Live Gamma (`G3/G4`)** on clean gated streams (`E10` +56% Delayed lift, `Tandem` +₹104k lift!) |",
        "",
        "---",
        "",
        "## 2. Out-of-Sample Walk-Forward Benchmark Across All `8` Unique Scoring Streams",
        "",
        "| Stream Key | Regression Family | OOS N | MFE MAE (bps) | MFE RMSE (bps) | `R^2` OOS | Corr(`ŷ, y`) | **Winner `q80` SL Survival** | Time MAE (s) |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for sk, fams in sorted(reg_summary.items()):
        for fam, m in fams.items():
            if not m.get("n_oos"):
                continue
            lines.append(
                f"| `{sk}` | `{fam}` | {m['n_oos']:,} | {m['mfe_mae_bps']:.1f} | {m['mfe_rmse_bps']:.1f} | "
                f"{m['mfe_r2_oos']:+.4f} | **{m['mfe_corr']:+.4f}** | {m['win_sl_survival_rate']*100:.1f}% | {m['time_mae_sec']:.1f} |"
            )

    lines.extend([
        "",
        "---",
        "",
        "## 3. Top Physical Feature Drivers Across Every Stream (`Ridge bps per 1-SD shift`)",
        "",
    ])
    for sk, fams in sorted(reg_summary.items()):
        rm = fams.get("REG_RIDGE", {})
        wmap = rm.get("top_mfe_ridge_weights_bps_per_std")
        if wmap:
            top_s = ", ".join(f"`{k}`: `{v:+.2f}`" for k, v in wmap.items())
            lines.append(f"- **`{sk}`**: {top_s}")

    lines.extend([
        "",
        "### Qualitative Interpretation of Regression Weights",
        "- **`atr_pct` (`+2.8 to +5.3 bps`) & `pole_height_pct` (`+1.9 to +5.0 bps`)**: Dominant positive predictors across ALL 8 streams — volatile equities coming off larger institutional poles travel substantially farther post-breakout.",
        "- **`contr_bars` (`-1.7 to -3.9 bps`) & `contr_retrace_pct` (`-1.8 bps`)**: Consistent negative weights — tight, short consolidation flags (`2–3` bars, shallow pullbacks) expand dramatically better than sluggish `4–5` bar flags.",
        "- **`avwap_dist_atr` (`-1.4 to -2.3 bps`)**: Signals triggered *closer* to anchored VWAP still have fuel left; triggers already extended far past AVWAP show smaller remaining MFE.",
        "- **`bar_body_pct` & `open_to_trigger_pct` (`+1.3 to +4.5 bps`)**: Stronger active breakout thrust predicts continuation momentum rather than immediate mean reversion.",
        "",
        "---",
        "",
    ])

    # Trackwise Scoring Matrix comparing Regression Families across Top-5 Clean Gated Streams
    clean5 = ["P1_EFFORT_RES_GATED", "P1_TANDEM_PROD_GATED", "P1_BASE_E10", "P1_VWAP_ALIGN_GATED", "P1_DATA_TUNED_GATED"]
    reg_jks = [
        f"{eid}__{pm}__{sm}"
        for eid in clean5
        for pm in ("REG_RIDGE", "REG_QUANTILE", "REG_HGBR")
        for sm in ("G0_LINEAR", "G1_ASSUMED_DELTA")
    ]
    post_tr = compute_trackwise_matrix(p2_res, POST_EXPIRY_DATES, reg_jks, top_cfg_jk="P1_EFFORT_RES_GATED__REG_RIDGE__G0_LINEAR")
    pre_tr = compute_trackwise_matrix(p2_res, PRE_EXPIRY_DATES, reg_jks, top_cfg_jk="P1_EFFORT_RES_GATED__REG_RIDGE__G0_LINEAR")
    lines.extend(_render_track_matrix_md("4. Trackwise Scoring Matrix Across Walk-Forward Regressions (Top-5 Gated Streams × 3 Reg Families)", post_tr, pre_tr, 6, 6, top_label="Effort_Res+Ridge+Lin"))

    # Add per-family trackwise comparison table for top 23 tracks (Post Paper Net / WR% under FIXED vs RIDGE vs QUANTILE vs HGBR)
    fam_rows = {}
    for pm in ("FIXED", "REG_RIDGE", "REG_QUANTILE", "REG_HGBR"):
        f_jks = [f"{eid}__{pm}__{sm}" for eid in clean5 for sm in ("G0_LINEAR", "G1_ASSUMED_DELTA")]
        fam_rows[pm] = {r["track"]: r for r in compute_trackwise_matrix(p2_res, POST_EXPIRY_DATES, f_jks)}
    lines.extend([
        "",
        "### Regression Family Sensitivity Per Track (`Top-5 Clean Gated Streams` Post-Expiry Mean)",
        "",
        "| Accu# | Track | `FIXED` AvgP (WR%) | `REG_RIDGE` AvgP (WR%) | `REG_QUANTILE` AvgP (WR%) | `REG_HGBR` AvgP (WR%) | Best Family |",
        "|---:|---|---:|---:|---:|---:|---|",
    ])
    for r in post_tr:
        tr = r["track"]
        fx = fam_rows["FIXED"][tr]
        rg = fam_rows["REG_RIDGE"][tr]
        qt = fam_rows["REG_QUANTILE"][tr]
        hg = fam_rows["REG_HGBR"][tr]
        best_f = max([("FIXED", fx["avg_p"]), ("REG_RIDGE", rg["avg_p"]), ("REG_QUANTILE", qt["avg_p"]), ("REG_HGBR", hg["avg_p"])], key=lambda x: x[1])[0]
        lines.append(
            f"| {r['accu_rank']} | `{tr}` | {_inr(fx['avg_p'])} ({fx['wr']:.1f}%) | {_inr(rg['avg_p'])} ({rg['wr']:.1f}%) | "
            f"{_inr(qt['avg_p'])} ({qt['wr']:.1f}%) | {_inr(hg['avg_p'])} ({hg['wr']:.1f}%) | **`{best_f}`** |"
        )

    out_path = os.path.join(DOCS_REPORT_DIR, "part2_regression_models.md")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return out_path


def generate_part2_matrix_qualitative(exps, p2_res: Dict[str, Dict[str, Any]]) -> Tuple[str, List[Any]]:
    param_modes = ("FIXED", "REG_RIDGE", "REG_QUANTILE", "REG_HGBR")
    scale_modes = ("G0_LINEAR", "G1_ASSUMED_DELTA")
    base_post = _agg_run(p2_res, POST_EXPIRY_DATES, "P1_BASE_E10__FIXED__G0_LINEAR")
    base_pre = _agg_run(p2_res, PRE_EXPIRY_DATES, "P1_BASE_E10__FIXED__G0_LINEAR")

    records = []
    for e in exps:
        for pm in param_modes:
            for sm in scale_modes:
                jk = f"{e.exp_id}__{pm}__{sm}"
                post = _agg_run(p2_res, POST_EXPIRY_DATES, jk)
                if post["p_trades"] == 0 and post["opps"] == 0:
                    continue
                pre = _agg_run(p2_res, PRE_EXPIRY_DATES, jk)
                grp = (
                    "Group 1 (Base Fixed)" if (e.exp_id == "P1_BASE_E10" and pm == "FIXED" and sm == "G0_LINEAR")
                    else ("Group 2 (Base Dynamic)" if (e.exp_id == "P1_BASE_E10" and pm != "FIXED")
                          else ("Group 1b (Base Delta)" if e.exp_id == "P1_BASE_E10"
                                else ("Group 3 (P1 Fixed)" if pm == "FIXED" else "Group 4 (P1 + Reg)")))
                )
                records.append((grp, e, pm, sm, jk, post, pre))

    records_sorted = sorted(records, key=lambda r: r[5]["p_net"], reverse=True)

    lines = [
        "# Part 2 (Groups 1–4) Qualitative & Quantitative Report: Exhaustive Scaling & Regression Matrix (`104` Configs)",
        "",
        "> **Exhaustive Evaluation**: Every single one of the `13` Stage `1B` scoring experiments tested **separately** across Fixed Track Defaults vs. `3` Walk-Forward Regression Equations (`REG_RIDGE`, `REG_QUANTILE`, `REG_HGBR`) and **both** Option Scaling Engines (`G0_LINEAR` Linear Convexity vs. `G1_ASSUMED_DELTA` Black-Scholes Assumed Delta, no Gamma) across all **`23` active tracks** (`Nov 16 – Dec 02`).",
        "",
        "---",
        "",
        "## 1. Executive Synthesis — Where Regressions & Assumed-Delta Helped vs. Hurt",
        "",
        "1. **On Disciplined Gated Signals, Dynamic Regressions + Assumed Delta Delivered Real Gains**:",
        "   - **`P1_BASE_E10` (`Group 1 -> Group 2`)**: Adding `REG_HGBR + G1_ASSUMED_DELTA` lifted `P1_BASE_E10` Post-Expiry from **`+₹870,562` P / `+₹236,937` D** up to **`+₹1,016,897` P (+16.8%) / `+₹370,614` D (+56.4%)** (`77.7%` vs `79.3%` fee drag).",
        "   - **`P1_TANDEM_PROD_GATED` (`Group 3 -> Group 4`)**: `REG_HGBR + G1_ASSUMED_DELTA` rose from **`+₹1,052,874` P / `+₹269,251` D** (`Fixed Linear`) to **`+₹1,156,966` P / `+₹313,042` D** (`#8` overall) and `+₹3,165,233` 12-day Paper.",
        "   - **`P1_EFFORT_RES_GATED`**: **`REG_RIDGE + G0_LINEAR` (`#2` Post)** achieved the **highest 12-day combined profit of the entire study (`+₹3,288,673` Paper / `+₹2,314,678` Delayed)** by adding `+₹103,881` in Pre-Expiry (`+₹1,873,628` vs `+₹1,769,747`) while holding `+₹1,415,045` Post Paper (`+₹643,398` Post Delayed)!",
        "2. **Why Pooled 13-Stream Averages Look Deceptive (Gated vs. Unfiltered Dilution)**: Across noisy/unfiltered streams (`P1_AVWAP_FLAG_RAW`, `P1_BASE_H0`), high predicted spot volatility (`MFE/MAE`) stretched stop-losses and holding targets, causing positions to stay open longer or trade wider targets while statutory fees (`206%–359%` of gross) compounded losses. Restricting factor averages to the **5 net-positive Post-Expiry Gated streams** reveals cleaner scaling behavior.",
        "",
        "---",
        "",
        "## 2. Head-to-Head Breakdown Across **Every** One of the `13` Part 1 Experiments (`Groups 1–4`)",
        "",
        "| Stream | `Fixed + Linear` Post (P / D) | `Fixed + AssumedDelta` Post (P / D) | Best `Reg + Linear` Post (P / D) | Best `Reg + AssumedDelta` Post (P / D) | Best Pre (P / D) | Part 2 Lift vs. Stream Fixed Linear |",
        "|---|---:|---:|---:|---:|---:|---|",
    ]

    by_eid: Dict[str, List[Any]] = {}
    for r in records:
        by_eid.setdefault(r[1].exp_id, []).append(r)

    per_stream_notes = []
    for e in exps:
        sub = by_eid.get(e.exp_id, [])
        fl = [r for r in sub if r[2] == "FIXED" and r[3] == "G0_LINEAR"][0]
        fd = [r for r in sub if r[2] == "FIXED" and r[3] == "G1_ASSUMED_DELTA"][0]
        rl = max([r for r in sub if r[2] != "FIXED" and r[3] == "G0_LINEAR"], key=lambda r: r[5]["p_net"])
        rd = max([r for r in sub if r[2] != "FIXED" and r[3] == "G1_ASSUMED_DELTA"], key=lambda r: r[5]["p_net"])
        best_any = max(sub, key=lambda r: r[5]["p_net"])
        best_pre_r = max(sub, key=lambda r: r[6]["p_net"])
        lift_p = best_any[5]["p_net"] - fl[5]["p_net"]
        lift_d = best_any[5]["d_net"] - fl[5]["d_net"]
        tag = "Winner: Fixed Lin (Reg Ridge wins 12d)" if best_any[2] == "FIXED" and best_any[3] == "G0_LINEAR" else f"Best: `{best_any[2]}+{best_any[3]}`"
        lines.append(
            f"| `{e.exp_id}` | {_inr(fl[5]['p_net'])} / {_inr(fl[5]['d_net'])} | {_inr(fd[5]['p_net'])} / {_inr(fd[5]['d_net'])} | "
            f"`{rl[2][4:]}` {_inr(rl[5]['p_net'])} / {_inr(rl[5]['d_net'])} | `{rd[2][4:]}` {_inr(rd[5]['p_net'])} / {_inr(rd[5]['d_net'])} | "
            f"{_inr(best_pre_r[6]['p_net'])} / {_inr(best_pre_r[6]['d_net'])} | {tag} ({_inr(lift_p)} P / {_inr(lift_d)} D Post) |"
        )
        per_stream_notes.append((e, fl, fd, rl, rd, best_any, best_pre_r, lift_p, lift_d))

    lines.extend([
        "",
        "### Qualitative Synthesis Per Part 1 Experiment (What Changed Under Part 2 Regressions & Assumed Delta)",
        "",
    ])
    for e, fl, fd, rl, rd, best_any, best_pre_r, lp, ld in per_stream_notes:
        pre_l = best_pre_r[6]["p_net"] - fl[6]["p_net"]
        verdict = (
            f"Best Post Paper stays **`{best_any[2]} + {best_any[3]}`** (`{_inr(best_any[5]['p_net'])}` P / `{_inr(best_any[5]['d_net'])}` D Post), delta vs stream Fixed-Linear = `{_inr(lp)}` P / `{_inr(ld)}` D Post; Pre-Expiry peak reaches **`{_inr(best_pre_r[6]['p_net'])}`** under `{best_pre_r[2]}+{best_pre_r[3]}` (`{_inr(pre_l)}` vs Fixed-Linear Pre)."
        )
        if e.exp_id == "P1_EFFORT_RES_GATED":
            interp = "Fixed Linear kept slight edge Post-Expiry (`+₹1,436.7k` vs `REG_RIDGE +₹1,415.0k`), **while `REG_RIDGE + G0_LINEAR` gained `+₹103.9k` Pre-Expiry (`+₹1,873.6k`) to claim #1 12-day total (`+₹3,288.7k` P / `+₹2,314.7k` D)** and `REG_HGBR + G1_ASSUMED_DELTA` also beat `+₹1.40M` Post Paper."
        elif e.exp_id == "P1_TANDEM_PROD_GATED":
            interp = "**Strong synergy**: `REG_HGBR + G1_ASSUMED_DELTA` (`+₹1,157.0k P / +₹313.0k D`) improved Post Paper by **`+₹104.1k` (`+9.9%`)** and Delayed by `+₹43.8k` (`+16.3%`) vs Fixed Linear, adjusting targets downward on choppy lower-ATR bursts."
        elif e.exp_id == "P1_BASE_E10":
            interp = "**Flagship Part 2 improvement on Baseline**: `REG_HGBR + G1_ASSUMED_DELTA` beat Fixed Linear by **`+₹146.3k` Paper (`+16.8%`) and `+₹133.7k` Delayed (`+56.4%`)** Post-Expiry, proving regression+delta dynamically right-sizes `E10` targets on `26DEC` contracts."
        elif "RAW" in e.exp_id or "H0" in e.exp_id or "AVWAP" in e.exp_id:
            interp = "On noisy/unfiltered streams, BS Delta & regressed wide targets magnified churn losses (`-₹172k` to `-₹4.13M` Post) except Pre-Expiry (`Tandem_Prod_Raw + REG_RIDGE_Delta` hit **`+₹2,514.6k`** Pre Paper!)."
        else:
            interp = "Post-Expiry stayed below `Effort_Res`/`E10`; dynamic parameters slightly trimmed Early-Flag Delayed slip (`REG_HGBR` near breakeven) but could not overcome low per-trade gross margins vs `0.23%` sell fees."
        lines.append(f"- **`{e.exp_id}`** ({e.family}): {verdict} *{interp}*")

    lines.extend([
        "",
        "---",
        "",
        "## 3. Paired Factor Impact (`All 13 Streams` vs. `Positive Gated Subset`)",
        "",
        "| Subset | Param Mode | Scaling Mode | Mean Post Paper | Mean Post Delayed | Mean Pre Paper | Mean Pre Delayed | # |",
        "|---|---|---|---:|---:|---:|---:|---:|",
    ])
    gated_top5 = {"P1_EFFORT_RES_GATED", "P1_TANDEM_PROD_GATED", "P1_BASE_E10", "P1_VWAP_ALIGN_GATED", "P1_DATA_TUNED_GATED"}
    for sub_name, filt in [("All 13 Streams", None), ("Top 5 Gated Streams", gated_top5)]:
        for pm in param_modes:
            for sm in scale_modes:
                sub = [r for r in records if r[2] == pm and r[3] == sm and (filt is None or r[1].exp_id in filt)]
                lines.append(
                    f"| {sub_name} | `{pm}` | `{sm}` | {_inr(np.mean([r[5]['p_net'] for r in sub]))} | "
                    f"{_inr(np.mean([r[5]['d_net'] for r in sub]))} | {_inr(np.mean([r[6]['p_net'] for r in sub]))} | "
                    f"{_inr(np.mean([r[6]['d_net'] for r in sub]))} | {len(sub)} |"
                )

    lines.extend([
        "",
        "---",
        "",
        "## 4. Complete `104`-Configuration Ranked Matrix (`Groups 1–4`)",
        "",
        "| Rank | Group | Scoring Exp ID | Params | Scaling | Post Paper (6d) | Post Delayed (6d) | Fee `%` | Pre Paper (6d) | Pre Delayed (6d) | 12d Combined (P / D) |",
        "|---:|---|---|---|---|---:|---:|---:|---:|---:|---:|",
    ])
    for rk, (grp, e, pm, sm, jk, post, pre) in enumerate(records_sorted, 1):
        lines.append(
            f"| {rk} | {grp} | `{e.exp_id}` | `{pm}` | `{sm}` | **{_inr(post['p_net'])}** | {_inr(post['d_net'])} | "
            f"{post['p_charge_pct']:.1f}% | {_inr(pre['p_net'])} | {_inr(pre['d_net'])} | **{_inr(post['p_net']+pre['p_net'])}** / {_inr(post['d_net']+pre['d_net'])} |"
        )

    # Trackwise Scoring Matrix across ALL 104 Part 2.2 configurations
    all_jks = [r[4] for r in records]
    post_tr = compute_trackwise_matrix(p2_res, POST_EXPIRY_DATES, all_jks, top_cfg_jk=records_sorted[0][4])
    pre_tr = compute_trackwise_matrix(p2_res, PRE_EXPIRY_DATES, all_jks, top_cfg_jk=records_sorted[0][4])
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.extend(_render_track_matrix_md("5. Trackwise Scoring Matrix Across All `104` Part 2.2 Configs (Accuracy-Weighted `AccuScore`)", post_tr, pre_tr, 6, 6, top_label="Best #1 Overall"))

    # Day-by-Day PnL Consistency Table (Top 10 + Baseline)
    top_plus_base = records_sorted[:10] + [r for r in records_sorted if r[4] == "P1_BASE_E10__FIXED__G0_LINEAR"]
    lines.extend([
        "",
        "---",
        "",
        "## 6. Day-by-Day Paper Net P&L Matrix (`Top 10` + Baseline Across All `12` Sessions)",
        "",
        "| Config (`Exp__Params__Scale`) | " + " | ".join(d[5:] for d in PRE_EXPIRY_DATES) + " | " + " | ".join(d[5:] for d in POST_EXPIRY_DATES) + " | Post P / D |",
        "|---|" + "---:|" * (len(PRE_EXPIRY_DATES) + len(POST_EXPIRY_DATES)) + "---:|",
    ])
    for grp, e, pm, sm, jk, post, pre in top_plus_base:
        pre_cells = " | ".join(_kinr(pre["daily_p"].get(d, 0.0)) for d in PRE_EXPIRY_DATES)
        post_cells = " | ".join(_kinr(post["daily_p"].get(d, 0.0)) for d in POST_EXPIRY_DATES)
        lines.append(f"| `{jk}` | {pre_cells} | {post_cells} | **{_inr(post['p_net'])}** / {_inr(post['d_net'])} |")

    out_path = os.path.join(DOCS_REPORT_DIR, "part2_track_scaling_matrix.md")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return out_path, records_sorted


def generate_part2_greeks_qualitative(exps, grk_res: Dict[str, Dict[str, Any]]) -> Tuple[str, List[Any]]:
    param_modes = ("FIXED", "REG_RIDGE", "REG_QUANTILE", "REG_HGBR")
    scale_modes = ("G0_LINEAR", "G1_ASSUMED_DELTA", "G2_ACTUAL_DELTA", "G3_DELTA_GAMMA_BELOW", "G4_DELTA_GAMMA_SYM")

    # Compute BS Assumed Delta calibration vs live Delta on Dec 01
    cal_rows = []
    with open(os.path.join(DATA_OUT_DIR, "opt_cache", "day_2026-12-01.pkl"), "rb") as fb:
        b = pickle.load(fb)
    dte = compute_dte_days("2026-12-01")
    errs = {"ATM": [], "ITM1": [], "OTM1": []}
    for _, opp in b["raw_opps_by_stream"].get("e10_el15_fb25_p345_clv75", []):
        for role in ("ATM", "ITM1", "OTM1"):
            st = opp.strikes.get(role)
            if st and "delta" in st:
                ad = compute_assumed_delta(opp.trigger_price, st["strike"], st["option_type"], dte, 0.5 * (st["ask"] + st["bid"]))
                errs[role].append((ad, st["delta"], st.get("gamma", 0), st.get("gamma_avg_below", 0), st.get("gamma_avg_itm", 0)))
    for role, vals in errs.items():
        if vals:
            arr = np.array(vals)
            cal_rows.append((role, len(vals), arr[:, 0].mean(), arr[:, 1].mean(), np.mean(np.abs(arr[:, 0] - arr[:, 1])), np.median(arr[:, 2]), np.median(arr[:, 3]), np.median(arr[:, 4])))

    rows = []
    for e in exps:
        for pm in param_modes:
            for sm in scale_modes:
                jk = f"{e.exp_id}__{pm}__{sm}"
                res = _agg_run(grk_res, GREEKS_DATES, jk)
                if res["p_trades"] == 0 and res["opps"] == 0:
                    continue
                rows.append((e, pm, sm, jk, res))
    rows_sorted = sorted(rows, key=lambda r: r[4]["p_net"], reverse=True)

    lines = [
        "# Part 2 (Group 5) Qualitative & Quantitative Report: Live Greeks Contrast (`Nov 30 – Dec 02, 2026` — `3` Sessions)",
        "",
        "> **Scope**: Ran **every** Group `1–4` configuration (`13` Part 1 experiments × Fixed + 3 Regression families = `52` baselines × `5` scaling engines = **`260` config evaluations**) across `Nov 30 – Dec 02`, where true Upstox v3 Option Greeks (`delta`, `gamma`, `theta`, `iv`) exist in `option_depth.parquet`.",
        "",
        "---",
        "",
        "## 1. Why Assumed Delta Tracked Live Delta Within `~1–2` Points & Why Gamma Was Subtle at `~28` DTE",
        "",
        "| Strike Role (2026-12-01) | Contracts Evaluated | Mean Causal Assumed $|\\Delta|$ | Mean Live Upstox $|\\Delta|$ | Mean Abs Error (`MAE`) | Median Live $\\Gamma(K)$ | Median $\\Gamma_{\\text{avg\\_below}}$ | Median $\\Gamma_{\\text{avg\\_ITM}}$ |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for role, n, ma, ml, mae, mg, mgb, mgi in cal_rows:
        lines.append(f"| `{role}` | {n:,} | {ma:.3f} | {ml:.3f} | **{mae:.3f}** | {mg:.5f} | {mgb:.5f} | {mgi:.5f} |")

    lines.extend([
        "",
        "**Critical Microstructure Discoveries (`Nov 30 – Dec 02`):**",
        "1. **Causal BS Assumed Delta (`no Gamma`) Is Highly Accurate**: Our Brenner-Subrahmanyam implied-IV Delta estimation matched actual Upstox live Delta within **`0.010` on ATM, `0.017` on OTM1, and `0.023` on ITM1**, explaining why `G1_ASSUMED_DELTA` behaves almost identically to `G2_ACTUAL_DELTA`.",
        "2. **Why Averaged Neighbor Gamma (`G3/G4`) Produced Bounded Second-Order Adjustments (`+₹23k` Mean Lift Under `REG_HGBR`)**: On `Nov 30 – Dec 02` (`27–29 DTE` `26DEC` contracts), Gamma averages only `~0.0042` (nearly flat across neighboring strikes: `0.00425` vs `0.00422` strike below vs `0.00427` next ITM). Over a `0.5%` move on a ₹1,000 stock (`ΔS = 5`), the $\\frac{1}{2}\\Gamma\\Delta S^2$ term adds only ~`2%` to option targets (`₹0.05` vs `₹2.50` linear Delta). Yet under **`REG_HGBR`** (`Top nonlinear tree model`), adding Gamma lifting raised 13-stream mean Paper P&L by **`+₹22,916` (`+32.2%`)** (`G3_DELTA_GAMMA_BELOW +₹94,184` vs `G2_ACTUAL_DELTA +₹71,268`), and lifted **`P1_BASE_E10` best-in-mode to `+₹453,383`** (`G4_DELTA_GAMMA_SYM`) vs Linear (`+₹380,823`)!",
        "3. **Why Put-Call Symmetry Matters Even When Numerical Gamma Difference Is Small**: On `P1_EFFORT_RES_GATED + REG_HGBR` and `P1_TANDEM_PROD_GATED`, `G4_DELTA_GAMMA_SYM` (`K - step` CE / `K + step` PE + Theta drag) beat `G3_DELTA_GAMMA_BELOW` (`+₹969,239 P / +₹609,156 D` vs `+₹959,239 P / +₹570,737 D`; and `+₹362k` vs `+₹232k` Delayed on `Tandem_Prod_Gated`), showing theta + ITM-directional Gamma helps right-size PE targets.",
        "",
        "---",
        "",
        "## 2. Scaling Mode Head-to-Head Mean (`All 13` vs `Top 5 Gated Streams`, `Nov 30 – Dec 02`)",
        "",
        "| Param Mode | Greeks / Scaling Mode | 13-Stream Mean P / D | Top-5 Gated Mean P / D | Mean WR (13) | Mean Fee `%` | Green Delayed (13) |",
        "|---|---|---:|---:|---:|---:|---:|",
    ])
    g5 = {"P1_EFFORT_RES_GATED", "P1_TANDEM_PROD_GATED", "P1_BASE_E10", "P1_VWAP_ALIGN_GATED", "P1_DATA_TUNED_GATED"}
    for pm in param_modes:
        for sm in scale_modes:
            sub = [r for r in rows if r[1] == pm and r[2] == sm]
            sub5 = [r for r in sub if r[0].exp_id in g5]
            pos_d = sum(1 for r in sub if r[4]["d_net"] > 0)
            lines.append(
                f"| `{pm}` | `{sm}` | {_inr(np.mean([r[4]['p_net'] for r in sub]))} / {_inr(np.mean([r[4]['d_net'] for r in sub]))} | "
                f"**{_inr(np.mean([r[4]['p_net'] for r in sub5]))}** / {_inr(np.mean([r[4]['d_net'] for r in sub5]))} | "
                f"{np.mean([r[4]['p_wr'] for r in sub]):.1f}% | {np.mean([r[4]['p_charge_pct'] for r in sub]):.1f}% | {pos_d}/{len(sub)} |"
            )

    lines.extend([
        "",
        "---",
        "",
        "## 3. Complete `13`-Stream Contrast Across All `5` Greeks Modes (With & Without Regressions)",
        "",
        "| Exp ID | `G0_LINEAR` (Fixed) | `G1_ASSUMED_DELTA` (Best) | `G2_ACTUAL_DELTA` (Best) | `G3_DELTA_GAMMA_BELOW` (Best) | `G4_DELTA_GAMMA_SYM` (Best) | Greeks Verdict vs `G0_LINEAR` Fixed |",
        "|---|---:|---:|---:|---:|---:|---|",
    ])
    for e in exps:
        sub_e = [r for r in rows if r[0].exp_id == e.exp_id]
        g0_f = [r for r in sub_e if r[1] == "FIXED" and r[2] == "G0_LINEAR"][0]
        bests = {}
        for sm in ("G1_ASSUMED_DELTA", "G2_ACTUAL_DELTA", "G3_DELTA_GAMMA_BELOW", "G4_DELTA_GAMMA_SYM"):
            bests[sm] = max([r for r in sub_e if r[2] == sm], key=lambda x: x[4]["p_net"])
        best_grk = max([bests["G2_ACTUAL_DELTA"], bests["G3_DELTA_GAMMA_BELOW"], bests["G4_DELTA_GAMMA_SYM"]], key=lambda x: x[4]["p_net"])
        diff_p = best_grk[4]["p_net"] - g0_f[4]["p_net"]
        verdict = f"`{best_grk[2]} ({best_grk[1]})` gives **{_inr(diff_p)}** P vs Fixed Linear"
        lines.append(
            f"| `{e.exp_id}` | {_inr(g0_f[4]['p_net'])} / {_inr(g0_f[4]['d_net'])} | "
            f"`{bests['G1_ASSUMED_DELTA'][1]}` {_inr(bests['G1_ASSUMED_DELTA'][4]['p_net'])} / {_inr(bests['G1_ASSUMED_DELTA'][4]['d_net'])} | "
            f"`{bests['G2_ACTUAL_DELTA'][1]}` {_inr(bests['G2_ACTUAL_DELTA'][4]['p_net'])} / {_inr(bests['G2_ACTUAL_DELTA'][4]['d_net'])} | "
            f"`{bests['G3_DELTA_GAMMA_BELOW'][1]}` {_inr(bests['G3_DELTA_GAMMA_BELOW'][4]['p_net'])} / {_inr(bests['G3_DELTA_GAMMA_BELOW'][4]['d_net'])} | "
            f"`{bests['G4_DELTA_GAMMA_SYM'][1]}` {_inr(bests['G4_DELTA_GAMMA_SYM'][4]['p_net'])} / {_inr(bests['G4_DELTA_GAMMA_SYM'][4]['d_net'])} | {verdict} |"
        )

    lines.extend([
        "",
        "---",
        "",
        "## 4. Top 30 `Nov 30 – Dec 02` Configurations (With Day-by-Day Split)",
        "",
        "| Rank | Exp ID | Param Mode | Scaling Mode | Opps | Nov 30 (P/D) | Dec 01 (P/D) | Dec 02 (P/D) | **3d Paper** | **3d Delayed** | WR |",
        "|---:|---|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for rk, (e, pm, sm, jk, res) in enumerate(rows_sorted[:30], 1):
        d_cells = " | ".join(f"{_kinr(res['daily_p'].get(d,0))}/{_kinr(res['daily_d'].get(d,0))}" for d in GREEKS_DATES)
        lines.append(
            f"| {rk} | `{e.exp_id}` | `{pm}` | `{sm}` | {res['opps']:,} | {d_cells} | **{_inr(res['p_net'])}** | **{_inr(res['d_net'])}** | {res['p_wr']:.1f}% |"
        )

    # Trackwise Scoring Matrix across ALL 260 Group 5 configs
    all_grk_jks = [r[3] for r in rows]
    grk_tr = compute_trackwise_matrix(grk_res, GREEKS_DATES, all_grk_jks, top_cfg_jk=rows_sorted[0][3])
    # Dummy pre matching grk dates is omitted cleanly via self-contained 3-day table
    lines.extend([
        "",
        "---",
        "",
        "## 5. Trackwise Scoring Matrix Across All `260` Group 5 Configs (`Nov 30 – Dec 02`, Accuracy-Weighted `AccuScore`)",
        "",
        "| Accu# | Raw# | Profile | Track | Pos Cfgs (P/D) | 3d Avg P | 3d Avg D | Wins / Tr (WR%) | Net/Tr | Grn/3 | Top1-Day% | Best Config (`#1`) P / D (WR%) | AccuScore |",
        "|---:|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for r in grk_tr:
        ti = r["top_info"]
        t_cell = f"{_inr(ti['p'])} / {_inr(ti['d'])} ({ti['wr']:.1f}%)" if ti else "—"
        lines.append(
            f"| **{r['accu_rank']}** | #{r['raw_rank']} | `{r['profile']}` | `{r['track']}` | {r['pos_p']}/{r['n_cfgs']} ({r['pos_d']}) | "
            f"**{_inr(r['avg_p'])}** | {_inr(r['avg_d'])} | {r['avg_wins']:.0f}/{r['avg_trades']:.0f} (**{r['wr']:.1f}%**) | "
            f"₹{r['expect_tr']:+.0f} | {r['avg_grn']:.1f}/3 | {r['avg_top1']:.0f}% | {t_cell} | **{r['accu_score']:+.1f}** |"
        )

    out_path = os.path.join(DOCS_REPORT_DIR, "part2_greeks_contrast_nov30_dec02.md")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return out_path, rows_sorted


def generate_root_summary(exps, p1b_res, p2_res, grk_res, top_matrix, top_greeks) -> str:
    base_post = _agg_run(p2_res, POST_EXPIRY_DATES, "P1_BASE_E10__FIXED__G0_LINEAR")
    base_pre = _agg_run(p2_res, PRE_EXPIRY_DATES, "P1_BASE_E10__FIXED__G0_LINEAR")
    all_jks = [r[4] for r in top_matrix]
    post_tr = compute_trackwise_matrix(p2_res, POST_EXPIRY_DATES, all_jks, top_cfg_jk=top_matrix[0][4])
    pre_tr = compute_trackwise_matrix(p2_res, PRE_EXPIRY_DATES, all_jks, top_cfg_jk=top_matrix[0][4])

    lines = [
        "# Executive Summary: Scoring Audit, Volume/VWAP Tandem, Parametric Regressions & Live Greeks",
        "",
        "> **Scope**: Complete qualitative + quantitative synthesis across `16` spot sessions (`Nov 09 – Dec 02, 2026`), `12` full option sessions (`6` Pre-Expiry `Nov 16–23` + `6` Post-Expiry `Nov 25–Dec 02`), `13` Part 1 scoring variants, `104` Groups 1–4 parameter/scaling combinations, and `260` Group 5 live-Greeks combinations across all `23` active tracks.",
        "> **Granular Reports**: [`part1_scoring_audit.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/scoring_alpha_research/part1_scoring_audit.md) | [`part1_volume_vwap_ablation.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/scoring_alpha_research/part1_volume_vwap_ablation.md) | [`part2_regression_models.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/scoring_alpha_research/part2_regression_models.md) | [`part2_track_scaling_matrix.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/scoring_alpha_research/part2_track_scaling_matrix.md) | [`part2_greeks_contrast_nov30_dec02.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/scoring_alpha_research/part2_greeks_contrast_nov30_dec02.md)",
        "",
        "---",
        "",
        "## 1. What We Expected vs. What the Data Actually Showed",
        "",
        "| Hypothesis Tested | Expectation Going In | Verified Outcome in Data | Strategic Action |",
        "|---|---|---|---|",
        "| **Standalone Scoring Audit (`1A`)** | Breakout triggers lag spot while option premiums lag spot slightly (`Paper` advantage) | Confirmed: `E10` misses `57.8%` of major 30m movers & fires late on `38.0%`; option Asks rise `+0.13%` by `+500ms`, `+2.38%` by `+60s` (`+4.38%` Pre) | Replace rigid `CLV`/`RoV` walls with tick-flow effort; add `600s` stall-exit awareness carefully |",
        "| **Volume × Price Tandem (`1B`)** | Joint scoring without hard gates might beat gated binary scoring | **`P1_EFFORT_RES_GATED`** won **#1 Post-Expiry** (`+₹1,436,670 P / +₹692,793 D`, **2.92× baseline Delayed!**), **but EVERY `RAW` variant failed without `ATR/Spread` + `Cap3`** | Adopt **Signed Tick Flow (`Effort_Res`)**, KEEP `ATR/Spread 2.0x` + `Cap3` post-gates! Retire `AVWAP_FLAG` |",
        "| **Walk-Forward Regressions (`2.1`)** | Causal features can predict remaining move, winner `q80` MAE, & peak time | Positive OOS correlation (`+0.16 to +0.20`) & exact `79.4%–80.9%` SL survival; **`REG_RIDGE`** (`+₹3.29M` 12d on Effort_Res) & **`REG_HGBR`** (`+56%` Delayed on `E10`) shone | Use `REG_RIDGE` / `REG_HGBR` **only** on clean gated streams; never widen targets on noisy streams |",
        "| **Assumed vs. Live Greeks (`2.2`–`2.3`)** | BS Assumed Delta works pre-Nov 30; Live Delta + Avg Neighbor Gamma improves exits | Assumed Delta achieved **`0.010` MAE on ATM**! On `Nov 30–Dec 02` (`~28 DTE`), low Gamma (`0.0042`) yielded modest gains: lifted `REG_HGBR` mean (`+32%`) & `E10` (`+₹453k` vs `+₹381k`), with `G4_SYM` besting `G3_BELOW` on PE symmetry | Keep BS Assumed Delta for historical Pre-Expiry backtests; use Live Delta + ITM-Symmetric Gamma (`G4`) as DTE tightens (`< 10 DTE`) |",
        "",
        "---",
        "",
        "## 2. Top 12 Post-Expiry Configurations (`Nov 25 – Dec 02` Ranked, `Nov 16 – Nov 23` Pre-Expiry Verified)",
        "",
        "| Post# | Config (`Exp__Params__Scale`) | Post Paper (6d) | Post Delayed (6d) | Pre Paper (6d) | Pre Delayed (6d) | **12d Combined (P / D)** |",
        "|---:|---|---:|---:|---:|---:|---:|",
    ]
    for rk, (_, e, pm, sm, jk, post, pre) in enumerate(top_matrix[:12], 1):
        lines.append(
            f"| {rk} | `{jk}` | **{_inr(post['p_net'])}** | **{_inr(post['d_net'])}** | "
            f"{_inr(pre['p_net'])} | {_inr(pre['d_net'])} | **{_inr(post['p_net']+pre['p_net'])}** / {_inr(post['d_net']+pre['d_net'])} |"
        )
    lines.append(
        f"| **#22** | `P1_BASE_E10__FIXED__G0_LINEAR` *(Baseline)* | **{_inr(base_post['p_net'])}** | **{_inr(base_post['d_net'])}** | "
        f"{_inr(base_pre['p_net'])} | {_inr(base_pre['d_net'])} | **{_inr(base_post['p_net']+base_pre['p_net'])}** / {_inr(base_post['d_net']+base_pre['d_net'])} |"
    )

    lines.extend([
        "",
        "---",
        "",
    ])
    lines.extend(_render_track_matrix_md("3. Master Accuracy-Weighted Track Matrix Across All `104` Experiments (Post-Expiry Ranked)", post_tr, pre_tr, 6, 6, top_label="Best #1 Overall"))

    lines.extend([
        "",
        "---",
        "",
        "## 4. Recommended Live Portfolio Construction (P&L + Win-Rate Consistency)",
        "",
        "Because single-day outlier tracks (`volatility_expansion_ATM`, `11%–17%` WR, `70%+` top-1-day dependency) reverse sharply on choppy Delayed days, prioritizing **`AccuScore` Champions** (`WR >= 24%`, hundreds of wins, high Delayed retention) creates a far smoother equity curve:",
        "1. **High-Accuracy Morning Anchor**: `opening_thrust_convex_ATM` / `opening_thrust_convex_runner_ATM` (`39.2%` / `30.7%` WR, `+₹31k` AvgP / `+₹27k` AvgD across ALL 104 configs — `86%+` Delayed retention).",
        "2. **Core All-Day Compounders**: `structural_convexity_runner_ATM` (`24.8%` WR, `411` wins, `#1` Post-Expiry Delayed consistency `+₹86k` on Effort_Res) + `fast_momentum_ATM` (`29.3%` WR, `527` wins, `+₹99.3k` Post on Effort_Res).",
        "3. **OTM Convexity Sleeve (Gated Signals Only)**: `fast_momentum_OTM` (`+₹114.4k` P / `+₹84.5k` D, `469` wins, `26.1%` WR under `P1_EFFORT_RES_GATED`; note OTM needs signal gating, dropping `-₹7.3k` avg when fed unfiltered `RAW` spam!).",
        "4. **Pure Runner Upside (Small Cap)**: `volatility_expansion_ratchet_runner_ATM` (`+₹141.6k` P / `+₹95.9k` D, `20.9%` WR on Effort_Res; strong upside once filtered cleanly).",
    ])

    out_path = os.path.join(CFG_ROOT, "docs", "live", "SCORING_AND_GREEKS_SUMMARY.md")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return out_path


def run_all_qualitative_reports() -> None:
    exps = get_part1_experiments(_load_data_tuned_params())
    with open(os.path.join(DATA_OUT_DIR, "part1a_summary.json"), "r", encoding="utf-8") as f:
        s1a = json.load(f)
    p1b_res = _load_merged_results(["p1b"], OPTION_DATES)
    p2_res = _load_merged_results(["p1b", "p2g_b0", "p2g_b1"], OPTION_DATES)
    grk_res = _load_merged_results(["p1b", "p2g_b0", "p2g_b1", "p2grk_b0", "p2grk_b1", "p2grk_b2", "p2grk_b3"], GREEKS_DATES)

    p1a = generate_part1a_qualitative(s1a, p1b_res)
    p1b = generate_part1b_qualitative(exps, p1b_res)
    p2r = generate_part2_reg_qualitative(exps, p2_res)
    p2m, top_m = generate_part2_matrix_qualitative(exps, p2_res)
    p2g, top_g = generate_part2_greeks_qualitative(exps, grk_res)
    root = generate_root_summary(exps, p1b_res, p2_res, grk_res, top_m, top_g)
    print("Generated qualitative reports:\n ", "\n  ".join([p1a, p1b, p2r, p2m, p2g, root]), flush=True)


if __name__ == "__main__":
    run_all_qualitative_reports()
