"""
Generates SIMULATION_HYPOTHESIS_REPORT.md for all 51 experiments across 11 sessions (Nov 16 - Dec 01, 2026)
with canonical transaction charges ((₹20 + ₹20) + 0.23% sell * 118% GST) and the 23-track runner ensemble:
  - Window A (Primary Ranking): Post-Expiry (2026-11-25..2026-12-01, 5 sessions)
  - Window B (Verification): Pre / Near-Expiry (2026-11-16..2026-11-23, 6 sessions)
  - Window C: Combined 11-Session Summary
"""
from datetime import datetime
import os
import sys
from typing import Any, Dict, List
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import analyze_45_results as a45

DATES = a45.DATES
PRE_DATES = a45.PRE_EXPIRY_DATES
POST_DATES = a45.POST_EXPIRY_DATES
SHORT_DATES = [datetime.strptime(d, "%Y-%m-%d").strftime("%b %d").replace(" 0", " ") for d in DATES]
SHORT_POST = [datetime.strptime(d, "%Y-%m-%d").strftime("%b %d").replace(" 0", " ") for d in POST_DATES]
SHORT_PRE = [datetime.strptime(d, "%Y-%m-%d").strftime("%b %d").replace(" 0", " ") for d in PRE_DATES]

ALL_TRACKS = a45.ALL_TRACKS
V1_TRACKS = a45.V1_TRACKS
V2_TRACKS = a45.V2_TRACKS

REPORT_PATH = os.environ.get("SIM45_REPORT_PATH") or os.path.join(
    os.path.abspath(os.path.join(os.path.dirname(__file__), "..")),
    "docs", "live", "SIMULATION_HYPOTHESIS_REPORT.md",
)


def fmt_inr(v: float, signed: bool = True) -> str:
    if signed:
        sign = "+" if v >= 0 else "-"
        return f"{sign}₹{abs(v):,.0f}"
    return f"₹{abs(v):,.0f}"


def fmt_k(v: float) -> str:
    sign = "+" if v >= 0 else "-"
    return f"{sign}{abs(v)/1000.0:.1f}k"


def main() -> None:
    exps, data = a45.load_all()
    sample_tracks = set(data[DATES[0]][exps[0].exp_id]["modes"]["paper"].keys())
    active_tracks = [t for t in ALL_TRACKS if t in sample_tracks] + [t for t in sorted(sample_tracks) if t not in ALL_TRACKS]
    active_v1 = [t for t in V1_TRACKS if t in sample_tracks]
    active_v2 = [t for t in V2_TRACKS if t in sample_tracks]

    post_stats_list = a45._compute_window_stats(exps, data, POST_DATES, active_tracks, active_v1, active_v2)
    pre_stats_list = a45._compute_window_stats(exps, data, PRE_DATES, active_tracks, active_v1, active_v2)
    full_stats_list = a45._compute_window_stats(exps, data, DATES, active_tracks, active_v1, active_v2)

    post_by_id = {r["exp"].exp_id: r for r in post_stats_list}
    pre_by_id = {r["exp"].exp_id: r for r in pre_stats_list}
    full_by_id = {r["exp"].exp_id: r for r in full_stats_list}

    ranked_post = sorted(post_stats_list, key=lambda r: r["p_net"], reverse=True)
    ranked_pre = sorted(pre_stats_list, key=lambda r: r["p_net"], reverse=True)
    pre_rank_map = {r["exp"].exp_id: i for i, r in enumerate(ranked_pre, 1)}

    tr_post = a45._summarize_tracks(post_stats_list, active_tracks, len(POST_DATES))
    tr_pre_map = {r["track"]: r for r in a45._summarize_tracks(pre_stats_list, active_tracks, len(PRE_DATES))}
    tr_full_map = {r["track"]: r for r in a45._summarize_tracks(full_stats_list, active_tracks, len(DATES))}
    tr_pre_rank = {r["track"]: i for i, r in enumerate(sorted(tr_pre_map.values(), key=lambda x: x["avg_p"], reverse=True), 1)}

    n_tracks = len(active_tracks)
    n_exps = len(exps)
    n_post = len(POST_DATES)
    n_pre = len(PRE_DATES)
    n_all = len(DATES)

    top1 = ranked_post[0]
    top1_id = top1["exp"].exp_id
    h0_post = post_by_id["H0_BASELINE"]
    h0_pre = pre_by_id["H0_BASELINE"]
    e10_post = post_by_id["E10_W3_CAP3"]
    e10_pre = pre_by_id["E10_W3_CAP3"]
    w2_post = post_by_id["W2_15S_FLAG25_OPT_SPREAD"]
    w2_pre = pre_by_id["W2_15S_FLAG25_OPT_SPREAD"]
    w3_post = post_by_id["W3_15S_FLAG25_3BAR045_OPT_SPREAD"]
    e19_post = post_by_id["E19_E10_CAP3_MF1200_1300"]
    e20_post = post_by_id["E20_E10_CAP3_MF1130_1330"]

    runners = [t for t in active_tracks if "_runner_" in t]
    non_runners = [t for t in active_tracks if "_runner_" not in t]

    lines: List[str] = []
    w = lines.append

    w(f"# Simulation Hypothesis Experimentation Report (`{SHORT_DATES[0]} – {SHORT_DATES[-1]}, 2026` | Post-Expiry Ranked & Pre-Expiry Verified)")
    w("")
    w(f"> **Canonical Charges & Track Suite Update (`2026-12-02`)**:")
    w(f"> - **Transaction Costs (`core/common/charges.py`)**: All PnLs deduct `((₹20 entry + ₹20 exit) + 0.23% × sell_value) × 118% GST`.")
    w(f"> - **Active {n_tracks}-Track Ensemble (`{len(active_v1)} v1` + `{len(active_v2)} v2`)**: Retired high-churn/redundant tracks (`fixed_target_*`, `delta_scalp_ITM2`, `composite_shared_*`, `gamma_runner_OTM2`) and added **`{len(runners)}` uncapped `*_runner` tracks** (`disable_target=True`, `target_price=0.0`, `600s` stale-ratchet timeout, full `optscaler`).")
    w(f"> - **Regime Split**: Ranked strictly on **Post-Expiry (`{SHORT_POST[0]}–{SHORT_POST[-1]}`, `{n_post}` sessions)** and cross-verified against **Pre / Near-Expiry (`{SHORT_PRE[0]}–{SHORT_PRE[-1]}`, `{n_pre}` sessions)**.")
    w("")
    w("---")
    w("")
    w("## 1. Executive Summary (Post-Expiry Winner vs Pre-Expiry Verification)")
    w("")
    w(f"1. **Post-Expiry #1 Champion (`{n_post}` Sessions: `{SHORT_POST[0]}–{SHORT_POST[-1]}`): `{top1_id}`**")
    w(f"   - **Post-Expiry (`{n_post}d`)**: **`{fmt_inr(top1['p_net'])}` Paper** (`{top1['p_green']}/{n_post}` green, `{fmt_inr(top1['p_dd'], False)}` DD, `{top1['p_wr']:.1f}%` WR) | **`{fmt_inr(top1['d_net'])}` Delayed** (`{top1['d_green']}/{n_post}` green, `{fmt_inr(top1['d_dd'], False)}` DD).")
    top1_pre = pre_by_id[top1_id]
    w(f"   - **Pre-Expiry Verification (`{n_pre}d`: `{SHORT_PRE[0]}–{SHORT_PRE[-1]}`)**: Ranked **#{pre_rank_map[top1_id]}/{n_exps}**, earning **`{fmt_inr(top1_pre['p_net'])}` Paper** (`{top1_pre['p_green']}/{n_pre}` green, `{fmt_inr(top1_pre['p_dd'], False)}` DD) | **`{fmt_inr(top1_pre['d_net'])}` Delayed**.")
    w(f"   - **Baseline Comparison (`H0_BASELINE`)**: Post-Expiry `{fmt_inr(h0_post['p_net'])}` Paper (`{h0_post['p_green']}/{n_post}` green, `{fmt_inr(h0_post['p_dd'], False)}` DD) / `{fmt_inr(h0_post['d_net'])}` Delayed; Pre-Expiry `{fmt_inr(h0_pre['p_net'])}` Paper / `{fmt_inr(h0_pre['d_net'])}` Delayed.")
    w("")
    w(f"2. **`E10_W3_CAP3` (Current Production Default Config) Standing:**")
    e10_rank_post = next(i for i, r in enumerate(ranked_post, 1) if r["exp"].exp_id == "E10_W3_CAP3")
    w(f"   - **Post-Expiry (`{n_post}d`)**: Rank **#{e10_rank_post}/{n_exps}** — **`{fmt_inr(e10_post['p_net'])}` Paper** (`{e10_post['p_green']}/{n_post}` green, `{fmt_inr(e10_post['p_dd'], False)}` DD) / **`{fmt_inr(e10_post['d_net'])}` Delayed** (`{e10_post['d_green']}/{n_post}` green, `{fmt_inr(e10_post['d_dd'], False)}` DD).")
    w(f"   - **Pre-Expiry (`{n_pre}d`)**: Rank **#{pre_rank_map['E10_W3_CAP3']}/{n_exps}** — **`{fmt_inr(e10_pre['p_net'])}` Paper** (`{e10_pre['p_green']}/{n_pre}` green, `{fmt_inr(e10_pre['p_dd'], False)}` DD) / **`{fmt_inr(e10_pre['d_net'])}` Delayed**.")
    w("")
    top5_ids = [r["exp"].exp_id for r in ranked_post[:5]]
    top5_pre_green = sum(1 for eid in top5_ids if pre_by_id[eid]["p_net"] > 0 and pre_by_id[eid]["d_net"] > 0)
    w(f"3. **Pre-Expiry Generalization Verification (`Top 5` Post-Expiry):** **{top5_pre_green}/5** of the top Post-Expiry configurations remained profitable in BOTH Paper and Delayed during Pre-Expiry (`{SHORT_PRE[0]}–{SHORT_PRE[-1]}`).")
    w(f"4. **Uncapped Runner vs Standard Capped Tracks (Mean across all `{n_exps}` experiments):**")
    top_runner = next((tr for tr in tr_post if "_runner_" in tr["track"]), None)
    avg_run_post = float(np.mean([tr["avg_p"] for tr in tr_post if "_runner_" in tr["track"]])) if runners else 0.0
    avg_std_post = float(np.mean([tr["avg_p"] for tr in tr_post if "_runner_" not in tr["track"]])) if non_runners else 0.0
    avg_run_pre = float(np.mean([tr_pre_map[t]["avg_p"] for t in runners])) if runners else 0.0
    avg_std_pre = float(np.mean([tr_pre_map[t]["avg_p"] for t in non_runners])) if non_runners else 0.0
    w(f"   - **Post-Expiry (`{n_post}d` avg/track)**: Uncapped Runners = **`{fmt_inr(avg_run_post)}`** vs Capped/Standard = **`{fmt_inr(avg_std_post)}`** (Leader: `{top_runner['track'] if top_runner else 'N/A'}` at `{fmt_inr(top_runner['avg_p']) if top_runner else 'N/A'}`).")
    w(f"   - **Pre-Expiry (`{n_pre}d` avg/track)**: Uncapped Runners = **`{fmt_inr(avg_run_pre)}`** vs Capped/Standard = **`{fmt_inr(avg_std_pre)}`**. ")
    w("")
    w("---")
    w("")
    w(f"## 2. Post-Expiry Ranked Leaderboard ({n_post}d: `{SHORT_POST[0]}–{SHORT_POST[-1]}`) + Pre-Expiry Verification ({n_pre}d: `{SHORT_PRE[0]}–{SHORT_PRE[-1]}`)")
    w("")
    w(f"| Post Rank | Experiment ID | Rule Description | Post Tr (P) | Post Charges (P) | Post WR | **Post Paper ({n_tracks}t)** | Post DD | Post Grn | **Post Delayed** | Post D-DD | Pre Rank | **Pre Paper ({n_pre}d)** | Pre Grn | **Pre Delayed** | Combined {n_all}d (P / D) |")
    w("|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for idx, r in enumerate(ranked_post, 1):
        eid = r["exp"].exp_id
        pr = pre_by_id[eid]
        fl = full_by_id[eid]
        p_s = f"**{fmt_inr(r['p_net'])}**" if idx <= 5 else fmt_inr(r["p_net"])
        d_s = f"**{fmt_inr(r['d_net'])}**" if idx <= 5 else fmt_inr(r["d_net"])
        w(
            f"| **{idx}** | `{eid}` | {r['exp'].description} | {r['p_tr']:,} | {fmt_inr(r['p_brok'], False)} | {r['p_wr']:.1f}% | "
            f"{p_s} | {fmt_inr(r['p_dd'], False)} | {r['p_green']}/{n_post} | {d_s} | {fmt_inr(r['d_dd'], False)} | "
            f"#{pre_rank_map[eid]} | {fmt_inr(pr['p_net'])} | {pr['p_green']}/{n_pre} | {fmt_inr(pr['d_net'])} | "
            f"`{fmt_inr(fl['p_net'])}` / `{fmt_inr(fl['d_net'])}` |"
        )
    w("")
    w("---")
    w("")
    w(f"## 3. Day-by-Day Net P&L Matrix — Top 15 Post-Expiry + Controls (`Paper` / `Delayed`)")
    w("")
    key_ids = list(dict.fromkeys(
        [r["exp"].exp_id for r in ranked_post[:12]] +
        ["H0_BASELINE", "E10_W3_CAP3", "W2_15S_FLAG25_OPT_SPREAD", "W3_15S_FLAG25_3BAR045_OPT_SPREAD", "E19_E10_CAP3_MF1200_1300", "E20_E10_CAP3_MF1130_1330", "H1_MIDDAY_FREEZE"]
    ))
    w("| Post# | Experiment ID | " + " | ".join(SHORT_DATES) + f" | Post {n_post}d (P/D) | Pre {n_pre}d (P/D) |")
    w("|---:|---|" + "|".join(["---:"] * len(SHORT_DATES)) + "|---:|---:|")
    post_rank_map = {r["exp"].exp_id: i for i, r in enumerate(ranked_post, 1)}
    for eid in key_ids:
        fl = full_by_id[eid]
        po = post_by_id[eid]
        pr = pre_by_id[eid]
        cells = [f"{fmt_k(fl['p_daily'][d])}<br>{fmt_k(fl['d_daily'][d])}" for d in DATES]
        w(
            f"| {post_rank_map[eid]} | **`{eid}`** | " + " | ".join(cells) +
            f" | **`{fmt_k(po['p_net'])}`** / `{fmt_k(po['d_net'])}` | `{fmt_k(pr['p_net'])}` / `{fmt_k(pr['d_net'])}` |"
        )
    w("")
    w("---")
    w("")
    w(f"## 4. Track Consistency Across All {n_exps} Experiments — Post-Expiry Ranked vs Pre-Expiry Verification")
    w("")
    w(f"| Post Rank | Profile | Track | Post Pos ({n_exps}) | Post Avg P | Post Avg D | Post Del Ret% | Post Grn/{n_post} | Post MaxDD | Pre Rank | Pre Pos ({n_exps}) | Pre Avg P | Pre Avg D | Pre Grn/{n_pre} | Full {n_all}d Avg P |")
    w("|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for idx, tr in enumerate(tr_post, 1):
        t = tr["track"]
        pre = tr_pre_map[t]
        fl = tr_full_map[t]
        del_ret = (tr["avg_d"] / tr["avg_p"] * 100.0) if tr["avg_p"] > 0 else 0.0
        w(
            f"| **{idx}** | `{tr['prof']}` | **`{t}`** | {tr['pos_p']}/{n_exps} (D:{tr['pos_d']}) | **{fmt_inr(tr['avg_p'])}** | {fmt_inr(tr['avg_d'])} | "
            f"{del_ret:.1f}% | {tr['avg_green']:.2f}/{n_post} | {fmt_inr(tr['max_dd'], False)} | "
            f"#{tr_pre_rank[t]} | {pre['pos_p']}/{n_exps} (D:{pre['pos_d']}) | {fmt_inr(pre['avg_p'])} | {fmt_inr(pre['avg_d'])} | "
            f"{pre['avg_green']:.2f}/{n_pre} | {fmt_inr(fl['avg_p'])} |"
        )
    w("")
    w(f"### 4.1 Mid-Day Freeze Comparison Under Canonical Charges (`{n_post}d` Post-Expiry / `{n_pre}d` Pre-Expiry)")
    w("")
    w("| Family | Config | Window | Post Paper | Post DD | Post Delayed | Pre Paper | Pre Delayed |")
    w("|---|---|---|---:|---:|---:|---:|---:|")
    for fam, win, eid in [
        ("`E10_W3_CAP3`", "None", "E10_W3_CAP3"),
        ("`E10_W3_CAP3`", "12:00–13:00", "E19_E10_CAP3_MF1200_1300"),
        ("`E10_W3_CAP3`", "11:30–13:30", "E20_E10_CAP3_MF1130_1330"),
        ("`W2`", "None", "W2_15S_FLAG25_OPT_SPREAD"),
        ("`W2`", "12:00–13:00", "E17_W2_MF1200_1300"),
        ("`W3`", "None", "W3_15S_FLAG25_3BAR045_OPT_SPREAD"),
        ("`W3`", "12:00–13:00", "E18_W3_MF1200_1300"),
        ("`H0_BASELINE`", "None", "H0_BASELINE"),
        ("`H0_BASELINE`", "12:00–13:00", "E16_H0_MF1200_1300"),
        ("`H0_BASELINE`", "11:30–13:30", "H1_MIDDAY_FREEZE"),
    ]:
        po, pr = post_by_id[eid], pre_by_id[eid]
        w(f"| {fam} | `{eid}` | {win} | {fmt_inr(po['p_net'])} | {fmt_inr(po['p_dd'], False)} | {fmt_inr(po['d_net'])} | {fmt_inr(pr['p_net'])} | {fmt_inr(pr['d_net'])} |")
    w("")

    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"[REPORT_WRITTEN] {REPORT_PATH} ({len(lines)} lines)", flush=True)


if __name__ == "__main__":
    main()
