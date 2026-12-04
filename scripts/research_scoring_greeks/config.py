"""Configuration constants and experiment definitions for Scoring Audit & Greeks Research."""
import os
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

SPOT_DATES: List[str] = [
    "2026-11-09",
    "2026-11-11",
    "2026-11-12",
    "2026-11-13",
    "2026-11-16",
    "2026-11-17",
    "2026-11-18",
    "2026-11-19",
    "2026-11-20",
    "2026-11-23",
    "2026-11-25",
    "2026-11-26",
    "2026-11-27",
    "2026-11-30",
    "2026-12-01",
    "2026-12-02",
]

PRE_EXPIRY_DATES: List[str] = [
    "2026-11-16",
    "2026-11-17",
    "2026-11-18",
    "2026-11-19",
    "2026-11-20",
    "2026-11-23",
]

POST_EXPIRY_DATES: List[str] = [
    "2026-11-25",
    "2026-11-26",
    "2026-11-27",
    "2026-11-30",
    "2026-12-01",
    "2026-12-02",
]

OPTION_DATES: List[str] = PRE_EXPIRY_DATES + POST_EXPIRY_DATES

GREEKS_DATES: List[str] = [
    "2026-11-30",
    "2026-12-01",
    "2026-12-02",
]

DATA_OUT_DIR = os.path.join(ROOT_DIR, "data", "experiments", "scoring_alpha_research")
BUNDLES_DIR = os.path.join(DATA_OUT_DIR, "bundles")
OPT_CACHE_DIR = os.path.join(DATA_OUT_DIR, "opt_cache")
RUNS_DIR = os.path.join(DATA_OUT_DIR, "runs")
DOCS_REPORT_DIR = os.path.join(ROOT_DIR, "docs", "live", "scoring_alpha_research")

for _d in (DATA_OUT_DIR, BUNDLES_DIR, OPT_CACHE_DIR, RUNS_DIR, DOCS_REPORT_DIR):
    os.makedirs(_d, exist_ok=True)


@dataclass(frozen=True)
class ScoringVariantSpec:
    exp_id: str
    family: str
    scoring_mode: str         # e10 | h0 | flag_early | tandem_prod | vwap_align | avwap_flag | effort_res | data_tuned
    elapsed_min_sec: float
    flag_buf_pct: float
    pure_3bar_exp: float
    min_clv: float
    min_rvol: float
    min_rov_mult: float
    atr_spread_gate: bool
    max_per_symbol: Optional[int]
    max_spread_pct: float = 0.03
    opt_scale: bool = True
    early_fp_cutoff_sec: float = 0.0  # Optional empirical early invalidation timeout
    description: str = ""

    @property
    def stream_key(self) -> str:
        """Underlying signal stream identity (shared between RAW and GATED post-filter pairs)."""
        return (
            f"{self.scoring_mode}_el{int(self.elapsed_min_sec)}_fb{int(round(self.flag_buf_pct*100))}"
            f"_p3{int(round(self.pure_3bar_exp*10000))}_clv{int(round(self.min_clv*100))}"
        )


def get_part1_experiments(data_tuned_params: Optional[Dict] = None) -> List[ScoringVariantSpec]:
    """Return all 13 Stage 1B scoring configurations (P1_BASE_E10 + P1_BASE_H0 + 11 experimental variants)."""
    dt = data_tuned_params or {}
    dt_elapsed = float(dt.get("elapsed_min_sec", 15.0))
    dt_flag_buf = float(dt.get("flag_buf_pct", 0.25))
    dt_pure_3bar = float(dt.get("pure_3bar_exp", 0.0045))
    dt_min_clv = float(dt.get("min_clv", 0.70))
    dt_min_rvol = float(dt.get("min_rvol", 2.0))
    dt_min_rov = float(dt.get("min_rov_mult", 1.75))
    dt_fp_cutoff = float(dt.get("early_fp_cutoff_sec", 0.0))

    return [
        ScoringVariantSpec(
            exp_id="P1_BASE_E10",
            family="Control",
            scoring_mode="e10",
            elapsed_min_sec=15.0,
            flag_buf_pct=0.25,
            pure_3bar_exp=0.0045,
            min_clv=0.75,
            min_rvol=2.0,
            min_rov_mult=2.0,
            atr_spread_gate=True,
            max_per_symbol=3,
            opt_scale=True,
            description="Production ScoringEngine 3.1 (E10_W3_CAP3)",
        ),
        ScoringVariantSpec(
            exp_id="P1_BASE_H0",
            family="Control",
            scoring_mode="h0",
            elapsed_min_sec=0.0,
            flag_buf_pct=0.0,
            pure_3bar_exp=0.0,
            min_clv=0.75,
            min_rvol=2.0,
            min_rov_mult=2.0,
            atr_spread_gate=False,
            max_per_symbol=None,
            opt_scale=False,
            description="Unfiltered H0_BASELINE control (raw OLS, 0s, no Cap3/ATR-spread gate)",
        ),
        ScoringVariantSpec(
            exp_id="P1_FLAG_EARLY_RAW",
            family="Timing",
            scoring_mode="flag_early",
            elapsed_min_sec=5.0,
            flag_buf_pct=0.25,
            pure_3bar_exp=0.0045,
            min_clv=0.55,
            min_rvol=1.75,
            min_rov_mult=1.5,
            atr_spread_gate=False,
            max_per_symbol=None,
            opt_scale=True,
            description="Earlier Flag breakout (5s, CLV>=0.55, RoV>=1.5x, Flag25; Pure unchanged), NoGate",
        ),
        ScoringVariantSpec(
            exp_id="P1_FLAG_EARLY_GATED",
            family="Timing",
            scoring_mode="flag_early",
            elapsed_min_sec=5.0,
            flag_buf_pct=0.25,
            pure_3bar_exp=0.0045,
            min_clv=0.55,
            min_rvol=1.75,
            min_rov_mult=1.5,
            atr_spread_gate=True,
            max_per_symbol=3,
            opt_scale=True,
            description="Earlier Flag breakout + ATR/Spread 2.0x + Cap3",
        ),
        ScoringVariantSpec(
            exp_id="P1_TANDEM_PROD_RAW",
            family="Vol x Price",
            scoring_mode="tandem_prod",
            elapsed_min_sec=10.0,
            flag_buf_pct=0.25,
            pure_3bar_exp=0.0025,
            min_clv=0.50,
            min_rvol=1.25,
            min_rov_mult=1.1,
            atr_spread_gate=False,
            max_per_symbol=None,
            opt_scale=True,
            description="Continuous Volume x Price Impulse Score replacing rigid gates, NoGate",
        ),
        ScoringVariantSpec(
            exp_id="P1_TANDEM_PROD_GATED",
            family="Vol x Price",
            scoring_mode="tandem_prod",
            elapsed_min_sec=10.0,
            flag_buf_pct=0.25,
            pure_3bar_exp=0.0025,
            min_clv=0.50,
            min_rvol=1.25,
            min_rov_mult=1.1,
            atr_spread_gate=True,
            max_per_symbol=3,
            opt_scale=True,
            description="Continuous Volume x Price Impulse Score + ATR/Spread 2.0x + Cap3",
        ),
        ScoringVariantSpec(
            exp_id="P1_VWAP_ALIGN_RAW",
            family="VWAP Tandem",
            scoring_mode="vwap_align",
            elapsed_min_sec=15.0,
            flag_buf_pct=0.25,
            pure_3bar_exp=0.0045,
            min_clv=0.65,
            min_rvol=1.5,
            min_rov_mult=1.5,
            atr_spread_gate=False,
            max_per_symbol=None,
            opt_scale=True,
            description="Breakout aligned with rising/falling causal intraday VWAP (z-band 0.15..3.5 ATR), NoGate",
        ),
        ScoringVariantSpec(
            exp_id="P1_VWAP_ALIGN_GATED",
            family="VWAP Tandem",
            scoring_mode="vwap_align",
            elapsed_min_sec=15.0,
            flag_buf_pct=0.25,
            pure_3bar_exp=0.0045,
            min_clv=0.65,
            min_rvol=1.5,
            min_rov_mult=1.5,
            atr_spread_gate=True,
            max_per_symbol=3,
            opt_scale=True,
            description="Causal Intraday VWAP Alignment + ATR/Spread 2.0x + Cap3",
        ),
        ScoringVariantSpec(
            exp_id="P1_AVWAP_FLAG_RAW",
            family="Anchored VWAP",
            scoring_mode="avwap_flag",
            elapsed_min_sec=10.0,
            flag_buf_pct=0.35,
            pure_3bar_exp=0.0035,
            min_clv=0.65,
            min_rvol=1.5,
            min_rov_mult=1.5,
            atr_spread_gate=False,
            max_per_symbol=None,
            opt_scale=True,
            description="Pole-Anchored AVWAP Flag boundary + 3-bar AVWAP Pure trigger, NoGate",
        ),
        ScoringVariantSpec(
            exp_id="P1_AVWAP_FLAG_GATED",
            family="Anchored VWAP",
            scoring_mode="avwap_flag",
            elapsed_min_sec=10.0,
            flag_buf_pct=0.35,
            pure_3bar_exp=0.0035,
            min_clv=0.65,
            min_rvol=1.5,
            min_rov_mult=1.5,
            atr_spread_gate=True,
            max_per_symbol=3,
            opt_scale=True,
            description="Pole-Anchored AVWAP Flag + 3-bar AVWAP Pure + ATR/Spread 2.0x + Cap3",
        ),
        ScoringVariantSpec(
            exp_id="P1_EFFORT_RES_RAW",
            family="Vol Flow",
            scoring_mode="effort_res",
            elapsed_min_sec=15.0,
            flag_buf_pct=0.25,
            pure_3bar_exp=0.0040,
            min_clv=0.55,
            min_rvol=1.5,
            min_rov_mult=1.5,
            atr_spread_gate=False,
            max_per_symbol=None,
            opt_scale=True,
            description="Signed tick-volume flow imbalance + effort-adjusted displacement, NoGate",
        ),
        ScoringVariantSpec(
            exp_id="P1_EFFORT_RES_GATED",
            family="Vol Flow",
            scoring_mode="effort_res",
            elapsed_min_sec=15.0,
            flag_buf_pct=0.25,
            pure_3bar_exp=0.0040,
            min_clv=0.55,
            min_rvol=1.5,
            min_rov_mult=1.5,
            atr_spread_gate=True,
            max_per_symbol=3,
            opt_scale=True,
            description="Signed tick-volume flow + effort displacement + ATR/Spread 2.0x + Cap3",
        ),
        ScoringVariantSpec(
            exp_id="P1_DATA_TUNED_GATED",
            family="Data-Driven",
            scoring_mode="data_tuned",
            elapsed_min_sec=dt_elapsed,
            flag_buf_pct=dt_flag_buf,
            pure_3bar_exp=dt_pure_3bar,
            min_clv=dt_min_clv,
            min_rvol=dt_min_rvol,
            min_rov_mult=dt_min_rov,
            atr_spread_gate=True,
            max_per_symbol=3,
            opt_scale=True,
            early_fp_cutoff_sec=dt_fp_cutoff,
            description="Stage 1A empirically tuned thresholds + early FP time-stop + Cap3",
        ),
    ]
