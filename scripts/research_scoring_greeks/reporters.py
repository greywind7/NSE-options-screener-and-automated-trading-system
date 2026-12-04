"""
Clean Markdown Reporting Generator for Part 1 & Part 2 Research Deliverables.
Reads structured outputs strictly from data/experiments/scoring_alpha_research/
and generates detailed reports under docs/live/scoring_alpha_research/ plus root summary.
"""
import json
import os
import sys
from typing import Any, Dict, List, Tuple
import numpy as np

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from scripts.research_scoring_greeks.config import (
    DATA_OUT_DIR,
    DOCS_REPORT_DIR,
    GREEKS_DATES,
    OPTION_DATES,
    POST_EXPIRY_DATES,
    PRE_EXPIRY_DATES,
    ROOT_DIR as CFG_ROOT,
)


def _fmt_inr(v: float) -> str:
    sign = "+" if v >= 0 else "-"
    return f"{sign}₹{abs(round(v)):,}"


def _agg_run_rows(day_results_by_date: Dict[str, Dict[str, Any]], dates: List[str], job_key: str) -> Dict[str, Any]:
    """Aggregate 23-track Paper & Paper-Delayed metrics for one job_key across a date slice."""
    p_net = p_gross = p_brok = 0.0
    d_net = d_gross = d_brok = 0.0
    p_tr = p_w = d_tr = d_w = 0
    p_grn = d_grn = opps = 0
    p_peak = p_cum = p_dd = 0.0
    d_peak = d_cum = d_dd = 0.0

    for d in sorted(dates):
        rec = day_results_by_date.get(d, {}).get(job_key)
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

        p_net += dpn; p_gross += dpg; p_brok += dpb
        d_net += ddn; d_gross += ddg; d_brok += ddb
        p_tr += sum(t["trades"] for t in pm.values())
        p_w += sum(t["wins"] for t in pm.values())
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
        "p_wr": round((p_w / p_tr * 100.0) if p_tr else 0.0, 1),
        "p_gross": round(p_gross, 2),
        "p_brok": round(p_brok, 2),
        "p_net": round(p_net, 2),
        "p_dd": round(p_dd, 2),
        "p_green": p_grn,
        "d_trades": d_tr,
        "d_wr": round((d_w / d_tr * 100.0) if d_tr else 0.0, 1),
        "d_gross": round(d_gross, 2),
        "d_brok": round(d_brok, 2),
        "d_net": round(d_net, 2),
        "d_dd": round(d_dd, 2),
        "d_green": d_grn,
        "p_charge_pct": round((p_brok / p_gross * 100.0) if p_gross > 0 else 999.0, 1),
    }


def write_part1_audit_report(summary: Dict[str, Any]) -> str:
    """Write docs/live/scoring_alpha_research/part1_scoring_audit.md."""
    out_path = os.path.join(DOCS_REPORT_DIR, "part1_scoring_audit.md")
    lines = [
        "# Part 1A: Standalone Scoring Engine Audit, Near-Miss False Negatives & Spot-Option Lead-Lag",
        "",
        "> **Spot Dates Evaluated**: `Nov 09 – Dec 02, 2026` (`16` sessions) | **Options Lead-Lag Dates**: `Nov 16 – Dec 02, 2026` (`12` sessions)",
        "> **Raw Artifacts**: [`part1a_alerts.parquet`](file:///Users/yorha/Documents/Trading%20Stuff/data/experiments/scoring_alpha_research/part1a_alerts.parquet), [`part1a_near_misses.parquet`](file:///Users/yorha/Documents/Trading%20Stuff/data/experiments/scoring_alpha_research/part1a_near_misses.parquet), [`part1a_movers_fnb.parquet`](file:///Users/yorha/Documents/Trading%20Stuff/data/experiments/scoring_alpha_research/part1a_movers_fnb.parquet), [`part1a_lead_lag.parquet`](file:///Users/yorha/Documents/Trading%20Stuff/data/experiments/scoring_alpha_research/part1a_lead_lag.parquet)",
        "",
        "## 1. Standalone Accuracy, Volume-Confirmed Follow-Through & Archetype Split",
        "",
        "| Stream / Archetype | Alerts (`16`d) | `TP +0.5/-0.3` | `TP +0.3/-0.3` | `TP +1ATR/-0.75ATR` | **Vol-Conf Win** (`+0.3/-0.3` & fwd rVOL $\\ge 1.5\\times$) | Low-Vol Fail FP | Price Win / Low-Vol Stall | `INV_15m` | `Pos @ 15m` | `Med MFE 30m` | `Med MAE 30m` |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for label, k in [("E10 Overall (`3.1`)", "e10_overall"), ("E10 Flag Breakouts", "e10_flag"), ("E10 Pure Breakouts", "e10_pure"), ("H0 Unfiltered", "h0_overall")]:
        m = summary.get(k, {})
        if not m.get("n"):
            continue
        lines.append(
            f"| {label} | {m['n']:,} | {m['tp_05_03']*100:.1f}% | {m['tp_03_03']*100:.1f}% | {m['tp_atr']*100:.1f}% | "
            f"**{m['vol_conf_win']*100:.1f}%** | {m['low_vol_fail_fp']*100:.1f}% | {m['stall_no_vol_follow']*100:.1f}% | "
            f"{m['inv_15m']*100:.1f}% | {m['pos_15m']*100:.1f}% | +{m['med_mfe_30m']*100:.2f}% | {m['med_mae_30m']*100:.2f}% |"
        )

    lines.extend([
        "",
        "## 2. True Positive (`vol_conf_win == 1`) vs. False Positive Signature Features (`E10`)",
        "",
        "| Feature | TP Mean | FP Mean | TP Median | FP Median |",
        "|---|---:|---:|---:|---:|",
    ])
    for fn, fv in summary.get("tp_vs_fp_features_e10", {}).items():
        lines.append(f"| `{fn}` | {fv['tp_mean']:.4f} | {fv['fp_mean']:.4f} | {fv['tp_med']:.4f} | {fv['fp_med']:.4f} |")

    lines.extend([
        "",
        "## 3. Move Lifecycle & Empirical False-Positive Invalidation Horizon (`E10`)",
        "",
        "- **Winning Alert Timeline (`tp_03_03 == 1`)**:",
    ])
    e10 = summary.get("e10_overall", {})
    if e10.get("n"):
        lines.append(f"  - Median time to initial `+0.20%/0.5ATR` move start: **`{e10['win_med_t_start_s']:.1f}s`** (`p80 = {e10['win_p80_t_start_s']:.1f}s`)")
        lines.append(f"  - Median pre-breakout drawdown (`MAE_before_move`): **`{e10['win_med_mae_before_move']*100:.3f}%`**; `p80` pre-peak drawdown: **`{e10['win_p80_mae_before_peak']*100:.3f}%`**")
        lines.append(f"  - Median time to 30m peak MFE: **`{e10['win_med_t_peak_s']:.1f}s`** | False-positive median 30m MAE: **`{e10['fp_med_mae_30m']*100:.3f}%`**")

    lines.extend([
        "",
        "### Conditional Survival Curve (If No Breakout Move by $\\tau$ Seconds, How Often Does It Still Become a Winner?)",
        "",
        "| Elapsed Without Initial Move ($\\tau$) | Stalled Alerts | Share of E10 | Eventual `TP +0.5/-0.3` | Eventual `TP +0.3/-0.3` | Eventual **Vol-Conf Win** |",
        "|---:|---:|---:|---:|---:|---:|",
    ])
    for tau, sv in summary.get("survival_cutoff_e10", {}).items():
        lines.append(
            f"| `{tau}s` ({int(tau)/60:.1f}m) | {sv['stalled_n']:,} | {sv['stalled_share']*100:.1f}% | "
            f"{sv['eventual_tp05']*100:.1f}% | {sv['eventual_tp03']*100:.1f}% | **{sv['eventual_vol_win']*100:.1f}%** |"
        )

    lines.extend([
        "",
        "## 4. False Negative Discovery (`FN-A` Near-Miss Gates & `FN-B` Unconditioned Movers)",
        "",
        "### `FN-A`: Top Candidate Gate Rejections (1–2 Gates Missed on Potential Breakouts)",
        "",
        "| Rejected Gate Combo | Rejected Count | `TP +0.5/-0.3` | **Vol-Conf Win Rate** | Missed Volume-Confirmed Winners |",
        "|---|---:|---:|---:|---:|",
    ])
    for rk, rv in summary.get("near_misses_top20", {}).items():
        lines.append(f"| `{rk}` | {rv['count']:,} | {rv['tp_05_03']*100:.1f}% | {rv['vol_conf_win']*100:.1f}% | {rv['missed_winners_vol']:,} |")

    fnb = summary.get("fnb_e10_timing", {})
    tot_fnb = max(1, summary.get("fnb_movers_total", 0))
    lines.extend([
        "",
        f"### `FN-B`: Unconditioned Strong 30m Structural Movers (`n = {summary.get('fnb_movers_total', 0):,}`)",
        "",
        f"- `ON_TIME` (`[-60s, +300s]` of mover bar): **{fnb.get('ON_TIME', 0):,}** ({fnb.get('ON_TIME', 0)/tot_fnb*100:.1f}%)",
        f"- `EARLY` (`< -60s`): **{fnb.get('EARLY', 0):,}** ({fnb.get('EARLY', 0)/tot_fnb*100:.1f}%)",
        f"- `LATE` (`+300s .. +900s`): **{fnb.get('LATE', 0):,}** ({fnb.get('LATE', 0)/tot_fnb*100:.1f}%)",
        f"- `MISSED` by `E10`: **{fnb.get('MISSED', 0):,}** ({fnb.get('MISSED', 0)/tot_fnb*100:.1f}%)",
        "",
        "## 5. Spot-to-Option Ask/Bid Lead-Lag Study (`Nov 16 – Dec 02`)",
        "",
    ])
    for reg_name in ("ALL", "PRE", "POST"):
        lm = summary.get("option_lead_lag", {}).get(reg_name)
        if not lm:
            continue
        lines.append(
            f"### {reg_name} Regime (`n = {lm['n']:,}` | Med Spread0 `{lm['med_spread0']*100:.2f}%` | "
            f"350ms Ask Slip Med `{lm['med_del350_slip']*100:+.3f}%` | Paper `+15/-5`: `{lm['paper_15_5_wr']*100:.1f}%` vs Delayed350: `{lm['del350_15_5_wr']*100:.1f}%`)"
        )
        lines.extend([
            "",
            "| Horizon post-`t0` | Mean Ask $\\Delta\\%$ | Mean Bid $\\Delta\\%$ | Mean Mid $\\Delta\\%$ | Mean Bid-Ask Spread |",
            "|---|---:|---:|---:|---:|",
        ])
        for htag, hv in lm.get("horizons", {}).items():
            lines.append(
                f"| `+{htag}` | {hv['mean_ask_chg']*100:+.3f}% | {hv['mean_bid_chg']*100:+.3f}% | "
                f"{hv['mean_mid_chg']*100:+.3f}% | {hv['mean_spread']*100:.2f}% |"
            )
        lines.append("")

    dt_p = summary.get("discovered_data_tuned", {})
    lines.extend([
        "## 6. Stage 1A Calibration Derived for `P1_DATA_TUNED_GATED` (Using `Nov 09–13` Discovery Slice Only)",
        f"- Parameters: `{json.dumps(dt_p)}`",
    ])
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return out_path


def write_part1b_report(exps, day_results_by_date: Dict[str, Dict[str, Any]]) -> str:
    out_path = os.path.join(DOCS_REPORT_DIR, "part1_volume_vwap_ablation.md")
    rows = []
    for e in exps:
        jk = f"{e.exp_id}__FIXED__G0_LINEAR"
        post = _agg_run_rows(day_results_by_date, POST_EXPIRY_DATES, jk)
        pre = _agg_run_rows(day_results_by_date, PRE_EXPIRY_DATES, jk)
        rows.append((e, post, pre))
    rows.sort(key=lambda x: x[1]["p_net"], reverse=True)

    lines = [
        "# Part 1B: Independent Detection & Volume/VWAP Tandem Confirmation (`Nov 16 – Dec 02, 2026`)",
        "",
        "> **Regime Split**: Ranked on **Post-Expiry (`6`d: `Nov 25 – Dec 02`)** and verified on **Pre-Expiry (`6`d: `Nov 16 – Nov 23`)** across all **`23` active tracks** under canonical `core/common/charges.py`.",
        "> **No Shortlisting**: All `13` experiments below advance individually and separately into Part 2.",
        "",
        "| Rank (Post) | Exp ID | Family | Description | Post Opps | Post Tr (P) | Post Fee `% Gross` | **Post Paper (6d)** | Post P-DD | Post Grn | **Post Delayed (6d)** | **Pre Paper (6d)** | Pre Grn | **Pre Delayed (6d)** |",
        "|---:|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for rk, (e, post, pre) in enumerate(rows, 1):
        lines.append(
            f"| {rk} | `{e.exp_id}` | {e.family} | {e.description} | {post['opps']:,} | {post['p_trades']:,} | "
            f"{post['p_charge_pct']:.1f}% | **{_fmt_inr(post['p_net'])}** | ₹{post['p_dd']:,.0f} | {post['p_green']}/{post['days']} | "
            f"{_fmt_inr(post['d_net'])} | **{_fmt_inr(pre['p_net'])}** | {pre['p_green']}/{pre['days']} | {_fmt_inr(pre['d_net'])} |"
        )
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return out_path


def write_part2_regressions_report(reg_summary: Dict[str, Any]) -> str:
    out_path = os.path.join(DOCS_REPORT_DIR, "part2_regression_models.md")
    lines = [
        "# Part 2 (Phase 2.1): Expanding Walk-Forward OOS Regression Benchmark Across All Part 1 Streams",
        "",
        "> **Validation Protocol**: Expanding daily walk-forward cross-validation (`Nov 09 – Dec 02`) — models for day `d` train strictly on dates `< d`. Zero look-ahead leakage.",
        "",
        "| Stream Key | Regression Family | OOS Samples | MFE MAE (bps) | MFE RMSE (bps) | `R^2` OOS | Corr(`ŷ, y`) | Winner `q80` SL Survival | Time MAE (s) |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for sk, fams in sorted(reg_summary.items()):
        for fam, m in fams.items():
            if not m.get("n_oos"):
                continue
            lines.append(
                f"| `{sk}` | `{fam}` | {m['n_oos']:,} | {m['mfe_mae_bps']:.1f} | {m['mfe_rmse_bps']:.1f} | "
                f"{m['mfe_r2_oos']:+.4f} | {m['mfe_corr']:+.4f} | {m['win_sl_survival_rate']*100:.1f}% | {m['time_mae_sec']:.1f} |"
            )
    lines.extend(["", "## Top Standardized Ridge Weights for Expected MFE (`bps per feature std`)", ""])
    for sk, fams in sorted(reg_summary.items()):
        rm = fams.get("REG_RIDGE", {})
        wmap = rm.get("top_mfe_ridge_weights_bps_per_std")
        if wmap:
            top_s = ", ".join(f"`{k}`: {v:+.2f}" for k, v in wmap.items())
            lines.append(f"- **`{sk}`**: {top_s}")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return out_path


def write_part2_matrix_report(exps, day_results_by_date: Dict[str, Dict[str, Any]]) -> Tuple[str, List[Tuple[str, Dict[str, Any], Dict[str, Any]]]]:
    out_path = os.path.join(DOCS_REPORT_DIR, "part2_track_scaling_matrix.md")
    param_modes = ("FIXED", "REG_RIDGE", "REG_QUANTILE", "REG_HGBR")
    scale_modes = ("G0_LINEAR", "G1_ASSUMED_DELTA")

    records = []
    for e in exps:
        for pm in param_modes:
            for sm in scale_modes:
                jk = f"{e.exp_id}__{pm}__{sm}"
                post = _agg_run_rows(day_results_by_date, POST_EXPIRY_DATES, jk)
                if post["p_trades"] == 0 and post["opps"] == 0:
                    continue
                pre = _agg_run_rows(day_results_by_date, PRE_EXPIRY_DATES, jk)
                grp = (
                    "Group 1 (Baseline Fixed)" if (e.exp_id == "P1_BASE_E10" and pm == "FIXED" and sm == "G0_LINEAR")
                    else ("Group 2 (Baseline Dynamic)" if (e.exp_id == "P1_BASE_E10" and pm != "FIXED")
                          else ("Group 1b (Baseline Fixed Delta)" if e.exp_id == "P1_BASE_E10"
                                else ("Group 3 (P1 Fixed)" if pm == "FIXED" else "Group 4 (P1 + Reg)")))
                )
                records.append((grp, e.exp_id, pm, sm, jk, post, pre))

    records_sorted = sorted(records, key=lambda r: r[5]["p_net"], reverse=True)
    lines = [
        "# Part 2 (Groups 1–4): Exhaustive Scaling & Regression Matrix Across Every Part 1 Experiment",
        "",
        "> **Evaluated**: **Every** Stage `1B` experiment (`13` streams) × `4` Parameterizations (`FIXED`, `REG_RIDGE`, `REG_QUANTILE`, `REG_HGBR`) × `2` Option Translators (`G0_LINEAR`, `G1_ASSUMED_DELTA`) across all **`23` active tracks**.",
        "> **Regime Split**: Ranked by **Post-Expiry (`6`d: `Nov 25 – Dec 02`) Paper Net**, verified against **Pre-Expiry (`6`d: `Nov 16 – Nov 23`)**.",
        "",
        "## 1. Full Leaderboard (`Groups 1–4`, Ranked by Post-Expiry Paper Net)",
        "",
        "| Rank | Group | Scoring Exp ID | Params | Scaling | Post Paper (6d) | Post Delayed (6d) | Post Fee `%` | Pre Paper (6d) | Pre Delayed (6d) | 12d Combined (P / D) |",
        "|---:|---|---|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for rk, (grp, eid, pm, sm, _, post, pre) in enumerate(records_sorted, 1):
        c12p = post["p_net"] + pre["p_net"]
        c12d = post["d_net"] + pre["d_net"]
        lines.append(
            f"| {rk} | {grp} | `{eid}` | `{pm}` | `{sm}` | **{_fmt_inr(post['p_net'])}** | {_fmt_inr(post['d_net'])} | "
            f"{post['p_charge_pct']:.1f}% | {_fmt_inr(pre['p_net'])} | {_fmt_inr(pre['d_net'])} | **{_fmt_inr(c12p)}** / {_fmt_inr(c12d)} |"
        )

    lines.extend([
        "",
        "## 2. Paired Factor Impact Summary (`Mean Delta Across All 13 Scoring Streams`)",
        "",
    ])
    # Mean across streams per (pm, sm)
    lines.extend([
        "| Param Mode | Scaling Mode | Mean Post Paper | Mean Post Delayed | Mean Pre Paper | Mean Pre Delayed | # Configs |",
        "|---|---|---:|---:|---:|---:|---:|",
    ])
    for pm in param_modes:
        for sm in scale_modes:
            sub = [r for r in records if r[2] == pm and r[3] == sm]
            if not sub:
                continue
            lines.append(
                f"| `{pm}` | `{sm}` | {_fmt_inr(np.mean([r[5]['p_net'] for r in sub]))} | "
                f"{_fmt_inr(np.mean([r[5]['d_net'] for r in sub]))} | "
                f"{_fmt_inr(np.mean([r[6]['p_net'] for r in sub]))} | "
                f"{_fmt_inr(np.mean([r[6]['d_net'] for r in sub]))} | {len(sub)} |"
            )

    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return out_path, [(r[4], r[5], r[6]) for r in records_sorted]


def write_part2_greeks_report(exps, greeks_day_results: Dict[str, Dict[str, Any]]) -> Tuple[str, List[Any]]:
    out_path = os.path.join(DOCS_REPORT_DIR, "part2_greeks_contrast_nov30_dec02.md")
    param_modes = ("FIXED", "REG_RIDGE", "REG_QUANTILE", "REG_HGBR")
    scale_modes = ("G0_LINEAR", "G1_ASSUMED_DELTA", "G2_ACTUAL_DELTA", "G3_DELTA_GAMMA_BELOW", "G4_DELTA_GAMMA_SYM")

    rows = []
    for e in exps:
        for pm in param_modes:
            for sm in scale_modes:
                jk = f"{e.exp_id}__{pm}__{sm}"
                res = _agg_run_rows(greeks_day_results, GREEKS_DATES, jk)
                if res["p_trades"] == 0 and res["opps"] == 0:
                    continue
                rows.append((e.exp_id, pm, sm, jk, res))

    rows_sorted = sorted(rows, key=lambda r: r[4]["p_net"], reverse=True)
    lines = [
        "# Part 2 (Group 5): Actual Live Greeks Contrast (`Nov 30 – Dec 02, 2026` — `3` Sessions)",
        "",
        "> **Exhaustive Coverage**: Run across **every** Group `1–4` configuration (`13` Part 1 experiments × Fixed + 3 Regression families), contrasting **Linear**, **Assumed Delta**, **Live Delta Only**, **Live Delta + Avg Strike-Below Gamma**, and **Live Delta + ITM-Symmetric Gamma + Theta**.",
        "",
        "## 1. Scaling Mode Head-to-Head Mean Across All `13` Scoring Configs (`Fixed` & `Regressed`)",
        "",
        "| Param Mode | Greeks / Scaling Mode | Mean 3d Paper | Mean 3d Delayed | Mean Paper WR | Mean Fee `%` | Positive Delayed Configs |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for pm in param_modes:
        for sm in scale_modes:
            sub = [r for r in rows if r[1] == pm and r[2] == sm]
            if not sub:
                continue
            pos_d = sum(1 for r in sub if r[4]["d_net"] > 0)
            lines.append(
                f"| `{pm}` | `{sm}` | **{_fmt_inr(np.mean([r[4]['p_net'] for r in sub]))}** | "
                f"**{_fmt_inr(np.mean([r[4]['d_net'] for r in sub]))}** | "
                f"{np.mean([r[4]['p_wr'] for r in sub]):.1f}% | {np.mean([r[4]['p_charge_pct'] for r in sub]):.1f}% | {pos_d}/{len(sub)} |"
            )

    lines.extend([
        "",
        "## 2. Top 40 Configurations on `Nov 30 – Dec 02` (Full Contrast Table Inside `data/` JSONs)",
        "",
        "| Rank | Exp ID | Param Mode | Scaling Mode | Opps | Paper Net (3d) | Delayed Net (3d) | Paper WR | Green (P/D) |",
        "|---:|---|---|---|---:|---:|---:|---:|---:|",
    ])
    for rk, (eid, pm, sm, _, res) in enumerate(rows_sorted[:40], 1):
        lines.append(
            f"| {rk} | `{eid}` | `{pm}` | `{sm}` | {res['opps']:,} | **{_fmt_inr(res['p_net'])}** | "
            f"**{_fmt_inr(res['d_net'])}** | {res['p_wr']:.1f}% | {res['p_green']}/3 / {res['d_green']}/3 |"
        )

    lines.extend(["", "## 3. Per-Experiment Best Greeks Mode (`Paper Net` & `Delayed Net`)", "",
                  "| Exp ID | `G0_LINEAR` (Fixed) | `G1_ASSUMED_DELTA` (Best) | `G2_ACTUAL_DELTA` (Best) | `G3_DELTA_GAMMA_BELOW` (Best) | `G4_DELTA_GAMMA_SYM` (Best) |",
                  "|---|---:|---:|---:|---:|---:|"])
    for e in exps:
        cells = []
        base_f = [r[4] for r in rows if r[0] == e.exp_id and r[1] == "FIXED" and r[2] == "G0_LINEAR"]
        cells.append(f"{_fmt_inr(base_f[0]['p_net'])} / {_fmt_inr(base_f[0]['d_net'])}" if base_f else "—")
        for sm in ("G1_ASSUMED_DELTA", "G2_ACTUAL_DELTA", "G3_DELTA_GAMMA_BELOW", "G4_DELTA_GAMMA_SYM"):
            cands = [r[4] for r in rows if r[0] == e.exp_id and r[2] == sm]
            if cands:
                best = max(cands, key=lambda x: x["p_net"])
                cells.append(f"{_fmt_inr(best['p_net'])} / {_fmt_inr(best['d_net'])}")
            else:
                cells.append("—")
        lines.append(f"| `{e.exp_id}` | " + " | ".join(cells) + " |")

    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return out_path, rows_sorted


def write_root_summary(
    s1a_summary: Dict[str, Any],
    p1b_exps,
    day_results_by_date: Dict[str, Dict[str, Any]],
    reg_summary: Dict[str, Any],
    top_matrix: List[Tuple[str, Dict[str, Any], Dict[str, Any]]],
    top_greeks: List[Any],
) -> str:
    out_path = os.path.join(CFG_ROOT, "docs", "live", "SCORING_AND_GREEKS_SUMMARY.md")
    base_post = _agg_run_rows(day_results_by_date, POST_EXPIRY_DATES, "P1_BASE_E10__FIXED__G0_LINEAR")
    base_pre = _agg_run_rows(day_results_by_date, PRE_EXPIRY_DATES, "P1_BASE_E10__FIXED__G0_LINEAR")

    lines = [
        "# Executive Summary: Scoring Audit, Volume/VWAP Tandem, Parametric Regressions & Live Greeks",
        "",
        "> **Detailed Phase Reports**:",
        "> - Part 1A Audit & Lead-Lag: [`part1_scoring_audit.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/scoring_alpha_research/part1_scoring_audit.md)",
        "> - Part 1B Volume/VWAP Confirmation: [`part1_volume_vwap_ablation.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/scoring_alpha_research/part1_volume_vwap_ablation.md)",
        "> - Part 2.1 Walk-Forward Regressions: [`part2_regression_models.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/scoring_alpha_research/part2_regression_models.md)",
        "> - Part 2.2 Full Groups 1–4 Matrix: [`part2_track_scaling_matrix.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/scoring_alpha_research/part2_track_scaling_matrix.md)",
        "> - Part 2.3 Live Greeks Contrast (`Nov 30 – Dec 02`): [`part2_greeks_contrast_nov30_dec02.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/scoring_alpha_research/part2_greeks_contrast_nov30_dec02.md)",
        "",
        "---",
        "",
        "## 1. Headline Findings",
        "",
        f"- **Baseline Anchor (`P1_BASE_E10` Fixed Linear across `23` tracks)**:",
        f"  - Post-Expiry (`6`d `Nov 25 – Dec 02`): Paper **{_fmt_inr(base_post['p_net'])}** ({base_post['p_green']}/6 green) | Delayed **{_fmt_inr(base_post['d_net'])}** ({base_post['d_green']}/6 green)",
        f"  - Pre-Expiry (`6`d `Nov 16 – Nov 23`): Paper **{_fmt_inr(base_pre['p_net'])}** ({base_pre['p_green']}/6 green) | Delayed **{_fmt_inr(base_pre['d_net'])}** ({base_pre['d_green']}/6 green)",
        "",
        "## 2. Top 10 Post-Expiry Configs (`Nov 25 – Dec 02` Ranked, `Nov 16 – Nov 23` Pre-Expiry Verified)",
        "",
        "| Post Rank | Config (`Exp__Params__Scale`) | Post Paper (6d) | Post Delayed (6d) | Pre Paper (6d) | Pre Delayed (6d) | 12d Combined (P / D) |",
        "|---:|---|---:|---:|---:|---:|---:|",
    ]
    for rk, (jk, post, pre) in enumerate(top_matrix[:10], 1):
        lines.append(
            f"| {rk} | `{jk}` | **{_fmt_inr(post['p_net'])}** | **{_fmt_inr(post['d_net'])}** | "
            f"{_fmt_inr(pre['p_net'])} | {_fmt_inr(pre['d_net'])} | **{_fmt_inr(post['p_net']+pre['p_net'])}** / {_fmt_inr(post['d_net']+pre['d_net'])} |"
        )

    lines.extend([
        "",
        "## 3. Top 10 Live Greeks Subset Configurations (`Nov 30 – Dec 02`)",
        "",
        "| Rank | Exp ID | Param Mode | Greeks Mode | 3d Paper Net | 3d Delayed Net |",
        "|---:|---|---|---|---:|---:|",
    ])
    for rk, (eid, pm, sm, _, res) in enumerate(top_greeks[:10], 1):
        lines.append(f"| {rk} | `{eid}` | `{pm}` | `{sm}` | **{_fmt_inr(res['p_net'])}** | **{_fmt_inr(res['d_net'])}** |")

    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return out_path
