"""
Dynamic Track Construction Factory.

Builds and instantiates strategy execution tracks from configuration-driven schemas.
Supports:
- Track profile configuration loading from `config/tracks/{profile}.json` or direct paths.
  Presets: 'default', 'v1', 'v2', or user-defined JSON files.
- Standalone Base Tracks with explicit moneyness modes (e.g. fast_momentum_ATM, delta_scalp_ITM1).
- Composite Tracks with sub-track compositions and shared vs equal-share capital pools.
- Full registry of v1 baseline tracks and v2 multi-regime tracks (12 total archetypes).
"""
import json
import os
from typing import Any, Dict, List, Optional
from common.interfaces import ExecutionContext
from common.tracks.base_track import BaseTrack
from common.tracks.fast_momentum import FastMomentumTrack
from common.tracks.trend_pullback import TrendPullbackTrack
from common.tracks.fixed_target import FixedTargetTrack
from common.tracks.composite_track import CompositeTrack
from common.tracks.structural_convexity import StructuralConvexityTrack
from common.tracks.opening_thrust_convex import OpeningThrustConvexityTrack
from common.tracks.delta_scalp import DeltaScalpTrack
from common.tracks.micro_chandelier import MicroChandelierTrack
from common.tracks.gamma_runner import GammaRunnerTrack
from common.tracks.volatility_expansion import VolatilityExpansionTrack
from common.tracks.volatility_expansion_ratchet import VolatilityExpansionRatchetTrack
from common.tracks.adaptive_regime import AdaptiveRegimeTrack
from common.tracks.adaptive_regime_ratchet import AdaptiveRegimeRatchetTrack
from common.tracks.trend_pullback_v2 import TrendPullbackV2Track
from core.common.charges import (
    DEFAULT_BROKERAGE_PER_ORDER,
    DEFAULT_GST_PCT,
    DEFAULT_SELL_PREMIUM_CHARGE_PCT,
)
from core.config.config_loader import get_config_manager

TRACK_CLASS_MAP = {
    # v1 baseline tracks
    "fast_momentum": FastMomentumTrack,
    "trend_pullback": TrendPullbackTrack,
    "fixed_target": FixedTargetTrack,
    "composite": CompositeTrack,
    # v2 multi-regime tracks
    "structural_convexity": StructuralConvexityTrack,
    "structural_convexity_runner": StructuralConvexityTrack,
    "opening_thrust_convex": OpeningThrustConvexityTrack,
    "opening_thrust_convex_runner": OpeningThrustConvexityTrack,
    "delta_scalp": DeltaScalpTrack,
    "micro_chandelier": MicroChandelierTrack,
    "micro_chandelier_runner": MicroChandelierTrack,
    "gamma_runner": GammaRunnerTrack,
    "volatility_expansion": VolatilityExpansionTrack,
    "volatility_expansion_ratchet": VolatilityExpansionRatchetTrack,
    "volatility_expansion_ratchet_runner": VolatilityExpansionRatchetTrack,
    "adaptive_regime": AdaptiveRegimeTrack,
    "adaptive_regime_ratchet": AdaptiveRegimeRatchetTrack,
    "adaptive_regime_ratchet_runner": AdaptiveRegimeRatchetTrack,
    "trend_pullback_runner": TrendPullbackTrack,
    "trend_pullback_v2": TrendPullbackV2Track,
    "trend_pullback_v2_runner": TrendPullbackV2Track,
}

# Uncapped runner variants: target disabled (keeps running until SL hit or 600s since last ratchet)
RUNNER_PARENT_SPECS: Dict[str, Dict[str, Any]] = {
    "trend_pullback_runner": {
        "parent_type": "trend_pullback",
        "defaults": {"target_pct": 0.0, "timeout_sec": 0.0, "disable_target": True, "ratchet_stale_timeout_sec": 600.0},
    },
    "structural_convexity_runner": {
        "parent_type": "structural_convexity",
        "defaults": {"target_pct": 0.0, "disable_target": True, "ratchet_stale_timeout_sec": 600.0},
    },
    "opening_thrust_convex_runner": {
        "parent_type": "opening_thrust_convex",
        "defaults": {"target_pct": 0.0, "disable_target": True, "ratchet_stale_timeout_sec": 600.0},
    },
    "micro_chandelier_runner": {
        "parent_type": "micro_chandelier",
        "defaults": {"target_pct": 0.0, "trailing_step_pct": 0.02, "disable_target": True, "ratchet_stale_timeout_sec": 600.0},
    },
    "volatility_expansion_ratchet_runner": {
        "parent_type": "volatility_expansion_ratchet",
        "defaults": {"target_pct": 0.0, "disable_target": True, "ratchet_stale_timeout_sec": 600.0},
    },
    "adaptive_regime_ratchet_runner": {
        "parent_type": "adaptive_regime_ratchet",
        "defaults": {"target_pct": 0.0, "disable_target": True, "ratchet_stale_timeout_sec": 600.0},
    },
    "trend_pullback_v2_runner": {
        "parent_type": "trend_pullback_v2",
        "defaults": {"target_pct": 0.0, "timeout_sec": 0.0, "disable_target": True, "ratchet_stale_timeout_sec": 600.0},
    },
}


def load_track_profile(profile_name_or_path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """
    Load a track configuration profile from config/tracks/{name}.json or direct path.
    Supported presets: 'default', 'v1', 'v2', or custom profile filename.
    """
    if not profile_name_or_path:
        profile_name_or_path = "default"

    # If direct path
    if os.path.exists(profile_name_or_path) and os.path.isfile(profile_name_or_path):
        with open(profile_name_or_path, "r", encoding="utf-8") as f:
            return json.load(f)

    # Check config/tracks/ directory
    cand_path = os.path.join("config", "tracks", f"{profile_name_or_path}.json")
    if os.path.exists(cand_path):
        with open(cand_path, "r", encoding="utf-8") as f:
            return json.load(f)

    if profile_name_or_path.endswith(".json"):
        cand_path2 = os.path.join("config", "tracks", profile_name_or_path)
        if os.path.exists(cand_path2):
            with open(cand_path2, "r", encoding="utf-8") as f:
                return json.load(f)

    return None


def _get_momentum_config(
    strategy_cfg: Optional[Dict[str, Any]] = None,
    track_profile: Optional[str] = None,
) -> Dict[str, Any]:
    if strategy_cfg is not None:
        if "strategies" in strategy_cfg and "momentum" in strategy_cfg["strategies"]:
            base_mom = strategy_cfg["strategies"]["momentum"]
        elif "momentum" in strategy_cfg:
            base_mom = strategy_cfg["momentum"]
        else:
            base_mom = strategy_cfg

        has_explicit_enabled = bool(_get_enabled_tracks_spec(base_mom))
        prof = track_profile or strategy_cfg.get("track_profile") or base_mom.get("track_profile") or base_mom.get("profile")
        if prof and (track_profile or not has_explicit_enabled):
            loaded = load_track_profile(prof)
            if loaded:
                res = dict(base_mom)
                res["enabled_tracks"] = loaded.get("enabled_tracks", [])
                t_dict = dict(res.get("tracks", {}))
                t_dict.update(loaded.get("tracks", {}))
                res["tracks"] = t_dict
                return res
        elif not has_explicit_enabled:
            default_prof = load_track_profile("default")
            if default_prof:
                res = dict(base_mom)
                res["enabled_tracks"] = default_prof.get("enabled_tracks", [])
                t_dict = dict(res.get("tracks", {}))
                t_dict.update(default_prof.get("tracks", {}))
                res["tracks"] = t_dict
                return res
        return base_mom

    if track_profile:
        loaded = load_track_profile(track_profile)
        if loaded:
            return loaded

    default_prof = load_track_profile("default")
    if default_prof:
        return default_prof

    cfg = get_config_manager()
    return cfg.strategy.get("strategies", {}).get("momentum", {})


def _get_enabled_tracks_spec(momentum_cfg: Dict[str, Any]) -> Optional[List[Dict[str, Any]]]:
    return (
        momentum_cfg.get("enabled_tracks")
        or momentum_cfg.get("enabled")
        or momentum_cfg.get("tracks", {}).get("enabled_tracks")
        or momentum_cfg.get("tracks", {}).get("enabled")
    )


def get_enabled_track_names(
    strategy_cfg: Optional[Dict[str, Any]] = None,
    track_profile: Optional[str] = None,
) -> List[str]:
    """
    Extract top-level executable track names from strategy configuration or profile.
    Example output for standard config:
        ['fast_momentum_ATM', 'fast_momentum_ITM', 'combination']
    """
    momentum_cfg = _get_momentum_config(strategy_cfg, track_profile=track_profile)
    spec = _get_enabled_tracks_spec(momentum_cfg)

    if not spec:
        # Fallback legacy track list
        t_dict = momentum_cfg.get("tracks", {})
        if t_dict:
            return list(t_dict.keys())
        return ["fast_momentum", "trend_pullback", "trend_pullback_runner"]

    names: List[str] = []
    for entry in spec:
        if not isinstance(entry, dict):
            if isinstance(entry, str):
                names.append(entry)
            continue

        t_type = entry.get("type", "base").lower()
        t_name = entry.get("name")
        if not t_name:
            continue

        if t_type == "base":
            modes = entry.get("modes", [])
            if modes:
                for m in modes:
                    names.append(f"{t_name}_{m}")
            else:
                names.append(t_name)
        elif t_type == "composite":
            names.append(t_name)

    return names


def _parse_composition(composition: Any) -> List[tuple]:
    """Normalize composition structures (list of dicts or single dict) into [(sub_name, mode), ...]."""
    items = []
    if isinstance(composition, list):
        for elem in composition:
            if isinstance(elem, dict):
                for sub_name, modes in elem.items():
                    if isinstance(modes, list):
                        for m in modes:
                            items.append((sub_name, m))
                    elif isinstance(modes, str):
                        items.append((sub_name, modes))
    elif isinstance(composition, dict):
        for sub_name, modes in composition.items():
            if isinstance(modes, list):
                for m in modes:
                    items.append((sub_name, m))
            elif isinstance(modes, str):
                items.append((sub_name, modes))
    return items


def _resolve_option_scaling_cfg(
    momentum_cfg: Dict[str, Any],
    strategy_cfg: Optional[Dict[str, Any]],
    cfg_mgr: Any,
) -> Dict[str, Any]:
    """Resolve option_convexity_scaling config from explicit override or config/strategies.json."""
    strat_root = cfg_mgr.strategy.get("strategies", {}).get("momentum", {})
    base_scale = dict(strat_root.get("option_convexity_scaling") or {})
    if strategy_cfg:
        s_mom = (
            strategy_cfg.get("strategies", {}).get("momentum", {})
            if "strategies" in strategy_cfg
            else strategy_cfg.get("momentum", strategy_cfg)
        )
        if isinstance(s_mom, dict) and "option_convexity_scaling" in s_mom:
            base_scale.update(s_mom.get("option_convexity_scaling") or {})
    if "option_convexity_scaling" in momentum_cfg:
        base_scale.update(momentum_cfg.get("option_convexity_scaling") or {})
    return base_scale


def _instantiate_base_track(
    base_type: str,
    track_name: str,
    context: ExecutionContext,
    preferred_mode: Optional[str] = None,
    parent_track: Optional[str] = None,
    track_params: Optional[Dict[str, Any]] = None,
    entry_freeze_time: Optional[str] = None,
    eod_squareoff_time: Optional[str] = None,
) -> BaseTrack:
    raw_p = dict(track_params or {})
    runner_spec = RUNNER_PARENT_SPECS.get(base_type)
    eff_base_type = base_type
    if runner_spec:
        eff_base_type = str(runner_spec["parent_type"])
        merged_p = dict(runner_spec.get("defaults") or {})
        merged_p.update(raw_p)
        # Runner variants always run uncapped until SL or stale-ratchet timer
        merged_p["target_pct"] = 0.0
        merged_p["disable_target"] = True
        merged_p.setdefault("ratchet_stale_timeout_sec", 600.0)
        raw_p = merged_p

    track_inst = _build_base_track_instance(
        base_type=eff_base_type,
        track_name=track_name,
        context=context,
        preferred_mode=preferred_mode,
        parent_track=parent_track,
        track_params=raw_p,
        entry_freeze_time=entry_freeze_time,
        eod_squareoff_time=eod_squareoff_time,
    )
    opt_scale = raw_p.get("option_scaling_cfg")
    if opt_scale:
        track_inst.option_scaling_cfg = dict(opt_scale)
    if raw_p.get("brokerage_per_order") is not None:
        track_inst.brokerage_per_order = float(raw_p["brokerage_per_order"])
    if raw_p.get("sell_premium_charge_pct") is not None:
        track_inst.sell_premium_charge_pct = float(raw_p["sell_premium_charge_pct"])
    if raw_p.get("gst_pct") is not None:
        track_inst.gst_pct = float(raw_p["gst_pct"])
    if raw_p.get("disable_target") is not None:
        track_inst.disable_target = bool(raw_p["disable_target"])
    elif float(raw_p.get("target_pct", 1.0) or 0.0) <= 0.0:
        track_inst.disable_target = True
    if raw_p.get("ratchet_stale_timeout_sec") is not None:
        track_inst.ratchet_stale_timeout_sec = float(raw_p["ratchet_stale_timeout_sec"])
    return track_inst


def _build_base_track_instance(
    base_type: str,
    track_name: str,
    context: ExecutionContext,
    preferred_mode: Optional[str] = None,
    parent_track: Optional[str] = None,
    track_params: Optional[Dict[str, Any]] = None,
    entry_freeze_time: Optional[str] = None,
    eod_squareoff_time: Optional[str] = None,
) -> BaseTrack:
    p = track_params or {}
    cls = TRACK_CLASS_MAP.get(base_type, FastMomentumTrack)
    cap = float(p.get("capital", 250000.0))
    be_val = p.get("breakeven_trigger_pct")
    be_trigger = float(be_val) if be_val is not None else 0.025
    if be_trigger > 1.0:
        be_trigger /= 100.0

    frz_time = entry_freeze_time or p.get("entry_freeze_time")
    eod_time = eod_squareoff_time or p.get("eod_squareoff_time")

    if base_type == "fast_momentum":
        stagnation = float(p.get("stagnation_timeout_sec") or p.get("timeout_sec") or 300.0)
        return cls(
            context=context,
            track_name=track_name,
            target_pct=float(p.get("target_pct", 0.12)),
            sl_pct=float(p.get("sl_pct", 0.08)),
            breakeven_trigger_pct=be_trigger,
            target_decay_sec=float(p.get("target_decay_sec", 180.0)),
            decay_floor_pct=float(p.get("decay_floor_pct", 0.04)),
            stagnation_timeout_sec=stagnation,
            max_trades=int(p.get("max_trades", 2)),
            preferred_mode=preferred_mode,
            parent_track=parent_track,
            allocated_capital=cap,
            entry_freeze_time=frz_time,
            eod_squareoff_time=eod_time,
        )
    elif base_type == "trend_pullback":
        timeout = float(p.get("timeout_sec") or p.get("stagnation_timeout_sec") or 1800.0)
        return cls(
            context=context,
            track_name=track_name,
            target_pct=float(p.get("target_pct", 0.25)),
            sl_pct=float(p.get("sl_pct", 0.12)),
            breakeven_trigger_pct=be_trigger,
            max_trades=int(p.get("max_trades", 1)),
            trailing_step_pct=float(p.get("trailing_step_pct", 0.02)),
            timeout_sec=timeout,
            preferred_mode=preferred_mode,
            parent_track=parent_track,
            allocated_capital=cap,
            entry_freeze_time=frz_time,
            eod_squareoff_time=eod_time,
        )
    elif base_type == "fixed_target":
        timeout = float(p.get("timeout_sec") or p.get("stagnation_timeout_sec") or 600.0)
        return cls(
            context=context,
            track_name=track_name,
            target_pct=float(p.get("target_pct", 0.15)),
            sl_pct=float(p.get("sl_pct", 0.10)),
            breakeven_trigger_pct=be_trigger,
            fixed_target_inr=float(p.get("fixed_target_inr", 750.0)),
            timeout_sec=timeout,
            max_trades=int(p.get("max_trades", 2)),
            preferred_mode=preferred_mode,
            parent_track=parent_track,
            allocated_capital=cap,
            entry_freeze_time=frz_time,
            eod_squareoff_time=eod_time,
        )
    elif base_type == "structural_convexity":
        return cls(
            context=context,
            track_name=track_name,
            target_pct=float(p.get("target_pct", 1.0)),
            sl_pct=float(p.get("sl_pct", 0.12)),
            breakeven_trigger_pct=float(p.get("breakeven_trigger_pct", 0.08)),
            profit_trail_threshold_pct=float(p.get("profit_trail_threshold_pct", 0.15)),
            profit_trail_ratio=float(p.get("profit_trail_ratio", 0.50)),
            preferred_mode=preferred_mode or "ATM",
            parent_track=parent_track,
            allocated_capital=cap,
            entry_freeze_time=frz_time,
            eod_squareoff_time=eod_time,
        )
    elif base_type == "opening_thrust_convex":
        return cls(
            context=context,
            track_name=track_name,
            target_pct=float(p.get("target_pct", 0.35)),
            sl_pct=float(p.get("sl_pct", 0.06)),
            breakeven_trigger_pct=float(p.get("breakeven_trigger_pct", 0.15)),
            cutoff_time=str(p.get("cutoff_time", "10:45")),
            preferred_mode=preferred_mode or "ATM",
            parent_track=parent_track,
            allocated_capital=cap,
            entry_freeze_time=frz_time,
            eod_squareoff_time=eod_time,
        )
    elif base_type == "delta_scalp":
        return cls(
            context=context,
            track_name=track_name,
            target_pct=float(p.get("target_pct", 0.07)),
            sl_pct=float(p.get("sl_pct", 0.04)),
            velocity_timeout_sec=float(p.get("velocity_timeout_sec", 180.0)),
            preferred_mode=preferred_mode or "ITM2",
            parent_track=parent_track,
            allocated_capital=cap,
            entry_freeze_time=frz_time,
            eod_squareoff_time=eod_time,
        )
    elif base_type == "micro_chandelier":
        return cls(
            context=context,
            track_name=track_name,
            target_pct=float(p.get("target_pct", 0.10)),
            sl_pct=float(p.get("sl_pct", 0.05)),
            stagnation_timeout_sec=float(p.get("stagnation_timeout_sec", 300.0)),
            trailing_step_pct=float(p.get("trailing_step_pct", 0.02)),
            preferred_mode=preferred_mode or "ITM1",
            parent_track=parent_track,
            allocated_capital=cap,
            entry_freeze_time=frz_time,
            eod_squareoff_time=eod_time,
        )
    elif base_type == "gamma_runner":
        return cls(
            context=context,
            track_name=track_name,
            target_pct=float(p.get("target_pct", 0.75)),
            sl_pct=float(p.get("sl_pct", 0.15)),
            preferred_mode=preferred_mode or "OTM2",
            parent_track=parent_track,
            allocated_capital=cap,
            entry_freeze_time=frz_time,
            eod_squareoff_time=eod_time,
        )
    elif base_type == "volatility_expansion":
        return cls(
            context=context,
            track_name=track_name,
            target_pct=float(p.get("target_pct", 0.25)),
            sl_pct=float(p.get("sl_pct", 0.08)),
            breakeven_trigger_pct=float(p.get("breakeven_trigger_pct", 0.10)),
            deceleration_timeout_sec=float(p.get("deceleration_timeout_sec", 300.0)),
            preferred_mode=preferred_mode or "ATM",
            parent_track=parent_track,
            allocated_capital=cap,
            entry_freeze_time=frz_time,
            eod_squareoff_time=eod_time,
        )
    elif base_type == "volatility_expansion_ratchet":
        return cls(
            context=context,
            track_name=track_name,
            target_pct=float(p.get("target_pct", 0.25)),
            sl_pct=float(p.get("sl_pct", 0.08)),
            breakeven_trigger_pct=float(p.get("breakeven_trigger_pct", 0.05)),
            trailing_step_pct=float(p.get("trailing_step_pct", 0.025)),
            deceleration_timeout_sec=float(p.get("deceleration_timeout_sec", 300.0)),
            preferred_mode=preferred_mode or "ATM",
            parent_track=parent_track,
            allocated_capital=cap,
            entry_freeze_time=frz_time,
            eod_squareoff_time=eod_time,
        )
    elif base_type == "adaptive_regime":
        return cls(
            context=context,
            track_name=track_name,
            target_pct=float(p.get("target_pct", 0.18)),
            sl_pct=float(p.get("sl_pct", 0.07)),
            parent_track=parent_track,
            allocated_capital=cap,
            entry_freeze_time=frz_time,
            eod_squareoff_time=eod_time,
        )
    elif base_type == "adaptive_regime_ratchet":
        return cls(
            context=context,
            track_name=track_name,
            target_pct=float(p.get("target_pct", 0.18)),
            sl_pct=float(p.get("sl_pct", 0.07)),
            breakeven_trigger_pct=float(p.get("breakeven_trigger_pct", 0.05)),
            trailing_step_pct=float(p.get("trailing_step_pct", 0.025)),
            midday_breakeven_pct=float(p.get("midday_breakeven_pct", 0.03)),
            midday_trailing_step_pct=float(p.get("midday_trailing_step_pct", 0.015)),
            midday_timeout_sec=float(p.get("midday_timeout_sec", 600.0)),
            parent_track=parent_track,
            allocated_capital=cap,
            entry_freeze_time=frz_time,
            eod_squareoff_time=eod_time,
        )
    elif base_type == "trend_pullback_v2":
        return cls(
            context=context,
            track_name=track_name,
            target_pct=float(p.get("target_pct", 0.25)),
            sl_pct=float(p.get("sl_pct", 0.06)),
            breakeven_trigger_pct=float(p.get("breakeven_trigger_pct", 0.04)),
            trailing_step_pct=float(p.get("trailing_step_pct", 0.008)),
            timeout_sec=float(p.get("timeout_sec", 3600.0)),
            preferred_mode=preferred_mode or "ITM1",
            parent_track=parent_track,
            allocated_capital=cap,
            entry_freeze_time=frz_time,
            eod_squareoff_time=eod_time,
        )
    else:
        return cls(
            context=context,
            track_name=track_name,
            breakeven_trigger_pct=be_trigger,
            preferred_mode=preferred_mode,
            parent_track=parent_track,
            allocated_capital=cap,
            entry_freeze_time=frz_time,
            eod_squareoff_time=eod_time,
        )


def create_tracks(
    context: ExecutionContext,
    track_filter: Optional[List[str]] = None,
    strategy_cfg: Optional[Dict[str, Any]] = None,
    entry_freeze_time: Optional[str] = None,
    eod_squareoff_time: Optional[str] = None,
    track_profile: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Construct and wire track instances based on configuration, selected profile, and filters.

    Args:
        context: ExecutionContext (Paper, Delayed, Live, or Headless Sim).
        track_filter: Optional subset of track names to instantiate. If single token matches a
                      profile preset ('v1', 'v2', 'default'), it switches profile accordingly.
        strategy_cfg: Optional dictionary overriding strategy configuration.
        entry_freeze_time: Optional 'HH:MM' cutoff time for new entries.
        eod_squareoff_time: Optional 'HH:MM' auto-exit time for open trades.
        track_profile: Specific profile name ('default', 'v1', 'v2') or JSON filepath.

    Returns:
        Dict[str, Union[BaseTrack, CompositeTrack]] mapping effective track_name -> instance.
    """
    eff_profile = track_profile
    if track_filter and len(track_filter) == 1:
        cand_prof = track_filter[0].strip().lower()
        if cand_prof in ("v1", "v2", "default") or os.path.exists(os.path.join("config", "tracks", f"{cand_prof}.json")):
            eff_profile = cand_prof
            track_filter = None

    momentum_cfg = _get_momentum_config(strategy_cfg, track_profile=eff_profile)
    spec = _get_enabled_tracks_spec(momentum_cfg)
    track_params_dict = momentum_cfg.get("tracks", {})

    cfg_mgr = get_config_manager()
    exec_cfg = cfg_mgr.execution.get("execution", {})
    eff_option_scaling = _resolve_option_scaling_cfg(momentum_cfg, strategy_cfg, cfg_mgr)

    eff_freeze = (
        entry_freeze_time
        or momentum_cfg.get("entry_freeze_time")
        or exec_cfg.get("entry_freeze_time")
        or exec_cfg.get(f"{context.mode}_entry_freeze_time")
        or "15:00"
    )

    eff_squareoff = (
        eod_squareoff_time
        or momentum_cfg.get("eod_squareoff_time")
        or exec_cfg.get("eod_squareoff_time")
        or exec_cfg.get(f"{context.mode}_eod_squareoff_time")
        or "15:15"
    )

    eff_brokerage = DEFAULT_BROKERAGE_PER_ORDER
    for brok_cand in (
        momentum_cfg.get("brokerage_per_order"),
        exec_cfg.get("brokerage_per_order"),
        exec_cfg.get(f"{context.mode}", {}).get("brokerage_per_order"),
    ):
        if brok_cand is not None:
            eff_brokerage = float(brok_cand)
            break

    eff_sell_pct = DEFAULT_SELL_PREMIUM_CHARGE_PCT
    for s_cand in (
        momentum_cfg.get("sell_premium_charge_pct"),
        exec_cfg.get("sell_premium_charge_pct"),
        exec_cfg.get(f"{context.mode}", {}).get("sell_premium_charge_pct"),
    ):
        if s_cand is not None:
            eff_sell_pct = float(s_cand)
            break

    eff_gst_pct = DEFAULT_GST_PCT
    for g_cand in (
        momentum_cfg.get("gst_pct"),
        exec_cfg.get("gst_pct"),
        exec_cfg.get(f"{context.mode}", {}).get("gst_pct"),
    ):
        if g_cand is not None:
            eff_gst_pct = float(g_cand)
            break

    ctx_risk_mgr = getattr(context, "risk_mgr", None)
    ctx_capital_raw = getattr(ctx_risk_mgr, "starting_capital", None) if ctx_risk_mgr is not None else None
    ctx_capital = float(ctx_capital_raw) if ctx_capital_raw is not None else None

    active_filter: Optional[set] = None
    if track_filter:
        active_filter = {t.strip() for t in track_filter if t.strip() and t.strip().upper() != "ALL"}
        if not active_filter:
            active_filter = None

    tracks: Dict[str, Any] = {}

    if not spec:
        # Legacy fallback
        track_names = get_enabled_track_names(strategy_cfg)
        for t_name in track_names:
            if active_filter and t_name not in active_filter:
                continue
            p = dict(track_params_dict.get(t_name, {}))
            p.setdefault("brokerage_per_order", eff_brokerage)
            p.setdefault("sell_premium_charge_pct", eff_sell_pct)
            p.setdefault("gst_pct", eff_gst_pct)
            p.setdefault("option_scaling_cfg", eff_option_scaling)
            if ctx_capital is not None:
                p["capital"] = ctx_capital
            tracks[t_name] = _instantiate_base_track(
                base_type=t_name,
                track_name=t_name,
                context=context,
                track_params=p,
                entry_freeze_time=eff_freeze,
                eod_squareoff_time=eff_squareoff,
            )
        return tracks

    for entry in spec:
        if not isinstance(entry, dict):
            continue

        t_type = entry.get("type", "base").lower()
        t_name = entry.get("name")
        if not t_name:
            continue

        if t_type == "base":
            modes = entry.get("modes", [])
            base_params = dict(track_params_dict.get(t_name, {}))
            base_params.setdefault("brokerage_per_order", eff_brokerage)
            base_params.setdefault("sell_premium_charge_pct", eff_sell_pct)
            base_params.setdefault("gst_pct", eff_gst_pct)
            base_params.setdefault("option_scaling_cfg", eff_option_scaling)
            if "capital" in entry and entry["capital"] is not None:
                base_params["capital"] = float(entry["capital"])
            elif ctx_capital is not None:
                base_params["capital"] = ctx_capital
            # If the exact base name was explicitly requested in filter (e.g. track_filter=["fast_momentum"])
            if active_filter and t_name in active_filter:
                tracks[t_name] = _instantiate_base_track(
                    base_type=t_name,
                    track_name=t_name,
                    context=context,
                    preferred_mode="ATM",
                    track_params=base_params,
                    entry_freeze_time=eff_freeze,
                    eod_squareoff_time=eff_squareoff,
                )
            if modes:
                for m in modes:
                    full_name = f"{t_name}_{m}"
                    if active_filter and full_name not in active_filter:
                        continue
                    tracks[full_name] = _instantiate_base_track(
                        base_type=t_name,
                        track_name=full_name,
                        context=context,
                        preferred_mode=m,
                        track_params=base_params,
                        entry_freeze_time=eff_freeze,
                        eod_squareoff_time=eff_squareoff,
                    )
            elif not (active_filter and t_name in active_filter):
                if not active_filter or t_name in active_filter:
                    tracks[t_name] = _instantiate_base_track(
                        base_type=t_name,
                        track_name=t_name,
                        context=context,
                        track_params=base_params,
                        entry_freeze_time=eff_freeze,
                        eod_squareoff_time=eff_squareoff,
                    )

        elif t_type == "composite":
            if active_filter and t_name not in active_filter:
                # Also check if user directly asked for any of its sub-tracks
                sub_pairs = _parse_composition(entry.get("composition", []))
                for sub_base, sub_m in sub_pairs:
                    sub_key = f"{sub_base}_{sub_m}"
                    if sub_key in active_filter:
                        p = dict(track_params_dict.get(sub_base, {}))
                        p.setdefault("brokerage_per_order", eff_brokerage)
                        p.setdefault("sell_premium_charge_pct", eff_sell_pct)
                        p.setdefault("gst_pct", eff_gst_pct)
                        p.setdefault("option_scaling_cfg", eff_option_scaling)
                        if ctx_capital is not None:
                            p["capital"] = ctx_capital
                        tracks[sub_key] = _instantiate_base_track(
                            base_type=sub_base,
                            track_name=sub_key,
                            context=context,
                            preferred_mode=sub_m,
                            track_params=p,
                            entry_freeze_time=eff_freeze,
                            eod_squareoff_time=eff_squareoff,
                        )
                continue

            shared_pool = bool(entry.get("shared_pool", True))
            comp_spec = entry.get("composition", [])
            sub_pairs = _parse_composition(comp_spec)

            sub_instances: List[BaseTrack] = []
            for sub_base, sub_m in sub_pairs:
                sub_track_name = f"{sub_base}_{sub_m}"
                p = track_params_dict.get(sub_base, {})
                sub_inst = _instantiate_base_track(
                    base_type=sub_base,
                    track_name=sub_track_name,
                    context=context,
                    preferred_mode=sub_m,
                    parent_track=t_name,
                    track_params={
                        **p,
                        "brokerage_per_order": p.get("brokerage_per_order", eff_brokerage),
                        "sell_premium_charge_pct": p.get("sell_premium_charge_pct", eff_sell_pct),
                        "gst_pct": p.get("gst_pct", eff_gst_pct),
                        "option_scaling_cfg": p.get("option_scaling_cfg", eff_option_scaling),
                    },
                    entry_freeze_time=eff_freeze,
                    eod_squareoff_time=eff_squareoff,
                )
                sub_instances.append(sub_inst)

            comp_params = track_params_dict.get("composite", {})
            total_cap = 250000.0
            for cap_cand in (
                entry.get("capital"),
                ctx_capital,
                comp_params.get("capital"),
            ):
                if cap_cand is not None:
                    total_cap = float(cap_cand)
                    break

            composite_inst = CompositeTrack(
                context=context,
                track_name=t_name,
                sub_tracks=sub_instances,
                shared_pool=shared_pool,
                total_capital=total_cap,
            )
            tracks[t_name] = composite_inst

    # Allow explicit track_filter requests for retired/experimental registered tracks (e.g. fixed_target_ATM)
    if active_filter:
        for req_name in sorted(active_filter):
            if req_name in tracks:
                continue
            cand_base = req_name
            cand_mode: Optional[str] = None
            for suffix in ("ITM2", "ITM1", "OTM2", "OTM1", "ITM", "ATM", "OTM"):
                if req_name.endswith(f"_{suffix}"):
                    cand_base = req_name[: -(len(suffix) + 1)]
                    cand_mode = suffix
                    break
            if cand_base in TRACK_CLASS_MAP and cand_base != "composite":
                p = dict(track_params_dict.get(cand_base, {}))
                p.setdefault("brokerage_per_order", eff_brokerage)
                p.setdefault("sell_premium_charge_pct", eff_sell_pct)
                p.setdefault("gst_pct", eff_gst_pct)
                p.setdefault("option_scaling_cfg", eff_option_scaling)
                if ctx_capital is not None:
                    p["capital"] = ctx_capital
                tracks[req_name] = _instantiate_base_track(
                    base_type=cand_base,
                    track_name=req_name,
                    context=context,
                    preferred_mode=cand_mode,
                    track_params=p,
                    entry_freeze_time=eff_freeze,
                    eod_squareoff_time=eff_squareoff,
                )

    return tracks


# Public aliases for external web/cache callers (F8-03)
get_momentum_config = _get_momentum_config
get_enabled_tracks_spec = _get_enabled_tracks_spec
parse_composition = _parse_composition
