"""
Shared Option Greeks, Break-Even Dynamic ATR Gate & Pre-Greeks Assumed Delta Helpers.

Used across:
  - core/rms/rms_service.py (live option-level dynamic ATR_min gating)
  - simulation/columnar_sim_engine.py (historical & live-Greeks sim parity)
"""
from datetime import datetime
import math
from typing import Optional

# First recorded market session containing live Upstox Option Greeks (delta/gamma/theta/vega/iv)
PRE_GREEKS_CUTOFF_DATE = "2026-11-30"


def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / 1.4142135623730951))


def is_pre_greeks_date(session_date: Optional[str]) -> bool:
    """Return True strictly for historical recorded dates before live Greeks capture started."""
    return bool(session_date and str(session_date).strip() < PRE_GREEKS_CUTOFF_DATE)


def compute_dte_days(date_str: str, expiry_date_str: Optional[str] = None) -> float:
    """
    Estimate calendar days to expiry for NSE monthly/weekly derivatives.

    For pre-Greeks Nov 2026 recorded sessions (<= 2026-11-24 vs Nov 25-27 rollover),
    preserves exact NSE monthly expiry dates matching historical sim validation.
    """
    d = datetime.strptime(date_str, "%Y-%m-%d").date()
    if expiry_date_str:
        exp_d = datetime.strptime(expiry_date_str, "%Y-%m-%d").date()
        return float(max(0.5, (exp_d - d).days + (0.5 if exp_d == d else 0.0)))

    if date_str <= "2026-11-24":
        exp_d = datetime(2026, 11, 24).date()
        return float(max(0.5, (exp_d - d).days + 0.5))
    if date_str <= "2026-12-29":
        exp_d = datetime(2026, 12, 29).date()
        return float(max(1.0, (exp_d - d).days))

    # Generic fallback for future dates without explicit expiry string
    return 15.0


def compute_assumed_delta(
    spot: float,
    strike: float,
    opt_type: str,
    dte_days: float,
    mid: float,
) -> float:
    """
    Causal Black-Scholes assumed abs(Delta) (strictly NO Gamma) inverted from option extrinsic value.

    MUST ONLY be called on historical pre-Greeks dates (date < PRE_GREEKS_CUTOFF_DATE).
    """
    if spot <= 0.0 or strike <= 0.0 or mid <= 0.0:
        return 0.50
    T = max(0.5 / 252.0, float(dte_days) / 365.0)
    ot = str(opt_type).upper()
    intrinsic = max(0.0, spot - strike) if ot == "CE" else max(0.0, strike - spot)
    extrinsic = max(0.05, mid - intrinsic)
    sigma = (2.506628 * extrinsic) / (spot * math.sqrt(T))
    sigma = max(0.15, min(0.85, sigma))
    vol_sqrt_t = sigma * math.sqrt(T)
    d1 = (math.log(spot / strike) + (0.065 + 0.5 * sigma * sigma) * T) / max(1e-6, vol_sqrt_t)
    delta_ce = _norm_cdf(d1)
    abs_delta = delta_ce if ot == "CE" else (1.0 - delta_ce)
    return float(max(0.10, min(0.95, abs_delta)))


def solve_dynamic_atr_min(
    spot: float,
    ask: float,
    spread_pct: float,
    delta: float,
    gamma: float = 0.0,
    theta_daily: float = 0.0,
    h_margin: float = 0.020,
    m_mult: float = 1.00,
    hold_sec: float = 600.0,
    atr_min_floor: float = 0.0010,
    atr_min_cap: float = 0.0045,
) -> float:
    """
    Solve quadratic break-even spot ATR% needed for an individual option contract to clear:
      H_eff = spread_pct + 0.0024 (statutory sell/fee wall) + h_margin + theta_hold/ask
    Formula:
      Omega*(m*ATR) + 0.5*Lambda_Gamma*(m*ATR)^2 = H_eff
    Falls back cleanly to H_eff / (m * Omega) when Gamma <= 1e-7.
    """
    abs_delta = abs(float(delta or 0.0))
    if spot <= 0.0 or ask <= 0.0 or abs_delta <= 0.05:
        return 0.0025

    omega = (spot * abs_delta) / ask
    theta_hold = abs(min(0.0, float(theta_daily or 0.0))) * (float(hold_sec) / 22500.0)
    h_eff = max(0.015, float(spread_pct) + 0.0024 + float(h_margin) + (theta_hold / ask))

    pos_gamma = max(0.0, float(gamma or 0.0))
    if pos_gamma > 1e-7:
        lambda_g = (spot * spot * pos_gamma) / ask
        disc = omega * omega + 2.0 * lambda_g * h_eff
        x = (-omega + math.sqrt(max(0.0, disc))) / max(1e-9, lambda_g)
        atr_min = x / max(0.25, float(m_mult))
    else:
        atr_min = h_eff / max(1e-9, float(m_mult) * omega)

    return float(max(float(atr_min_floor), min(float(atr_min_cap), atr_min)))
