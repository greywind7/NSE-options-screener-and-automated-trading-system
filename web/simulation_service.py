"""
Simulation Service: Manages configuration composition, dataset caching, and asynchronous simulation execution.
"""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import hashlib
import json
import multiprocessing as mp
import os
import pickle
import tempfile
import time
from typing import Any, Callable, Dict, List, Optional, Tuple
import polars as pl

from core.common.charges import (
    DEFAULT_BROKERAGE_PER_ORDER,
    DEFAULT_GST_PCT,
    DEFAULT_SELL_PREMIUM_CHARGE_PCT,
    resolve_trade_charges,
)
from core.common.logging_utils import get_logger
from core.common.time_utils import IST

_logger = get_logger("SIMULATION_SERVICE")
from simulation.columnar_sim_engine import ColumnarSimEngine
from web.batch_analytics import (
    build_batch_comparison_summary,
    compute_batch_report,
    export_batch_csv,
    export_batch_markdown,
)
from web.candle_service import CandleService
from web.regime_classifier import SessionRegimeClassifier
from web.sim_disk_cache import (
    SimDiskCache,
    build_params_subset_for_tracks,
    resolve_track_cache_specs,
    strip_chart_data_from_details,
)


def _safe_format_ts(ts: Optional[float]) -> str:
    """Format Unix timestamp to HH:MM:SS string safely handling zeroes and invalid inputs."""
    if ts is None or ts <= 0:
        return "-"
    try:
        return datetime.fromtimestamp(float(ts), tz=IST).strftime("%H:%M:%S")
    except Exception:
        return "-"


def _simulation_worker_process(
    queue: Any,
    result_file: str,
    target_date: str,
    worker_plan: Any,
    recordings_dir: str,
    precompute_candles: bool = False,
) -> None:
    """
    Independent worker process entrypoint.
    Executes in a separate OS process with its own memory space and GIL.
    Accepts either a single params dict (legacy) or a list of {modes, params} plan steps,
    loading parquet recordings only once per date.
    """
    try:
        def progress_cb(status: str) -> None:
            try:
                queue.put_nowait({"type": "progress", "status": status})
            except Exception:
                pass

        sim_svc = SimulationService(recordings_dir=recordings_dir)
        if isinstance(worker_plan, list):
            results = sim_svc._execute_worker_plan(
                target_date=target_date,
                worker_plan=worker_plan,
                progress_cb=progress_cb,
                precompute_candles=precompute_candles,
            )
        else:
            results = sim_svc._execute_simulation_sync(
                target_date=target_date,
                params=worker_plan,
                progress_cb=progress_cb,
                precompute_candles=precompute_candles,
            )

        with open(result_file, "wb") as f:
            pickle.dump(results, f, protocol=pickle.HIGHEST_PROTOCOL)

        try:
            queue.put({"type": "done", "file": result_file}, timeout=2.0)
            time.sleep(0.05)
        except Exception:
            pass
    except Exception as e:
        import traceback
        tb = traceback.format_exc()
        try:
            queue.put({"type": "error", "error": str(e), "traceback": tb}, timeout=2.0)
            time.sleep(0.05)
        except Exception:
            pass


class SimulationService:
    def __init__(self, recordings_dir: str = "recordings", cache_dir: str = "cache/simulations"):
        self.recordings_dir = recordings_dir
        self.cache_dir = cache_dir
        self.disk_cache = SimDiskCache(cache_dir=cache_dir)
        self.executor = ThreadPoolExecutor(max_workers=2)
        self._current_process: Optional[mp.Process] = None
        self._current_task: Optional[asyncio.Task] = None
        self.candle_service = CandleService(recordings_dir=recordings_dir)

        # In-memory parquet cache
        self.cached_date: Optional[str] = None
        self.cached_equity_df: Optional[pl.DataFrame] = None
        self.cached_options_df: Optional[pl.DataFrame] = None

        # Execution state
        self._is_running: bool = False
        self.current_job_id: str = ""
        self.progress_status: str = "Idle"
        self.last_run_time: float = 0.0
        self.latest_results: Optional[Dict[str, Any]] = None
        self.latest_params: Optional[Dict[str, Any]] = None
        self.latest_error: Optional[str] = None
        self.runs_history: Dict[str, Dict[str, Any]] = {}
        self.batches_history: Dict[str, Dict[str, Any]] = {}
        self.regime_classifier = SessionRegimeClassifier(recordings_dir=recordings_dir)
        # Parameter hash deduplication cache: param_hash -> results dict
        self.cache_by_param_hash: Dict[str, Dict[str, Any]] = {}

    @property
    def is_running(self) -> bool:
        if self._is_running:
            # Auto-heal stale is_running state if task has finished and worker process is no longer alive
            task_done = self._current_task is not None and self._current_task.done()
            proc_dead = self._current_process is None or not self._current_process.is_alive()
            if task_done and proc_dead:
                self._is_running = False
        return self._is_running

    @is_running.setter
    def is_running(self, val: bool) -> None:
        self._is_running = bool(val)

    def cleanup(self) -> None:
        """
        Teardown all simulation state, worker threads, temp files, and cached run data.
        Ensures complete reset on server shutdown or queue clear.
        """
        self.is_running = False
        self.progress_status = "Idle"
        self.current_job_id = ""
        self.latest_results = None
        self.latest_params = None
        self.latest_error = None
        self.last_run_time = 0.0

        if self._current_task and not self._current_task.done():
            self._current_task.cancel()
        self._current_task = None

        # Terminate running worker process if active
        if self._current_process and self._current_process.is_alive():
            try:
                self._current_process.terminate()
                self._current_process.join(timeout=0.5)
                if self._current_process.is_alive():
                    self._current_process.kill()
            except Exception:
                pass
        self._current_process = None

        # Clear in-memory datasets and history
        self.runs_history.clear()
        self.batches_history.clear()
        self.cache_by_param_hash.clear()
        self.regime_classifier.clear_cache()
        self.cached_equity_df = None
        self.cached_options_df = None
        self.cached_date = None

        # Safely terminate executor worker threads
        if self.executor:
            try:
                self.executor.shutdown(wait=False, cancel_futures=True)
            except Exception:
                pass
            self.executor = ThreadPoolExecutor(max_workers=2)

        # Clean up shared memory segments and temporary simulation files
        self._cleanup_temp_files_and_shm()

    def _cleanup_temp_files_and_shm(self) -> None:
        """Remove simulation shared memory segments and lingering temp files."""
        from core.candles.shm_layout import unlink_shm
        for shm_name in ["shm_sim_ohlc", "shm_scoring_ohlc"]:
            try:
                unlink_shm(shm_name)
            except Exception:
                pass

        # Clean up any lingering temporary shm files and result pickles
        try:
            import glob
            import tempfile
            patterns = [
                os.path.join(tempfile.gettempdir(), "*sim*.shm"),
                os.path.join(tempfile.gettempdir(), "*scoring*.shm"),
                os.path.join(tempfile.gettempdir(), "sim_res_*.pkl"),
                "/tmp/*sim*.shm",
                "/tmp/*scoring*.shm",
                "/tmp/sim_res_*.pkl",
            ]
            for pat in patterns:
                for fpath in glob.glob(pat):
                    try:
                        if os.path.exists(fpath):
                            os.remove(fpath)
                    except Exception:
                        pass
        except Exception:
            pass

    def compute_param_hash(self, target_date: str, params: Dict[str, Any]) -> str:
        """Compute deterministic SHA256 hash of simulation parameters for deduplication."""
        norm_params = {
            "date": target_date,
            "track_profile": params.get("track_profile", "default"),
            "global_settings": params.get("global_settings", {}),
            "base_tracks": params.get("base_tracks", {}),
            "composite_tracks": params.get("composite_tracks", []),
            "custom_tracks": params.get("custom_tracks", []),
        }
        canonical_str = json.dumps(norm_params, sort_keys=True)
        return hashlib.sha256(canonical_str.encode("utf-8")).hexdigest()

    def get_run_detail(self, run_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve stored simulation run details by ID, or latest run if blank/latest."""
        if run_id in self.runs_history:
            return self.runs_history[run_id]
        if run_id in ("latest", "current", "") and self.latest_results:
            return {
                "id": self.current_job_id or "RUN-latest",
                "date": self.latest_results.get("date", ""),
                "params": self.latest_params or {},
                "results": self.latest_results,
                "runtime": round(self.last_run_time, 2),
                "timestamp": datetime.now(IST).strftime("%H:%M:%S"),
            }
        return None

    def get_simulation_dates(self) -> List[Dict[str, Any]]:
        """List recording dates that contain valid equity & option recording files (chronological order)."""
        dates = []
        if os.path.exists(self.recordings_dir):
            for entry in sorted(os.listdir(self.recordings_dir), reverse=False):
                full_path = os.path.join(self.recordings_dir, entry)
                if not os.path.isdir(full_path):
                    continue
                # Normalize date
                norm_date = entry
                if len(entry) == 8 and entry.isdigit():
                    norm_date = f"{entry[:4]}-{entry[4:6]}-{entry[6:8]}"
                elif not ("-" in entry and len(entry) == 10):
                    continue

                has_eq = False
                has_opt = False
                files = os.listdir(full_path)
                for f in files:
                    if "equity_ticks" in f or "market_events" in f:
                        has_eq = True
                    if "option_depth" in f:
                        has_opt = True

                if has_eq or has_opt:
                    dates.append({
                        "date": norm_date,
                        "raw_dir": entry,
                        "is_cached": (self.cached_date == norm_date),
                    })

        # Deduplicate and sort chronologically (ascending)
        unique_dates = []
        seen = set()
        for d in dates:
            if d["date"] not in seen:
                seen.add(d["date"])
                unique_dates.append(d)

        unique_dates.sort(key=lambda d: d["date"])
        return unique_dates

    def get_available_track_profiles(self) -> List[Dict[str, Any]]:
        """Return list of available track profile presets from config/tracks/."""
        tracks_dir = "config/tracks"
        profiles = []
        order = ["default", "v2", "v1"]
        seen = set()

        for pid in order:
            pfile = os.path.join(tracks_dir, f"{pid}.json")
            if os.path.exists(pfile):
                try:
                    with open(pfile, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    profiles.append({
                        "id": pid,
                        "name": data.get("display_name") or data.get("name") or pid,
                        "description": data.get("description", ""),
                    })
                    seen.add(pid)
                except Exception:
                    pass

        if os.path.exists(tracks_dir):
            for fname in sorted(os.listdir(tracks_dir)):
                if fname.endswith(".json"):
                    pid = fname[:-5]
                    if pid not in seen:
                        try:
                            with open(os.path.join(tracks_dir, fname), "r", encoding="utf-8") as f:
                                data = json.load(f)
                            profiles.append({
                                "id": pid,
                                "name": data.get("display_name") or data.get("name") or pid,
                                "description": data.get("description", ""),
                            })
                            seen.add(pid)
                        except Exception:
                            pass
        return profiles

    def get_default_config(self, profile: str = "default") -> Dict[str, Any]:
        """Load default parameters from config/tracks/{profile}.json or fallback to config/strategies.json."""
        strat_path = "config/strategies.json"
        raw_cfg = {}
        if os.path.exists(strat_path):
            with open(strat_path, "r", encoding="utf-8") as f:
                raw_cfg = json.load(f)

        momentum = raw_cfg.get("strategies", {}).get("momentum", {})
        
        # Load from config/tracks/{profile}.json if available
        profile_path = os.path.join("config", "tracks", f"{profile}.json")
        prof_data = {}
        if os.path.exists(profile_path):
            try:
                with open(profile_path, "r", encoding="utf-8") as f:
                    prof_data = json.load(f)
            except Exception:
                pass

        enabled_list = prof_data.get("enabled_tracks", []) if prof_data else momentum.get("enabled_tracks", [])
        tracks_cfg = prof_data.get("tracks", {}) if prof_data else momentum.get("tracks", {})

        base_tracks = {}
        composite_tracks = []
        for entry in enabled_list:
            if not isinstance(entry, dict):
                continue
            t_type = entry.get("type", "base")
            t_name = entry.get("name")
            if not t_name:
                continue
            if t_type == "base":
                p = dict(tracks_cfg.get(t_name, {}))
                p["modes"] = entry.get("modes", ["ATM"])
                p["enabled"] = True
                base_tracks[t_name] = p
            elif t_type == "composite":
                composite_tracks.append({
                    "name": t_name,
                    "shared_pool": bool(entry.get("shared_pool", True)),
                    "composition": entry.get("composition", []),
                    "enabled": True,
                })

        risk_cfg = momentum.get("risk", {})
        scoring_cfg = momentum.get("scoring_engine_3_0", {})
        opt_scale_cfg = momentum.get("option_convexity_scaling", {})
        from core.config.config_loader import get_config_manager
        cfg_mgr = get_config_manager()
        paper_exec = cfg_mgr.get_execution_mode_config("paper")
        delayed_exec = cfg_mgr.get_execution_mode_config("paper_delayed")
        sim_exec = cfg_mgr.get_execution_mode_config("sim")
        comp_cap = tracks_cfg.get("composite", {}).get("capital")
        default_capital = float(
            comp_cap
            if comp_cap is not None
            else paper_exec.get("starting_capital_per_sim", 250000.0)
        )
        default_min_delay = float(
            sim_exec["min_delay_ms"]
            if sim_exec.get("min_delay_ms") is not None
            else delayed_exec.get("min_delay_ms", 200.0)
        )
        default_max_delay = float(
            sim_exec["max_delay_ms"]
            if sim_exec.get("max_delay_ms") is not None
            else delayed_exec.get("max_delay_ms", 500.0)
        )
        available_dates = self.get_simulation_dates()
        default_date = available_dates[-1]["date"] if available_dates else "2026-11-19"

        return {
            "active_profile": profile,
            "available_profiles": self.get_available_track_profiles(),
            "selected_date": default_date,
            "cached_date": self.cached_date,
            "available_dates": available_dates,
            "global_settings": {
                "capital": default_capital,
                "modes": ["paper", "paper_delayed"],
                "min_delay_ms": default_min_delay,
                "max_delay_ms": default_max_delay,
                "brokerage_per_order": float(
                    momentum["brokerage_per_order"]
                    if momentum.get("brokerage_per_order") is not None
                    else cfg_mgr.execution.get("execution", {}).get("brokerage_per_order", DEFAULT_BROKERAGE_PER_ORDER)
                ),
                "sell_premium_charge_pct": float(
                    momentum["sell_premium_charge_pct"]
                    if momentum.get("sell_premium_charge_pct") is not None
                    else cfg_mgr.execution.get("execution", {}).get("sell_premium_charge_pct", DEFAULT_SELL_PREMIUM_CHARGE_PCT)
                ),
                "gst_pct": float(
                    momentum["gst_pct"]
                    if momentum.get("gst_pct") is not None
                    else cfg_mgr.execution.get("execution", {}).get("gst_pct", DEFAULT_GST_PCT)
                ),
                "min_pole_pct": float(scoring_cfg.get("min_pole_pct", 0.005)),
                "min_candle_elapsed_sec": float(scoring_cfg.get("min_candle_elapsed_sec", 15.0)),
                "flag_pole_buffer_pct": float(scoring_cfg.get("flag_pole_buffer_pct", 0.25)),
                "pure_3bar_expansion_pct": float(scoring_cfg.get("pure_3bar_expansion_pct", 0.0045)),
                "max_alerts_per_symbol_per_day": scoring_cfg.get("max_alerts_per_symbol_per_day", 3),
                "entry_freeze_time": momentum.get("entry_freeze_time", "15:00"),
                "eod_squareoff_time": momentum.get("eod_squareoff_time", "15:15"),
                "enable_circuit_breaker": bool(risk_cfg.get("enable_circuit_breaker", False)),
                "daily_loss_limit_inr": float(risk_cfg.get("daily_loss_limit_inr", 10000.0)),
                "max_spread_pct": float(risk_cfg.get("max_spread_pct", 0.03)),
                "atr_spread_gate_enabled": bool(risk_cfg.get("atr_spread_gate_enabled", True)),
                "atr_spread_gate_mult": float(risk_cfg.get("atr_spread_gate_mult", 2.0)),
                "opt_scale_enabled": bool(opt_scale_cfg.get("enabled", True)),
            },
            "base_tracks": base_tracks,
            "composite_tracks": composite_tracks,
            "custom_tracks": [],
        }

    def _resolve_data_path(self, target_date: str) -> str:
        """Resolve actual folder path for date."""
        cand_hyphen = os.path.join(self.recordings_dir, target_date)
        if os.path.exists(cand_hyphen):
            return cand_hyphen
        cand_flat = os.path.join(self.recordings_dir, target_date.replace("-", ""))
        if os.path.exists(cand_flat):
            return cand_flat
        return cand_hyphen

    def _ensure_cache(self, target_date: str) -> None:
        """Load and cache parquet data for target date if not already cached."""
        if self.cached_date == target_date and self.cached_equity_df is not None:
            return

        self.progress_status = f"Ingesting and caching market dataset for {target_date}..."
        data_path = self._resolve_data_path(target_date)

        temp_engine = ColumnarSimEngine(
            data_path=data_path,
            session_date=target_date,
            modes=["paper"],
        )
        df_eq, df_opt = temp_engine.load_data(build_index=False)

        self.cached_date = target_date
        self.cached_equity_df = df_eq
        self.cached_options_df = df_opt

    async def run_simulation_job(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """
        Run simulation asynchronously in a dedicated worker process with custom parameter overrides.
        Process isolation guarantees 0% GIL contention with the web server event loop.
        Supports instant parameter-hash deduplication for identical configurations.
        """
        cur_task = asyncio.current_task()
        if self._is_running:
            # Check if another task or worker process is actively running
            other_task_active = (
                self._current_task is not None
                and not self._current_task.done()
                and self._current_task is not cur_task
            )
            proc_active = self._current_process is not None and self._current_process.is_alive()
            if other_task_active or proc_active:
                raise RuntimeError("A simulation is already in progress.")

        self._current_task = cur_task
        self.is_running = True
        result_file = None
        process = None
        queue = None

        try:
            # Canonicalize target date to YYYY-MM-DD
            raw_date = params.get("date") or "2026-11-19"
            if len(raw_date) == 8 and raw_date.isdigit():
                target_date = f"{raw_date[:4]}-{raw_date[4:6]}-{raw_date[6:8]}"
            else:
                target_date = raw_date

            self.latest_error = None
            # Use passed run_id if available, else sequential RUN-N
            req_id = params.get("run_id")
            job_id = req_id if req_id else f"RUN-{len(self.runs_history) + 1}"
            batch_id = params.get("batch_id")
            batch_label = params.get("batch_label")
            self.current_job_id = job_id
            self.latest_results = None
            self.progress_status = "Initializing simulation..."
            start_ts = time.time()
            param_hash = self.compute_param_hash(target_date, params)
            glob = params.get("global_settings") or {}
            raw_cold = params.get("cold_run_modes") or glob.get("cold_run_modes") or []
            cold_modes = {str(m).strip() for m in raw_cold if str(m).strip()}
            precompute_candles = bool(params.get("precompute_candles", glob.get("precompute_candles", False)))

            # Fast in-memory cache hit when identical full parameter set was already run in this session
            # and no mode was marked for Cold Run refresh
            if not cold_modes and param_hash in self.cache_by_param_hash:
                cached_res = self.cache_by_param_hash[param_hash]
                self.latest_results = cached_res
                self.latest_params = params
                self.last_run_time = 0.01
                self.progress_status = "Completed (Cached)"
                self.runs_history[job_id] = {
                    "id": job_id,
                    "date": target_date,
                    "batch_id": batch_id,
                    "params": params,
                    "results": cached_res,
                    "runtime": 0.01,
                    "cached": True,
                    "timestamp": datetime.now(IST).strftime("%H:%M:%S"),
                }
                if batch_id:
                    self._register_run_in_batch(
                        batch_id=str(batch_id),
                        run_id=job_id,
                        label=batch_label,
                    )
                return cached_res

            # Decompose request into per-(mode, track_name) cache specs & query disk cache
            full_strategy_cfg = self._build_custom_strategy_cfg(params)
            specs = resolve_track_cache_specs(
                target_date=target_date,
                params=params,
                strategy_cfg=full_strategy_cfg,
                recordings_dir=self.recordings_dir,
            )

            cached_records: Dict[Tuple[str, str], Dict[str, Any]] = {}
            missed_specs_by_mode: Dict[str, List[Dict[str, Any]]] = {}
            hit_tracks: List[str] = []
            ran_tracks: List[str] = []
            cold_tracks: List[str] = []

            for sp in specs:
                m = sp["mode"]
                tr = sp["track_name"]
                if m not in cold_modes:
                    disk_rec = self.disk_cache.get(target_date, sp["cache_key"])
                    if disk_rec is not None:
                        cached_records[(m, tr)] = disk_rec
                        hit_tracks.append(f"{m}:{tr}")
                        continue
                missed_specs_by_mode.setdefault(m, []).append(sp)
                ran_tracks.append(f"{m}:{tr}")
                if m in cold_modes:
                    cold_tracks.append(f"{m}:{tr}")

            if not missed_specs_by_mode and specs:
                # 100% Disk Cache Hit: assemble in deterministic canonical order without spawning worker
                results = self._assemble_cached_results(
                    target_date=target_date,
                    specs=specs,
                    records_by_key=cached_records,
                    cache_stats={
                        "hits": len(hit_tracks),
                        "misses": 0,
                        "cold_runs": 0,
                        "hit_tracks": hit_tracks,
                        "ran_tracks": [],
                        "cold_run_modes": sorted(cold_modes),
                    },
                    fully_cached=True,
                )
                self.cache_by_param_hash[param_hash] = results
                self.latest_results = results
                self.latest_params = params
                self.last_run_time = round(time.time() - start_ts, 4)
                self.progress_status = f"Completed (Cached {len(hit_tracks)} track runs)"
                self.runs_history[job_id] = {
                    "id": job_id,
                    "date": target_date,
                    "batch_id": batch_id,
                    "params": params,
                    "results": results,
                    "runtime": round(self.last_run_time, 3),
                    "cached": True,
                    "timestamp": datetime.now(IST).strftime("%H:%M:%S"),
                }
                if batch_id:
                    self._register_run_in_batch(
                        batch_id=str(batch_id),
                        run_id=job_id,
                        label=batch_label,
                    )
                _logger.info(
                    f"Sim job {job_id} ({target_date}) 100% disk cache hit | "
                    f"Hits={len(hit_tracks)} | Runtime={self.last_run_time:.3f}s"
                )
                return results

            # Build minimal worker execution plan grouped by identical missed-track sets per mode
            if specs:
                plan_groups: Dict[Tuple[str, ...], List[str]] = {}
                for m, m_specs in missed_specs_by_mode.items():
                    t_tuple = tuple(sp["track_name"] for sp in m_specs)
                    plan_groups.setdefault(t_tuple, []).append(m)

                worker_plan: Any = []
                for t_tuple, group_modes in plan_groups.items():
                    sub_params = build_params_subset_for_tracks(params, group_modes[0], list(t_tuple))
                    sub_params["global_settings"]["modes"] = list(group_modes)
                    worker_plan.append({"modes": list(group_modes), "params": sub_params})
            else:
                worker_plan = params

            self.progress_status = (
                f"Running {len(ran_tracks)} track(s) (reusing {len(hit_tracks)} cached) for {target_date}..."
                if hit_tracks
                else f"Executing simulation for {target_date}..."
            )

            temp_fd, result_file = tempfile.mkstemp(prefix=f"sim_res_{job_id}_", suffix=".pkl")
            os.close(temp_fd)

            ctx = mp.get_context("spawn")
            queue = ctx.Queue()

            process = ctx.Process(
                target=_simulation_worker_process,
                args=(queue, result_file, target_date, worker_plan, self.recordings_dir, precompute_candles),
                daemon=True,
            )
            self._current_process = process
            process.start()

            fresh_results = None
            while process.is_alive() or not queue.empty():
                while True:
                    try:
                        msg = queue.get_nowait()
                    except Exception:
                        break

                    mtype = msg.get("type")
                    if mtype == "progress":
                        self.progress_status = msg.get("status", self.progress_status)
                    elif mtype == "error":
                        err = msg.get("error", "Simulation worker error")
                        raise RuntimeError(err)
                    elif mtype == "done":
                        res_path = msg.get("file", result_file)
                        if os.path.exists(res_path):
                            with open(res_path, "rb") as f:
                                fresh_results = pickle.load(f)
                            try:
                                os.remove(res_path)
                            except Exception:
                                pass

                if fresh_results is not None:
                    break

                if not process.is_alive():
                    if process.exitcode != 0 and fresh_results is None:
                        raise RuntimeError(f"Simulation worker process crashed with exit code {process.exitcode}")
                    break

                await asyncio.sleep(0.1)

            if fresh_results is None and result_file and os.path.exists(result_file):
                try:
                    with open(result_file, "rb") as f:
                        fresh_results = pickle.load(f)
                    os.remove(result_file)
                except Exception:
                    pass

            if fresh_results is None:
                raise RuntimeError("Simulation finished without producing results.")

            # Persist newly simulated (mode, track_name) records to append-only fixed-slot disk cache
            if specs:
                fresh_matrix = fresh_results.get("matrix") or {}
                fresh_details = fresh_results.get("details") or {}
                for m, m_specs in missed_specs_by_mode.items():
                    m_mat = fresh_matrix.get(m, {})
                    m_det = fresh_details.get(m, {})
                    is_cold = m in cold_modes
                    for sp in m_specs:
                        tr = sp["track_name"]
                        t_mat = m_mat.get(tr) or {
                            "trades": 0, "wins": 0, "losses": 0, "win_rate": 0.0,
                            "gross_pnl": 0.0, "brokerage": 0.0, "net_pnl": 0.0,
                            "max_dd": 0.0, "max_dd_pct": 0.0, "profit_factor": 0.0,
                        }
                        t_det = m_det.get(tr) or {"trades": [], "curve": []}
                        self.disk_cache.put(
                            target_date=target_date,
                            cache_key=sp["cache_key"],
                            mode=m,
                            track_name=tr,
                            matrix_stats=t_mat,
                            details=t_det,
                            is_cold_run=is_cold,
                            track_config=sp.get("track_config"),
                        )
                        cached_records[(m, tr)] = {
                            "matrix": t_mat,
                            "details": t_det if precompute_candles else strip_chart_data_from_details(t_det),
                        }

                results = self._assemble_cached_results(
                    target_date=target_date,
                    specs=specs,
                    records_by_key=cached_records,
                    cache_stats={
                        "hits": len(hit_tracks),
                        "misses": len(ran_tracks) - len(cold_tracks),
                        "cold_runs": len(cold_tracks),
                        "hit_tracks": hit_tracks,
                        "ran_tracks": ran_tracks,
                        "cold_run_modes": sorted(cold_modes),
                    },
                    fully_cached=False,
                )
            else:
                results = fresh_results

            # Store in deduplication cache
            self.cache_by_param_hash[param_hash] = results

            self.latest_results = results
            self.latest_params = params
            self.last_run_time = time.time() - start_ts
            self.progress_status = "Completed"

            # Save in history for multi-run inspection and clean tab views
            self.runs_history[job_id] = {
                "id": job_id,
                "date": target_date,
                "batch_id": batch_id,
                "params": params,
                "results": results,
                "runtime": round(self.last_run_time, 2),
                "cached": False,
                "timestamp": datetime.now(IST).strftime("%H:%M:%S"),
            }
            if batch_id:
                self._register_run_in_batch(
                    batch_id=str(batch_id),
                    run_id=job_id,
                    label=batch_label,
                )
            _logger.info(
                f"Sim job {job_id} ({target_date}) finished in {self.last_run_time:.2f}s | "
                f"DiskHits={len(hit_tracks)} | Executed={len(ran_tracks)} | ColdModes={sorted(cold_modes)}"
            )
            return results

        except Exception as e:
            self.latest_error = str(e)
            self.progress_status = f"Failed: {e}"
            _logger.error(f"Simulation job error for {job_id}: {e}")
            return {"error": str(e), "status": "failed"}
        finally:
            if process and process.is_alive():
                try:
                    process.terminate()
                    process.join(timeout=0.5)
                    if process.is_alive():
                        process.kill()
                except Exception:
                    pass
            self._current_process = None
            if result_file and os.path.exists(result_file):
                try:
                    os.remove(result_file)
                except Exception:
                    pass
            if queue:
                try:
                    queue.close()
                    queue.cancel_join_thread()
                except Exception:
                    pass
            self.is_running = False
            if self._current_task is cur_task:
                self._current_task = None

    def _assemble_cached_results(
        self,
        target_date: str,
        specs: List[Dict[str, Any]],
        records_by_key: Dict[Tuple[str, str], Dict[str, Any]],
        cache_stats: Optional[Dict[str, Any]] = None,
        fully_cached: bool = False,
    ) -> Dict[str, Any]:
        """Assemble merged matrix & trade details in canonical spec order per mode."""
        merged_matrix: Dict[str, Dict[str, Any]] = {}
        merged_details: Dict[str, Dict[str, Any]] = {}
        empty_stats = {
            "trades": 0, "wins": 0, "losses": 0, "win_rate": 0.0,
            "gross_pnl": 0.0, "brokerage": 0.0, "net_pnl": 0.0,
            "max_dd": 0.0, "max_dd_pct": 0.0, "profit_factor": 0.0,
        }
        for sp in specs:
            m = sp["mode"]
            tr = sp["track_name"]
            merged_matrix.setdefault(m, {})
            merged_details.setdefault(m, {})
            rec = records_by_key.get((m, tr)) or {}
            merged_matrix[m][tr] = dict(rec.get("matrix") or empty_stats)
            det = rec.get("details") or {"trades": [], "curve": []}
            merged_details[m][tr] = {
                "trades": list(det.get("trades") or []),
                "curve": list(det.get("curve") or []),
            }
        out: Dict[str, Any] = {
            "date": target_date,
            "cached": bool(fully_cached),
            "matrix": merged_matrix,
            "details": merged_details,
        }
        if cache_stats is not None:
            out["cache_stats"] = cache_stats
        return out

    def _execute_worker_plan(
        self,
        target_date: str,
        worker_plan: List[Dict[str, Any]],
        progress_cb: Optional[Callable[[str], None]] = None,
        precompute_candles: bool = False,
    ) -> Dict[str, Any]:
        """Execute one or more trimmed (modes, params) batches sequentially, loading parquet once."""
        if progress_cb:
            progress_cb(f"Ingesting market dataset once for {target_date}...")
        self._ensure_cache(target_date)

        combined_matrix: Dict[str, Dict[str, Any]] = {}
        combined_details: Dict[str, Dict[str, Any]] = {}
        for idx, step in enumerate(worker_plan):
            step_modes = step.get("modes") or ["paper", "paper_delayed"]
            step_params = step.get("params") or {}
            if progress_cb:
                progress_cb(
                    f"Simulating {','.join(step_modes)} subset ({idx + 1}/{len(worker_plan)}) for {target_date}..."
                )
            res = self._execute_simulation_sync(
                target_date=target_date,
                params=step_params,
                progress_cb=progress_cb,
                precompute_candles=precompute_candles,
            )
            for m, tmap in (res.get("matrix") or {}).items():
                combined_matrix.setdefault(m, {}).update(tmap)
            for m, dmap in (res.get("details") or {}).items():
                combined_details.setdefault(m, {}).update(dmap)

        return {
            "date": target_date,
            "cached": False,
            "matrix": combined_matrix,
            "details": combined_details,
        }

    def _execute_simulation_sync(
        self,
        target_date: str,
        params: Dict[str, Any],
        progress_cb: Optional[Callable[[str], None]] = None,
        precompute_candles: bool = False,
    ) -> Dict[str, Any]:
        """Synchronous execution inside dedicated worker process."""
        if progress_cb:
            progress_cb(f"Ingesting and caching market dataset for {target_date}...")
        self._ensure_cache(target_date)

        msg = f"Executing simulation across modes for {target_date}..."
        self.progress_status = msg
        if progress_cb:
            progress_cb(msg)

        data_path = self._resolve_data_path(target_date)
        glob = params.get("global_settings", {})
        modes = glob.get("modes") or ["paper", "paper_delayed"]
        capital = float(glob["capital"]) if glob.get("capital") is not None else 250000.0
        min_delay_ms = float(glob["min_delay_ms"]) if glob.get("min_delay_ms") is not None else 200.0
        max_delay_ms = float(glob["max_delay_ms"]) if glob.get("max_delay_ms") is not None else 500.0
        brokerage = float(glob["brokerage_per_order"]) if glob.get("brokerage_per_order") is not None else DEFAULT_BROKERAGE_PER_ORDER
        sell_charge_pct = float(glob["sell_premium_charge_pct"]) if glob.get("sell_premium_charge_pct") is not None else DEFAULT_SELL_PREMIUM_CHARGE_PCT
        gst_pct = float(glob["gst_pct"]) if glob.get("gst_pct") is not None else DEFAULT_GST_PCT
        min_pole_pct = float(glob["min_pole_pct"]) if glob.get("min_pole_pct") is not None else 0.005
        freeze_time = glob.get("entry_freeze_time", "15:00")
        squareoff_time = glob.get("eod_squareoff_time", "15:15")

        # Compose strategy configuration dictionary
        strategy_cfg = self._build_custom_strategy_cfg(params)

        engine = ColumnarSimEngine(
            data_path=data_path,
            modes=modes,
            capital=capital,
            min_delay_ms=min_delay_ms,
            max_delay_ms=max_delay_ms,
            brokerage_per_order=brokerage,
            sell_charge_pct=sell_charge_pct,
            gst_pct=gst_pct,
            min_pole_pct=min_pole_pct,
            entry_freeze_time=freeze_time,
            eod_squareoff_time=squareoff_time,
            session_date=target_date,
            strategy_cfg=strategy_cfg,
            shm_name=f"shm_sim_ohlc_{os.getpid()}",
            cached_equity_df=self.cached_equity_df,
            cached_options_df=self.cached_options_df,
        )

        try:
            matrix_results = engine.run_simulation()
        finally:
            from core.candles.shm_layout import unlink_shm
            unlink_shm(engine.shm_name)

        # Precompute candles ONLY when explicitly requested (lazy-loaded on click in UI via /api/chart/candles)
        precomputed_underlyings: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
        precomputed_options: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
        if precompute_candles:
            if progress_cb:
                progress_cb("Precomputing chart candles for closed trades...")
            unique_underlyings = set()
            unique_options = set()
            for m in modes:
                for tr_obj in engine.closed_trades.get(m, []):
                    tr_dict = tr_obj.to_dict() if hasattr(tr_obj, "to_dict") else tr_obj
                    tr_sym = str(tr_dict.get("symbol", "")).strip()
                    tr_tok = str(tr_dict.get("token", "")).strip()
                    meta = tr_dict.get("metadata") or {}
                    u_tok = str(meta.get("underlying_token", "") or f"NSE:{tr_sym}").strip()
                    opt_sym = str(meta.get("option_symbol", "") or tr_sym).strip()
                    if tr_sym:
                        unique_underlyings.add((u_tok, tr_sym))
                    if tr_tok:
                        unique_options.add((tr_tok, opt_sym))

            candle_svc = CandleService(recordings_dir=self.recordings_dir)
            for u_tok, tr_sym in unique_underlyings:
                try:
                    precomputed_underlyings[(u_tok, tr_sym)] = candle_svc.get_candles(
                        target_date=target_date,
                        token=u_tok,
                        symbol=tr_sym,
                        is_option=False,
                        interval_minutes=5,
                        source_df=self.cached_equity_df,
                    )
                except Exception:
                    precomputed_underlyings[(u_tok, tr_sym)] = []

            for tr_tok, opt_sym in unique_options:
                try:
                    precomputed_options[(tr_tok, opt_sym)] = candle_svc.get_candles(
                        target_date=target_date,
                        token=tr_tok,
                        symbol=opt_sym,
                        is_option=True,
                        interval_minutes=5,
                        source_df=self.cached_options_df,
                    )
                except Exception:
                    precomputed_options[(tr_tok, opt_sym)] = []

        # Format closed trades & curves per mode & track
        trade_details_by_mode: Dict[str, Dict[str, Any]] = {}
        for m in modes:
            trade_details_by_mode[m] = {}
            track_trades: Dict[str, List[Dict[str, Any]]] = {}
            for tr_obj in engine.closed_trades.get(m, []):
                tr_dict = tr_obj.to_dict() if hasattr(tr_obj, "to_dict") else tr_obj
                tr_name = tr_dict.get("track", "unknown")
                if tr_name not in track_trades:
                    track_trades[tr_name] = []
                track_trades[tr_name].append(tr_dict)

            for tr_name, tr_list in track_trades.items():
                formatted_trades = []
                for tr in sorted(tr_list, key=lambda t: float(t.get("entry_time") or 0.0)):
                    tr_copy = dict(tr)
                    e_ts = float(tr.get("entry_time") or 0.0)
                    x_ts = float(tr.get("exit_time") or 0.0)
                    tr_copy["entry_time_str"] = _safe_format_ts(e_ts)
                    tr_copy["exit_time_str"] = _safe_format_ts(x_ts)

                    entry_p = float(tr.get("entry_price", 0.0))
                    exit_p = float(tr["exit_price"]) if tr.get("exit_price") is not None else 0.0
                    pnl = float(tr.get("realized_pnl", 0.0))
                    ret_pct = (exit_p - entry_p) / entry_p if entry_p > 0 else 0.0
                    tr_meta = tr.get("metadata") or {}
                    fee = resolve_trade_charges(
                        tr,
                        brokerage_per_order=brokerage,
                        sell_charge_pct=sell_charge_pct,
                        gst_pct=gst_pct,
                    )

                    tr_copy["pnl"] = round(pnl, 2)
                    tr_copy["return_pct"] = round(ret_pct * 100.0, 2)
                    tr_copy["brokerage"] = round(fee, 2)
                    tr_copy["net_pnl"] = round(pnl - fee, 2)
                    tr_copy["date"] = target_date

                    u_entry = (
                        tr.get("underlying_entry_price")
                        or tr_meta.get("underlying_entry_price")
                        or tr_meta.get("trigger_price")
                        or tr.get("trigger_price")
                    )
                    if u_entry is not None:
                        tr_copy["underlying_entry_price"] = float(u_entry)
                        tr_copy["trigger_price"] = float(u_entry)

                    # Format clean entry reason / archetype
                    raw_entry = (
                        tr.get("entry_reason")
                        or tr_meta.get("archetype")
                        or tr_meta.get("entry_reason")
                        or tr.get("trigger")
                        or "Breakout"
                    )
                    arch_map = {
                        "FLAG_BULL_BREAKOUT": "Flag Breakout",
                        "FLAG_BEAR_BREAKDOWN": "Flag Breakdown",
                        "PURE_BULL_BREAKOUT": "Pure Breakout",
                        "PURE_BEAR_BREAKDOWN": "Pure Breakdown",
                        "BULL_FLAG": "Flag Breakout",
                        "BEAR_FLAG": "Flag Breakdown",
                        "PURE_BREAKOUT": "Pure Breakout",
                        "PURE_BREAKDOWN": "Pure Breakdown",
                        "MOMENTUM_BREAKOUT": "Breakout",
                    }
                    disp_entry = arch_map.get(str(raw_entry), str(raw_entry))
                    tr_copy["entry_reason"] = disp_entry
                    tr_copy["raw_entry_reason"] = str(raw_entry)
                    tr_copy["trigger"] = disp_entry

                    if precompute_candles:
                        tr_sym = str(tr.get("symbol", "")).strip()
                        tr_tok = str(tr.get("token", "")).strip()
                        u_tok = str(tr_meta.get("underlying_token", "") or f"NSE:{tr_sym}").strip()
                        opt_sym = str(tr_meta.get("option_symbol", "") or tr_sym).strip()

                        tr_copy["underlying_candles"] = precomputed_underlyings.get((u_tok, tr_sym), [])
                        tr_copy["option_candles"] = precomputed_options.get((tr_tok, opt_sym), [])

                    formatted_trades.append(tr_copy)

                curve = self._build_simulation_curve(formatted_trades)
                trade_details_by_mode[m][tr_name] = {
                    "trades": formatted_trades,
                    "curve": curve,
                }

        return {
            "date": target_date,
            "cached": True,
            "matrix": matrix_results,
            "details": trade_details_by_mode,
        }

    def _build_custom_strategy_cfg(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Construct strategy.json payload from client parameter overrides and composition."""
        base_tracks = params.get("base_tracks", {})
        custom_tracks = params.get("custom_tracks", [])
        composite_tracks = params.get("composite_tracks", [])

        enabled_spec: List[Dict[str, Any]] = []
        track_params_dict: Dict[str, Any] = {}

        # 1. Base tracks (retain sub-track parameters in track_params_dict even when standalone track is disabled/cached)
        for base_name, b_cfg in base_tracks.items():
            p = dict(b_cfg)
            modes = p.pop("modes", ["ATM"])
            enabled_flag = p.pop("enabled", True)
            track_params_dict[base_name] = p
            if enabled_flag and modes:
                enabled_spec.append({
                    "type": "base",
                    "name": base_name,
                    "modes": modes,
                })

        # 2. Custom tracks (composed by user)
        glob = params.get("global_settings", {})
        from core.config.config_loader import get_config_manager
        cfg_mgr = get_config_manager()
        mom_cfg = cfg_mgr.strategy.get("strategies", {}).get("momentum", {})
        glob_cap = glob.get("capital")

        for c in custom_tracks:
            c_type = c.get("type", "base")
            c_name = c.get("name")
            if not c_name:
                continue

            if c_type == "base":
                arch = c.get("archetype", "fast_momentum")
                mode = c.get("mode", "ATM")
                enabled_spec.append({
                    "type": "base",
                    "name": arch,
                    "modes": [mode],
                })
                custom_p = dict(track_params_dict.get(arch, {}))
                for k in ["target_pct", "sl_pct", "sl_floor_pct", "trailing_step_pct", "timeout_sec", "fixed_target_inr", "breakeven_trigger_pct", "target_decay_sec", "decay_floor_pct", "stagnation_timeout_sec", "deceleration_timeout_sec", "midday_timeout_sec", "midday_breakeven_pct", "midday_trailing_step_pct", "ratchet_stale_timeout_sec", "profit_trail_threshold_pct", "profit_trail_ratio"]:
                    if k in c and c[k] is not None:
                        custom_p[k] = float(c[k])
                track_params_dict[c_name] = custom_p
            elif c_type == "composite":
                c_cap = c["capital"] if c.get("capital") is not None else (glob_cap if glob_cap is not None else 250000.0)
                enabled_spec.append({
                    "type": "composite",
                    "name": c_name,
                    "shared_pool": bool(c.get("shared_pool", True)),
                    "capital": float(c_cap),
                    "composition": c.get("composition", []),
                })

        # 3. Enabled composites
        for comp in composite_tracks:
            if comp.get("enabled", True):
                comp_entry: Dict[str, Any] = {
                    "type": "composite",
                    "name": comp.get("name"),
                    "shared_pool": comp.get("shared_pool", True),
                    "composition": comp.get("composition", []),
                }
                comp_cap = comp.get("capital") if comp.get("capital") is not None else glob_cap
                if comp_cap is not None:
                    comp_entry["capital"] = float(comp_cap)
                enabled_spec.append(comp_entry)

        base_risk = dict(cfg_mgr.get_risk_config())
        if "enable_circuit_breaker" in glob:
            base_risk["enable_circuit_breaker"] = bool(glob["enable_circuit_breaker"])
        if "daily_loss_limit_inr" in glob and glob["daily_loss_limit_inr"] is not None:
            base_risk["daily_loss_limit_inr"] = float(glob["daily_loss_limit_inr"])
        if "max_spread_pct" in glob and glob["max_spread_pct"] is not None:
            base_risk["max_spread_pct"] = float(glob["max_spread_pct"])
        if "atr_spread_gate_enabled" in glob:
            base_risk["atr_spread_gate_enabled"] = bool(glob["atr_spread_gate_enabled"])
        if "atr_spread_gate_mult" in glob and glob["atr_spread_gate_mult"] is not None:
            base_risk["atr_spread_gate_mult"] = float(glob["atr_spread_gate_mult"])

        base_scoring = dict(cfg_mgr.get_scoring_config())
        if "min_candle_elapsed_sec" in glob and glob["min_candle_elapsed_sec"] is not None:
            base_scoring["min_candle_elapsed_sec"] = float(glob["min_candle_elapsed_sec"])
        if "flag_pole_buffer_pct" in glob and glob["flag_pole_buffer_pct"] is not None:
            base_scoring["flag_pole_buffer_pct"] = float(glob["flag_pole_buffer_pct"])
        if "pure_3bar_expansion_pct" in glob and glob["pure_3bar_expansion_pct"] is not None:
            base_scoring["pure_3bar_expansion_pct"] = float(glob["pure_3bar_expansion_pct"])
        if "max_alerts_per_symbol_per_day" in glob:
            cap_v = glob["max_alerts_per_symbol_per_day"]
            base_scoring["max_alerts_per_symbol_per_day"] = int(cap_v) if cap_v is not None else None

        base_opt_scale = dict(cfg_mgr.strategy.get("strategies", {}).get("momentum", {}).get("option_convexity_scaling") or {})
        if "opt_scale_enabled" in glob:
            base_opt_scale["enabled"] = bool(glob["opt_scale_enabled"])

        brok_val = (
            float(glob["brokerage_per_order"])
            if glob.get("brokerage_per_order") is not None
            else float(mom_cfg.get("brokerage_per_order", DEFAULT_BROKERAGE_PER_ORDER))
        )
        sell_pct_val = (
            float(glob["sell_premium_charge_pct"])
            if glob.get("sell_premium_charge_pct") is not None
            else float(mom_cfg.get("sell_premium_charge_pct", DEFAULT_SELL_PREMIUM_CHARGE_PCT))
        )
        gst_val = (
            float(glob["gst_pct"])
            if glob.get("gst_pct") is not None
            else float(mom_cfg.get("gst_pct", DEFAULT_GST_PCT))
        )
        return {
            "strategies": {
                "momentum": {
                    "enabled_tracks": enabled_spec,
                    "tracks": track_params_dict,
                    "track_profile": params.get("track_profile", "default"),
                    "brokerage_per_order": brok_val,
                    "sell_premium_charge_pct": sell_pct_val,
                    "gst_pct": gst_val,
                    "entry_freeze_time": glob.get("entry_freeze_time", "15:00"),
                    "eod_squareoff_time": glob.get("eod_squareoff_time", "15:15"),
                    "scoring_engine_3_0": base_scoring,
                    "option_convexity_scaling": base_opt_scale,
                    "risk": base_risk,
                }
            }
        }

    def _build_simulation_curve(self, trades: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Cumulative realized PnL curve plotted across time with net and gross values."""
        if not trades:
            return []

        closed_trades = [tr for tr in trades if float(tr.get("exit_time") or 0.0) > 0]
        if not closed_trades:
            return []

        closed_sorted = sorted(closed_trades, key=lambda t: float(t.get("exit_time") or 0.0))
        curve = []
        cum_net = 0.0
        cum_gross = 0.0

        first_ts = float(closed_sorted[0].get("exit_time") or 0.0)
        curve.append({
            "time": _safe_format_ts(first_ts - 60.0),
            "timestamp": round(first_ts - 60.0, 1),
            "net_pnl": 0.0,
            "gross_pnl": 0.0,
            "pnl": 0.0,
        })

        for tr in closed_sorted:
            x_ts = float(tr.get("exit_time") or 0.0)
            net_pnl = float(tr.get("net_pnl", 0.0))
            gross_pnl = float(tr.get("pnl", 0.0) or tr.get("realized_pnl", 0.0))
            cum_net += net_pnl
            cum_gross += gross_pnl
            curve.append({
                "time": _safe_format_ts(x_ts),
                "timestamp": round(x_ts, 1),
                "net_pnl": round(cum_net, 2),
                "gross_pnl": round(cum_gross, 2),
                "pnl": round(cum_net, 2),
            })

        return curve

    # ------------------------------------------------------------------
    # Batch Simulation Reporting & Market Regime Analytics
    # ------------------------------------------------------------------
    def _register_run_in_batch(
        self,
        batch_id: str,
        run_id: str,
        label: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Register or append a completed simulation run ID under a logical batch."""
        batch = self.batches_history.get(batch_id)
        if batch is None:
            batch = {
                "batch_id": batch_id,
                "label": label or batch_id,
                "run_ids": [],
                "created_at": datetime.now(IST).strftime("%H:%M:%S"),
            }
            self.batches_history[batch_id] = batch
        elif label and batch.get("label") == batch_id:
            batch["label"] = label

        if run_id and run_id not in batch["run_ids"]:
            batch["run_ids"].append(run_id)
        return batch

    def get_session_regime(self, target_date: str) -> Dict[str, Any]:
        """Classify and cache market regime for a session date (in-memory DF or Parquet)."""
        eq_df = self.cached_equity_df if self.cached_date == target_date else None
        return self.regime_classifier.get_regime(target_date, equity_df=eq_df)

    def create_or_update_batch(
        self,
        batch_id: Optional[str] = None,
        label: Optional[str] = None,
        run_ids: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Create or update a batch record from explicit or currently stored completed runs."""
        resolved_id = (batch_id or "").strip() or f"BATCH-{len(self.batches_history) + 1}"
        if run_ids is None:
            unbatched_ids = [
                rid for rid, r in self.runs_history.items()
                if r.get("results") and not r.get("batch_id")
            ]
            candidate_ids = unbatched_ids if unbatched_ids else [
                rid for rid, r in self.runs_history.items() if r.get("results")
            ]
        else:
            candidate_ids = [
                rid for rid in run_ids
                if rid in self.runs_history and self.runs_history[rid].get("results")
            ]

        batch = {
            "batch_id": resolved_id,
            "label": (label or "").strip() or resolved_id,
            "run_ids": list(dict.fromkeys(candidate_ids)),
            "created_at": (
                self.batches_history[resolved_id].get("created_at")
                if resolved_id in self.batches_history
                else datetime.now(IST).strftime("%H:%M:%S")
            ),
        }
        self.batches_history[resolved_id] = batch
        for rid in batch["run_ids"]:
            if rid in self.runs_history and not self.runs_history[rid].get("batch_id"):
                self.runs_history[rid]["batch_id"] = resolved_id
        return batch

    def _resolve_batch_runs(self, batch_id: str) -> Tuple[Optional[Dict[str, Any]], List[Dict[str, Any]]]:
        """Resolve runs list for an explicit batch_id or the virtual '__all__' aggregate batch."""
        if batch_id in ("__all__", "all", "ALL"):
            runs = [r for r in self.runs_history.values() if r.get("results")]
            dates = sorted({str(r.get("date") or "") for r in runs if r.get("date")})
            label = f"All Runs ({dates[0]} to {dates[-1]})" if len(dates) >= 2 else "All Completed Runs"
            meta = {
                "batch_id": "__all__",
                "label": label,
                "run_ids": [r["id"] for r in runs],
                "created_at": "",
            }
            return meta, runs

        meta = self.batches_history.get(batch_id)
        if meta is None:
            # Also match runs directly if stored runs carry batch_id without prior explicit registration
            direct_runs = [
                r for r in self.runs_history.values()
                if r.get("batch_id") == batch_id and r.get("results")
            ]
            if not direct_runs:
                return None, []
            meta = self.create_or_update_batch(
                batch_id=batch_id,
                label=batch_id,
                run_ids=[r["id"] for r in direct_runs],
            )

        runs = [
            self.runs_history[rid]
            for rid in meta.get("run_ids", [])
            if rid in self.runs_history and self.runs_history[rid].get("results")
        ]
        return meta, runs

    def get_batch_report(
        self,
        batch_id: str,
        regime_filter: Optional[str] = None,
        intraday_window: Optional[str] = None,
        rank_by: str = "net_pnl",
    ) -> Optional[Dict[str, Any]]:
        """Build full aggregated Batch Simulation Report with cached market regimes."""
        meta, runs = self._resolve_batch_runs(batch_id)
        if meta is None:
            return None

        regimes_by_date: Dict[str, Dict[str, Any]] = {}
        for r in runs:
            d = str(r.get("date") or "")
            if d and d not in regimes_by_date:
                regimes_by_date[d] = self.get_session_regime(d)

        return compute_batch_report(
            runs=runs,
            regimes_by_date=regimes_by_date,
            batch_id=meta["batch_id"],
            batch_label=meta.get("label") or meta["batch_id"],
            regime_filter=regime_filter,
            intraday_window=intraday_window,
            rank_by=rank_by,
        )

    def list_batches(self) -> Dict[str, Any]:
        """List registered batches plus multi-batch comparison metrics when multiple exist."""
        reports: List[Dict[str, Any]] = []
        items: List[Dict[str, Any]] = []

        for bid in list(self.batches_history.keys()):
            rep = self.get_batch_report(bid)
            if not rep:
                continue
            reports.append(rep)
            sm = rep["summary"]
            items.append({
                "batch_id": bid,
                "label": rep["batch_label"],
                "created_at": self.batches_history[bid].get("created_at", ""),
                "sessions": sm["total_sessions"],
                "date_start": sm["date_start"],
                "date_end": sm["date_end"],
                "portfolio_avg_net_pnl": sm["portfolio_avg_net_pnl"],
                "portfolio_max_dd_pct": sm["portfolio_max_dd_pct"],
                "portfolio_daily_win_rate_pct": sm["portfolio_daily_win_rate_pct"],
                "track_count": sm["track_count"],
            })

        return {
            "batches": items,
            "comparison": build_batch_comparison_summary(reports) if len(reports) >= 2 else [],
            "completed_runs_count": sum(1 for r in self.runs_history.values() if r.get("results")),
        }

    def export_batch_report(
        self,
        batch_id: str,
        fmt: str = "md",
        regime_filter: Optional[str] = None,
        intraday_window: Optional[str] = None,
        rank_by: str = "net_pnl",
    ) -> Optional[Tuple[str, str, str]]:
        """Export a batch report as (content, content_type, filename)."""
        rep = self.get_batch_report(
            batch_id,
            regime_filter=regime_filter,
            intraday_window=intraday_window,
            rank_by=rank_by,
        )
        if rep is None:
            return None
        safe_id = "".join(ch if (ch.isalnum() or ch in ("-", "_")) else "_" for ch in batch_id)
        if fmt.lower() == "csv":
            return export_batch_csv(rep), "text/csv", f"batch_report_{safe_id}.csv"
        return export_batch_markdown(rep), "text/markdown", f"batch_report_{safe_id}.md"
