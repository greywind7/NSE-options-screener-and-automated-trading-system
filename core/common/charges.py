"""
Canonical Brokerage, Regulatory Turnover & GST Charges Calculator.

Formula (NSE/BSE Options Buying, per round-trip trade):
    Entry Brokerage     = brokerage_per_order (default Rs 20.00)
    Exit Brokerage      = brokerage_per_order (default Rs 20.00)
    Sell Premium Charge = sell_charge_pct * (sell_price * quantity)  (default 0.23% = 0.0023)
    GST                 = gst_pct * (entry_brokerage + exit_brokerage + sell_premium_charge) (default 18% = 0.18)
    Total Charges       = ((2 * brokerage_per_order) + (sell_charge_pct * sell_price * quantity)) * (1 + gst_pct)

For open positions (entry leg executed, exit leg pending):
    Open Entry Charges  = brokerage_per_order * (1 + gst_pct)
"""
from __future__ import annotations

from typing import Any, Optional

DEFAULT_BROKERAGE_PER_ORDER = 20.0
DEFAULT_SELL_PREMIUM_CHARGE_PCT = 0.0023
DEFAULT_GST_PCT = 0.18


def calculate_entry_charges(
    brokerage_per_order: Optional[float] = None,
    gst_pct: Optional[float] = None,
) -> float:
    """Compute entry-leg charges (entry brokerage + GST) for an open position."""
    brok = DEFAULT_BROKERAGE_PER_ORDER if brokerage_per_order is None else float(brokerage_per_order)
    gst = DEFAULT_GST_PCT if gst_pct is None else float(gst_pct)
    return round(max(0.0, brok) * (1.0 + max(0.0, gst)), 2)


def calculate_round_trip_charges(
    sell_price: float = 0.0,
    quantity: int = 0,
    brokerage_per_order: Optional[float] = None,
    sell_charge_pct: Optional[float] = None,
    gst_pct: Optional[float] = None,
) -> float:
    """Compute full round-trip charges: (2 * brok + 0.23% * sell_value) * (1 + 18% GST)."""
    brok = DEFAULT_BROKERAGE_PER_ORDER if brokerage_per_order is None else float(brokerage_per_order)
    s_pct = DEFAULT_SELL_PREMIUM_CHARGE_PCT if sell_charge_pct is None else float(sell_charge_pct)
    gst = DEFAULT_GST_PCT if gst_pct is None else float(gst_pct)
    sell_value = max(0.0, float(sell_price or 0.0)) * max(0, int(quantity or 0))
    base = (2.0 * max(0.0, brok)) + (max(0.0, s_pct) * sell_value)
    return round(base * (1.0 + max(0.0, gst)), 2)


def _extract_field(trade: Any, key: str, default: Any = None) -> Any:
    if isinstance(trade, dict):
        return trade.get(key, default)
    return getattr(trade, key, default)


def _extract_metadata(trade: Any) -> dict:
    meta = _extract_field(trade, "metadata", None)
    return meta if isinstance(meta, dict) else {}


def resolve_trade_charges(
    trade: Any,
    brokerage_per_order: Optional[float] = None,
    sell_charge_pct: Optional[float] = None,
    gst_pct: Optional[float] = None,
    prefer_recorded: bool = True,
) -> float:
    """
    Resolve charges for a closed trade record (preferring recorded metadata if present,
    else computing via canonical sell-premium + GST formula).
    """
    meta = _extract_metadata(trade)
    if prefer_recorded:
        rec = meta.get("brokerage")
        if rec is None:
            rec = _extract_field(trade, "brokerage", None)
        if rec is not None:
            return round(float(rec), 2)

    raw_exit = _extract_field(trade, "exit_price", None)
    sell_p = float(raw_exit) if raw_exit is not None else float(_extract_field(trade, "current_bid", 0.0) or 0.0)
    qty = int(_extract_field(trade, "quantity", 0) or 0)
    return calculate_round_trip_charges(
        sell_price=sell_p,
        quantity=qty,
        brokerage_per_order=brokerage_per_order,
        sell_charge_pct=sell_charge_pct,
        gst_pct=gst_pct,
    )


def resolve_open_trade_charges(
    trade: Any,
    brokerage_per_order: Optional[float] = None,
    gst_pct: Optional[float] = None,
) -> float:
    """Resolve incurred entry charges for an open trade."""
    meta = _extract_metadata(trade)
    if meta.get("entry_charges") is not None:
        return round(float(meta["entry_charges"]), 2)
    return calculate_entry_charges(brokerage_per_order=brokerage_per_order, gst_pct=gst_pct)
