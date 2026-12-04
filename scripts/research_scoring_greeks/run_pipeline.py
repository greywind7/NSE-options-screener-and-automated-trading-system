"""
Master Pipeline Orchestrator for Scoring Audit, Volume/VWAP Tandem, Regressions & Greeks Suite.

Stages:
  stage1a : Standalone Scoring Audit + Near-Miss FN-A + Movers FN-B + Option Lead-Lag
  extract : Single-pass extraction for all 8 scoring streams + token-pruned option caches
  stage1b : Part 1B 13-config simulation confirmation (Pre & Post Expiry)
  reg     : Part 2.1 Walk-forward regressions fitted separately per scoring stream
  part2   : Part 2.2 Groups 1-4 full cross-product matrix across all 13 streams
  greeks  : Part 2.3 Group 5 live Greeks contrast (Nov 30 - Dec 02) across all configs
  report  : Generate Markdown deliverables & JSON summaries
"""
import gc
import json
import os
import pickle
import sys
import time
from typing import Any, Dict, List

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)
os.chdir(ROOT_DIR)

from scripts.research_scoring_greeks.config import (
    DATA_OUT_DIR,
    GREEKS_DATES,
    OPTION_DATES,
    RUNS_DIR,
    SPOT_DATES,
    get_part1_experiments,
)
from scripts.research_scoring_greeks.regressions import fit_walk_forward_regressions
from scripts.research_scoring_greeks.reporters import (
    write_part1_audit_report,
    write_part1b_report,
    write_part2_greeks_report,
    write_part2_matrix_report,
    write_part2_regressions_report,
    write_root_summary,
)
from scripts.research_scoring_greeks.sim_runner import execute_batches
from scripts.research_scoring_greeks.stage1a_audit import run_stage1a
from scripts.research_scoring_greeks.stage1b_extract import _load_data_tuned_params, run_extract_all


def run_regressions_phase() -> Dict[str, Any]:
    """Fit expanding walk-forward regressions separately for each scoring stream."""
    import polars as pl
    sig_pq = os.path.join(DATA_OUT_DIR, "part1b_all_signals.parquet")
    df = pl.read_parquet(sig_pq)
    rows_all = df.to_dicts()
    by_stream: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows_all:
        by_stream.setdefault(r["stream_key"], []).append(r)

    reg_summary: Dict[str, Any] = {}
    preds_by_stream: Dict[tuple, Dict[str, Dict[int, Dict[str, float]]]] = {}

    for sk, s_rows in sorted(by_stream.items()):
        t0 = time.time()
        res = fit_walk_forward_regressions(s_rows, min_train_rows=60)
        reg_summary[sk] = res["metrics"]
        for fam, pred_list in res["oos_preds"].items():
            date_map: Dict[str, Dict[int, Dict[str, float]]] = {}
            for r, pr in zip(s_rows, pred_list):
                if pr is not None:
                    date_map.setdefault(r["date"], {})[int(r["local_idx"])] = pr
            preds_by_stream[(sk, fam)] = date_map
        print(f"[REG_DONE] {sk}: n={len(s_rows)} in {time.time() - t0:.1f}s", flush=True)

    with open(os.path.join(DATA_OUT_DIR, "part2_reg_summary.json"), "w", encoding="utf-8") as f:
        json.dump(reg_summary, f, indent=2)
    with open(os.path.join(DATA_OUT_DIR, "part2_reg_preds.pkl"), "wb") as f:
        pickle.dump(preds_by_stream, f, protocol=pickle.HIGHEST_PROTOCOL)
    return {"summary": reg_summary, "preds": preds_by_stream}


def _load_merged_results(batch_tags: List[str], dates: List[str]) -> Dict[str, Dict[str, Any]]:
    merged: Dict[str, Dict[str, Any]] = {d: {} for d in dates}
    for d in dates:
        for bt in batch_tags:
            fp = os.path.join(RUNS_DIR, f"{bt}_{d}.json")
            if os.path.exists(fp):
                with open(fp, "r", encoding="utf-8") as f:
                    merged[d].update(json.load(f))
    return merged


def run_stage1b_phase(max_workers: int = 2) -> None:
    exps = get_part1_experiments(_load_data_tuned_params())
    jobs = [{"spec": e, "param_mode": "FIXED", "scale_mode": "G0_LINEAR"} for e in exps]
    tasks = [{"date": d, "batch_tag": "p1b", "jobs": jobs} for d in OPTION_DATES]
    execute_batches(tasks, max_workers=max_workers)


def run_part2_groups1_4_phase(preds_by_stream: Dict[tuple, Any], max_workers: int = 2) -> None:
    exps = get_part1_experiments(_load_data_tuned_params())
    jobs = []
    for e in exps:
        for pm in ("FIXED", "REG_RIDGE", "REG_QUANTILE", "REG_HGBR"):
            for sm in ("G0_LINEAR", "G1_ASSUMED_DELTA"):
                # FIXED + G0_LINEAR already computed in p1b
                if pm == "FIXED" and sm == "G0_LINEAR":
                    continue
                jobs.append({"spec": e, "param_mode": pm, "scale_mode": sm})

    # Chunk into 2 batches of ~45 configs per day so memory/checkpoints stay small and frequent
    mid = len(jobs) // 2
    tasks = []
    for d in OPTION_DATES:
        preds_d = {k: v.get(d, {}) for k, v in preds_by_stream.items()}
        for b_idx, sl in enumerate((jobs[:mid], jobs[mid:])):
            if sl:
                tasks.append({
                    "date": d,
                    "batch_tag": f"p2g_b{b_idx}",
                    "jobs": sl,
                    "preds_by_stream": preds_d,
                })
    execute_batches(tasks, max_workers=max_workers)


def run_part2_greeks_phase(preds_by_stream: Dict[tuple, Any], max_workers: int = 4) -> None:
    exps = get_part1_experiments(_load_data_tuned_params())
    jobs = []
    for e in exps:
        for pm in ("FIXED", "REG_RIDGE", "REG_QUANTILE", "REG_HGBR"):
            for sm in ("G2_ACTUAL_DELTA", "G3_DELTA_GAMMA_BELOW", "G4_DELTA_GAMMA_SYM"):
                jobs.append({"spec": e, "param_mode": pm, "scale_mode": sm})

    n_chunks = 4
    c_size = (len(jobs) + n_chunks - 1) // n_chunks
    slices = [jobs[i * c_size : (i + 1) * c_size] for i in range(n_chunks)]
    tasks = []
    for d in GREEKS_DATES:
        preds_d = {k: v.get(d, {}) for k, v in preds_by_stream.items()}
        for b_idx, sl in enumerate(slices):
            if sl:
                tasks.append({
                    "date": d,
                    "batch_tag": f"p2grk_b{b_idx}",
                    "jobs": sl,
                    "preds_by_stream": preds_d,
                })
    execute_batches(tasks, max_workers=max_workers)


def generate_all_reports() -> None:
    exps = get_part1_experiments(_load_data_tuned_params())
    with open(os.path.join(DATA_OUT_DIR, "part1a_summary.json"), "r", encoding="utf-8") as f:
        s1a_summary = json.load(f)
    with open(os.path.join(DATA_OUT_DIR, "part2_reg_summary.json"), "r", encoding="utf-8") as f:
        reg_summary = json.load(f)

    p1b_res = _load_merged_results(["p1b"], OPTION_DATES)
    p2_res = _load_merged_results(["p1b", "p2g_b0", "p2g_b1"], OPTION_DATES)
    grk_res = _load_merged_results(
        ["p1b", "p2g_b0", "p2g_b1", "p2grk_b0", "p2grk_b1", "p2grk_b2", "p2grk_b3"], GREEKS_DATES
    )

    p1a_md = write_part1_audit_report(s1a_summary)
    p1b_md = write_part1b_report(exps, p1b_res)
    reg_md = write_part2_regressions_report(reg_summary)
    mat_md, top_matrix = write_part2_matrix_report(exps, p2_res)
    grk_md, top_greeks = write_part2_greeks_report(exps, grk_res)
    root_md = write_root_summary(s1a_summary, exps, p2_res, reg_summary, top_matrix, top_greeks)
    print(f"[REPORTS_DONE] {p1a_md}\n  {p1b_md}\n  {reg_md}\n  {mat_md}\n  {grk_md}\n  {root_md}", flush=True)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "all"
    workers = int(sys.argv[2]) if len(sys.argv) > 2 else 2

    if cmd == "stage1a":
        run_stage1a(max_workers=workers)
    elif cmd == "extract":
        run_extract_all(max_workers=workers)
    elif cmd == "stage1b":
        run_stage1b_phase(max_workers=workers)
    elif cmd == "reg":
        run_regressions_phase()
    elif cmd == "part2":
        with open(os.path.join(DATA_OUT_DIR, "part2_reg_preds.pkl"), "rb") as f:
            preds = pickle.load(f)
        run_part2_groups1_4_phase(preds, max_workers=workers)
    elif cmd == "greeks":
        with open(os.path.join(DATA_OUT_DIR, "part2_reg_preds.pkl"), "rb") as f:
            preds = pickle.load(f)
        run_part2_greeks_phase(preds, max_workers=workers)
    elif cmd == "report":
        generate_all_reports()
    elif cmd == "all_post1a":
        run_extract_all(max_workers=workers)
        run_stage1b_phase(max_workers=workers)
        reg_out = run_regressions_phase()
        run_part2_groups1_4_phase(reg_out["preds"], max_workers=workers)
        run_part2_greeks_phase(reg_out["preds"], max_workers=workers)
        generate_all_reports()
