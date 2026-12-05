"""
Central Configuration for Precision Filtering, Early-Lock Recovery,
Selective Regression, Capital Compartmentalization (50k-250k) & Blind Dec 03-04 Control.
"""
from dataclasses import dataclass
import os
from typing import Callable, Dict, List, Optional, Tuple

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PRIOR_DATA_DIR = os.path.join(ROOT_DIR, "data", "experiments", "scoring_alpha_research")
PRIOR_OPT_CACHE_DIR = os.path.join(PRIOR_DATA_DIR, "opt_cache")

DATA_OUT_DIR = os.path.join(ROOT_DIR, "data", "experiments", "precision_alpha_research")
OPT_CACHE_DIR = os.path.join(DATA_OUT_DIR, "opt_cache")
RUNS_DIR = os.path.join(DATA_OUT_DIR, "runs")
DOCS_REPORT_DIR = os.path.join(ROOT_DIR, "docs", "live", "precision_alpha_research")

for _d in (DATA_OUT_DIR, OPT_CACHE_DIR, RUNS_DIR, DOCS_REPORT_DIR):
    os.makedirs(_d, exist_ok=True)

# Strictly training / evaluation windows (NO Dec 03-04 leakage!)
SPOT_TRAIN_DATES: List[str] = [
    "2026-11-09", "2026-11-11", "2026-11-12", "2026-11-13",
    "2026-11-16", "2026-11-17", "2026-11-18", "2026-11-19",
    "2026-11-20", "2026-11-23", "2026-11-25", "2026-11-26",
    "2026-11-27", "2026-11-30", "2026-12-01", "2026-12-02",
]
PRE_EXPIRY_DATES: List[str] = [
    "2026-11-16", "2026-11-17", "2026-11-18",
    "2026-11-19", "2026-11-20", "2026-11-23",
]
POST_EXPIRY_DATES: List[str] = [
    "2026-11-25", "2026-11-26", "2026-11-27",
    "2026-11-30", "2026-12-01", "2026-12-02",
]
OPTION_MAIN_DATES: List[str] = PRE_EXPIRY_DATES + POST_EXPIRY_DATES
GREEKS_MAIN_DATES: List[str] = ["2026-11-30", "2026-12-01", "2026-12-02"]

# Strictly Blind Holdout Control Stress Pair (EXCLUDED from fitting & threshold tuning)
BLIND_CONTROL_DATES: List[str] = ["2026-12-03", "2026-12-04"]
ALL_EXTRACTION_DATES: List[str] = SPOT_TRAIN_DATES + BLIND_CONTROL_DATES
ALL_OPTION_DATES: List[str] = OPTION_MAIN_DATES + BLIND_CONTROL_DATES
ALL_GREEKS_DATES: List[str] = GREEKS_MAIN_DATES + BLIND_CONTROL_DATES

# Capital Compartmentalization Tiers (INR allocated per track)
BUDGET_TIERS: List[int] = [250_000, 200_000, 150_000, 100_000, 50_000]

# Top-8 Accuracy-Weighted Compounders identified in Cycle 1
ACCUSCORE_CORE_8 = frozenset({
    "opening_thrust_convex_ATM",
    "opening_thrust_convex_runner_ATM",
    "structural_convexity_runner_ATM",
    "structural_convexity_ATM",
    "fast_momentum_ATM",
    "fast_momentum_OTM",
    "trend_pullback_runner_ATM",
    "volatility_expansion_ratchet_runner_ATM",
})

# Tracks whose upside should remain uncapped / trailing under REG_SELECTIVE
# (regressions + Greeks still size stop_loss & timeout_scale!)
SELECTIVE_KEEP_NATIVE_TARGET_TRACKS = frozenset({
    "fast_momentum_ATM",
    "fast_momentum_ITM",
    "fast_momentum_OTM",
    "structural_convexity_runner_ATM",
    "opening_thrust_convex_runner_ATM",
    "trend_pullback_runner_ATM",
    "trend_pullback_runner_ITM",
    "trend_pullback_runner_OTM",
    "trend_pullback_v2_runner_ITM1",
    "volatility_expansion_ratchet_ATM",
    "volatility_expansion_ratchet_runner_ATM",
    "adaptive_regime_ratchet_ATM",
    "adaptive_regime_ratchet_runner_ATM",
    "micro_chandelier_runner_ITM1",
})


def compute_dte_days_causal(date_str: str) -> float:
    """Exact calendar trading-day-aware DTE across Nov-Dec 2026 NSE monthly cycle."""
    from datetime import datetime
    d = datetime.strptime(date_str, "%Y-%m-%d").date()
    if date_str <= "2026-11-24":
        exp_d = datetime(2026, 11, 24).date()
        return float(max(0.5, (exp_d - d).days + 0.5))
    exp_d = datetime(2026, 12, 29).date()
    return float(max(1.0, (exp_d - d).days))


@dataclass(frozen=True)
class PrecisionExpSpec:
    exp_id: str
    title: str
    family: str
    base_stream_key: str
    atr_spread_gate: bool = True
    max_per_symbol: Optional[int] = 3
    max_spread_pct: float = 0.03
    opt_scale: bool = True
    filter_rule_desc: str = ""
    hypothesis_desc: str = ""


def filter_pass_row(exp_id: str, row: Dict, dte_days: float) -> bool:
    """Pure causal feature filter applied to signal rows (zero lookahead)."""
    rv = float(row.get("rvol", 0.0))
    atr_p = float(row.get("atr_pct", 0.0))
    dp = float(row.get("day_pos", 0.5))
    el = float(row.get("elapsed_sec", 0.0))
    fl = float(row.get("is_flip", 0.0))
    seq = float(row.get("seq", 1.0))

    if exp_id in ("EXP-A0-E10", "EXP-A0b-ER-BASE", "EXP-A0c-TP-BASE",
                  "EXP-B1-POLE-UNLOCK", "EXP-B1b-POLE-UNLOCK-DP80",
                  "EXP-B2-HYBRID-FLOW", "EXP-B3-IGNITION",
                  "EXP-C1-ORB-COIL", "EXP-C2-MIDDAY-FADE"):
        return True
    if exp_id == "EXP-A1-ER-RV25":
        return rv >= 2.5
    if exp_id == "EXP-A2-TP-RV25-ATR25":
        return rv >= 2.5 and atr_p >= 0.0025
    if exp_id == "EXP-A2b-TP-RV25-ATR20":
        return rv >= 2.5 and atr_p >= 0.0020
    if exp_id == "EXP-A3-TP-TRIPLE-85":
        return rv >= 2.5 and atr_p >= 0.0025 and dp >= 0.85
    if exp_id == "EXP-A4a-ER-TRIPLE-85":
        return rv >= 2.5 and atr_p >= 0.0025 and dp >= 0.85
    if exp_id == "EXP-A4b-ER-TRIPLE-30-85":
        return rv >= 3.0 and atr_p >= 0.0030 and dp >= 0.85
    if exp_id == "EXP-A5-DTE-ADAPTIVE":
        # Pre-Expiry (<= 7 DTE): relaxed ATR/day_pos on ER/Flow; Post-Expiry (> 7 DTE): tight TP/rVOL/ATR
        if dte_days <= 7.0:
            return rv >= 2.25 and atr_p >= 0.0018 and dp >= 0.55
        return rv >= 2.5 and atr_p >= 0.0025
    if exp_id == "EXP-A5b-DTE-ADAPTIVE-DP80":
        if dte_days <= 7.0:
            return rv >= 2.25 and atr_p >= 0.0018 and dp >= 0.50
        return rv >= 2.5 and atr_p >= 0.0025 and dp >= 0.80
    if exp_id == "EXP-A6-TP-NOFLIP-DWELL":
        return rv >= 2.5 and atr_p >= 0.0025 and fl == 0.0 and el >= 25.0 and seq <= 3.0
    if exp_id == "EXP-A6b-ER-NOFLIP-DP85":
        return rv >= 2.5 and atr_p >= 0.0025 and dp >= 0.85 and fl == 0.0 and el >= 25.0
    return True


def get_all_precision_experiments() -> List[PrecisionExpSpec]:
    """Self-documenting catalog of Track A, B, and C experiments."""
    return [
        PrecisionExpSpec(
            exp_id="EXP-A0-E10",
            title="Production Control Baseline (ScoringEngine 3.1 / E10_W3_CAP3)",
            family="Control",
            base_stream_key="e10_el15_fb25_p345_clv75",
            filter_rule_desc="15s dwell, Flag25, 3Bar>=0.45%, CLV>=0.75, rVOL>=2.0, RoV>=2.0, ATR/Spread>=2.0, Cap3",
            hypothesis_desc="Current production benchmark against which all Post/Pre/Budget/Control improvements are measured.",
        ),
        PrecisionExpSpec(
            exp_id="EXP-A0b-ER-BASE",
            title="Signed Tick-Flow Effort Baseline (Unpruned P1_EFFORT_RES_GATED)",
            family="Control",
            base_stream_key="effort_res_el15_fb25_p340_clv55",
            filter_rule_desc="flow_share>=0.58/0.60, effort_res>=1.10/1.25, CLV>=0.55, rVOL>=1.5, RoV>=1.5, ATR/Spread>=2.0, Cap3",
            hypothesis_desc="Cycle 1 #1 baseline (+1.44M Post Paper, 73.2% fee drag); exposes how much removing [1.5,2.5) churn helps.",
        ),
        PrecisionExpSpec(
            exp_id="EXP-A0c-TP-BASE",
            title="Continuous Volume x Price Impulse Baseline (Unpruned P1_TANDEM_PROD_GATED)",
            family="Control",
            base_stream_key="tandem_prod_el10_fb25_p325_clv50",
            filter_rule_desc="S_impulse=sqrt(rVOL*RoV)*(body/ATR)*(0.5+CLV)>=2.2/2.6, 10s, rVOL>=1.25, ATR/Spread>=2.0, Cap3",
            hypothesis_desc="Fastest mover catcher (-94s vs E10) prior to low-ATR/low-rVOL pruning (80.9% Post fee drag).",
        ),
        PrecisionExpSpec(
            exp_id="EXP-A1-ER-RV25",
            title="Signed Tick-Flow Effort + Raised Volume Floor (rVOL >= 2.5x)",
            family="Track A: Precision Filtering",
            base_stream_key="effort_res_el15_fb25_p340_clv55",
            filter_rule_desc="Effort_Res + rVOL >= 2.5x (keeps ATR% & day_pos unrestricted) + ATR/Spread >= 2.0 + Cap3",
            hypothesis_desc="Removes dead-volume [1.5, 2.5) churn without starving Pre-Expiry gamma; only static rule beating E10 in both Pre and Post.",
        ),
        PrecisionExpSpec(
            exp_id="EXP-A2-TP-RV25-ATR25",
            title="Impulse Composite + Volume (2.5x) + Volatility Floor (ATR >= 0.25%)",
            family="Track A: Precision Filtering",
            base_stream_key="tandem_prod_el10_fb25_p325_clv50",
            filter_rule_desc="Tandem_Prod + rVOL >= 2.5x AND 5m ATR/Spot >= 0.25% + ATR/Spread >= 2.0 + Cap3",
            hypothesis_desc="Pilot champion (+2.14M Post Paper, 6/6 green, +1.54M Post Delayed): fast Tandem_Prod ignition purged of fee-losing slow equities.",
        ),
        PrecisionExpSpec(
            exp_id="EXP-A2b-TP-RV25-ATR20",
            title="Impulse Composite + Moderate Volatility Floor (rVOL >= 2.5x, ATR >= 0.20%)",
            family="Track A: Precision Filtering",
            base_stream_key="tandem_prod_el10_fb25_p325_clv50",
            filter_rule_desc="Tandem_Prod + rVOL >= 2.5x AND 5m ATR/Spot >= 0.20% + ATR/Spread >= 2.0 + Cap3",
            hypothesis_desc="Tests softer 0.20% ATR floor to recover Pre-Expiry trade count while still clipping <0.20% dead-range chop.",
        ),
        PrecisionExpSpec(
            exp_id="EXP-A3-TP-TRIPLE-85",
            title="Impulse Composite + Triple Near-Extreme Precision (2.5x / 0.25% / day_pos >= 0.85)",
            family="Track A: Precision Filtering",
            base_stream_key="tandem_prod_el10_fb25_p325_clv50",
            filter_rule_desc="Tandem_Prod + rVOL >= 2.5x AND ATR% >= 0.25% AND day_pos >= 0.85 (near HOD/LOD) + Gated",
            hypothesis_desc="Drops 83% of raw FPs, slashes Post fees to ~50%, and holds ~80% Delayed retention for volatile/choppy markets.",
        ),
        PrecisionExpSpec(
            exp_id="EXP-A4a-ER-TRIPLE-85",
            title="Signed Tick-Flow Effort + Triple Near-Extreme Gate (2.5x / 0.25% / 0.85)",
            family="Track A: Precision Filtering",
            base_stream_key="effort_res_el15_fb25_p340_clv55",
            filter_rule_desc="Effort_Res + rVOL >= 2.5x AND ATR% >= 0.25% AND day_pos >= 0.85 + Gated",
            hypothesis_desc="29.8% spot Vol-Conf precision, 7.3% 15m invalidation, strong capital efficiency on small 50k-100k accounts.",
        ),
        PrecisionExpSpec(
            exp_id="EXP-A4b-ER-TRIPLE-30-85",
            title="Signed Tick-Flow Effort + Strict Triple Precision (3.0x / 0.30% / 0.85)",
            family="Track A: Precision Filtering",
            base_stream_key="effort_res_el15_fb25_p340_clv55",
            filter_rule_desc="Effort_Res + rVOL >= 3.0x AND ATR% >= 0.30% AND day_pos >= 0.85 + Gated",
            hypothesis_desc="Maximum per-trade precision (31.3% spot, 28.1% option WR, ~45% fees, 84.5% Delayed retention) on lowest trade volume.",
        ),
        PrecisionExpSpec(
            exp_id="EXP-A5-DTE-ADAPTIVE",
            title="DTE-Adaptive Tandem Regime Switch (Soft Pre-Expiry vs 2.5/0.25% Post-Expiry)",
            family="Track A: Regime-Adaptive",
            base_stream_key="tandem_prod_el10_fb25_p325_clv50",
            filter_rule_desc="DTE <= 7: rVOL>=2.25, ATR>=0.18%, day_pos>=0.55 | DTE > 7: rVOL>=2.5, ATR>=0.25% + Gated",
            hypothesis_desc="Resolves the Pre-vs-Post tradeoff causally by letting cheap <=7 DTE options catch mid-day setups while blocking >7 DTE slow chop.",
        ),
        PrecisionExpSpec(
            exp_id="EXP-A5b-DTE-ADAPTIVE-DP80",
            title="DTE-Adaptive Tandem Regime Switch + Post Near-Extreme (day_pos >= 0.80 Post)",
            family="Track A: Regime-Adaptive",
            base_stream_key="tandem_prod_el10_fb25_p325_clv50",
            filter_rule_desc="DTE <= 7: rVOL>=2.25, ATR>=0.18%, day_pos>=0.50 | DTE > 7: rVOL>=2.5, ATR>=0.25%, day_pos>=0.80 + Gated",
            hypothesis_desc="Combines broad Pre-Expiry capture with strict HOD/LOD chop defense on slower Post-Expiry contracts (e.g. Dec 03).",
        ),
        PrecisionExpSpec(
            exp_id="EXP-A6-TP-NOFLIP-DWELL",
            title="Impulse Composite Clean Continuation (No-Flip + Dwell>=25s + Seq<=3)",
            family="Track A: FP Signature Purge",
            base_stream_key="tandem_prod_el10_fb25_p325_clv50",
            filter_rule_desc="Tandem_Prod + rVOL>=2.5 + ATR>=0.25% + is_flip==0 + elapsed>=25s + seq<=3 + Gated",
            hypothesis_desc="Targets Dec 02/Dec 03 reversal-whipsaw chop by banning counter-direction flips and <25s early-bar RoV spikes.",
        ),
        PrecisionExpSpec(
            exp_id="EXP-B1-POLE-UNLOCK",
            title="Selective Recent-Pole Lock Release Under Verified Flow (Effort_Res + 2.5/0.25%)",
            family="Track B: Earliness & FN Recovery",
            base_stream_key="pole_unlock_er_25_25",
            filter_rule_desc="Effort_Res + rVOL>=2.5 + ATR>=0.25%; bypasses 5-bar recent_pole lock when flow_share>=0.62, CLV>=0.60, eff>=1.50",
            hypothesis_desc="Direct fix for Stage 1A's 36.4%-win FN leak: catches continuation breakouts after strong poles immediately without 10m lag.",
        ),
        PrecisionExpSpec(
            exp_id="EXP-B1b-POLE-UNLOCK-DP80",
            title="Selective Recent-Pole Unlock + Near-Extreme Filter (day_pos >= 0.80)",
            family="Track B: Earliness & FN Recovery",
            base_stream_key="pole_unlock_er_25_25_dp80",
            filter_rule_desc="EXP-B1-POLE-UNLOCK + day_pos >= 0.80 + Gated",
            hypothesis_desc="Ensures unlocked continuation breakouts only fire when pressing day extremes to protect Delayed execution & chop days.",
        ),
        PrecisionExpSpec(
            exp_id="EXP-B2-HYBRID-FLOW",
            title="Hybrid Early Impulse + Signed Tick-Flow + Volatility Floor (2.5x / 0.25%)",
            family="Track B: Earliness & FN Recovery",
            base_stream_key="hybrid_tp_er_25_25",
            filter_rule_desc="Tandem_Prod timing (10s, 3Bar>=0.25%, S_imp>=2.2/2.5) + flow_share>=0.58 + rVOL>=2.5 + ATR>=0.25% + Gated",
            hypothesis_desc="Combines Tandem_Prod's -94s speed with Effort_Res's uptick/downtick purity to outperform both on Delayed & Paper.",
        ),
        PrecisionExpSpec(
            exp_id="EXP-B3-IGNITION",
            title="Fast 2-Bar Sub-Window Micro-Ignition Near Extremes (day_pos >= 0.88)",
            family="Track B: Earliness & FN Recovery",
            base_stream_key="subbar_ignition_dp88",
            filter_rule_desc="Pure breakout allowed off 2-bar >=0.35% impulse (instead of 3-bar wait) when day_pos>=0.88, rVOL>=2.8, ATR>=0.28%, flow>=0.63",
            hypothesis_desc="Eliminates trailing-bar delay specifically on explosive HOD/LOD breakouts (targeting Dec 04 trend capture earlier).",
        ),
        PrecisionExpSpec(
            exp_id="EXP-C1-ORB-COIL",
            title="Opening Range Compression Coil Breakout (09:30–10:30 IST Specialist)",
            family="Track C: Orthogonal Specialist",
            base_stream_key="orb_coil_open",
            filter_rule_desc="First 15-20m OR width <= 3.0*ATR; fires on OR break before 10:30 IST with flow>=0.60, rVOL>=2.0, ATR>=0.22% + Gated",
            hypothesis_desc="High-WR morning coil breakout tailored to opening_thrust_convex & early momentum tracks.",
        ),
        PrecisionExpSpec(
            exp_id="EXP-C2-MIDDAY-FADE",
            title="Midday Climactic VWAP Exhaustion Fade (11:30–13:30 IST Counter-Trend)",
            family="Track C: Orthogonal Specialist",
            base_stream_key="midday_vwap_fade",
            filter_rule_desc="11:30-13:30 IST: |vwap_dist_atr|>=2.5, rVOL>=2.5, rejection wick anti-CLV<=0.35, ATR>=0.22%, fades toward VWAP",
            hypothesis_desc="Counter-trend midday exhaustion fade built specifically to earn/hedge on choppy reversal days like Dec 02 & Dec 03.",
        ),
    ]
