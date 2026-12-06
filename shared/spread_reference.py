"""Reference round-trip spread per symbol — measured, not assumed.

Why this module exists (edge audit, 2026-12-06)
-----------------------------------------------
Every backtest in ``services/nexus_ml`` defaulted to ``spread_pips=1.5``.
With ``XAUUSD.pip_value = 0.01`` that is **0.015 USD/oz** per round trip.

The measured median spread from the broker tick file is **0.2486 USD/oz**
(``spread_by_minute``, 83.1M ticks over 266,287 minutes, 2026-01-28 →
2026-10-28). The backtests therefore charged ~16.6x less than the live book,
which inflates every profit factor shown by the training screens and by the
champion gate.

This module is the single source of truth for that number. It is deliberately
tiny and dependency-light so both ``nexus-ml`` and research scripts can use it.

Overrides (for sensitivity runs):
    NEXUS_BT_SPREAD_PRICE   absolute price units, e.g. 0.5 (stress test)
    NEXUS_BT_SPREAD_PIPS    absolute pips, wins over the price override
"""
from __future__ import annotations

import os

from shared.asset_specs import get_asset_spec

# Measured medians in quote-currency price units per ounce (metals).
# Source is recorded alongside every value so a report can cite it.
MEASURED_MEDIAN_SPREAD_PRICE: dict[str, float] = {
    "XAUUSD": 0.2486,
}
MEASURED_SPREAD_SOURCE: dict[str, str] = {
    "XAUUSD": (
        "median spread from spread_by_minute (83,132,xxx ticks, 266,287 minutes, "
        "2026-01-28..2026-10-28)"
    ),
}


def _normalize(symbol: str) -> str:
    return "".join(ch for ch in str(symbol).upper() if ch.isalnum())


def _lookup(symbol: str) -> str | None:
    """Match broker suffixes (``XAUUSDs``, ``XAUUSD.pro``) to the base key."""
    s = _normalize(symbol)
    for key in MEASURED_MEDIAN_SPREAD_PRICE:
        if s.startswith(key):
            return key
    return None


def reference_spread_price(symbol: str) -> float | None:
    """Measured median spread in price units, or ``None`` when unknown."""
    env = os.getenv("NEXUS_BT_SPREAD_PRICE", "").strip()
    if env:
        value = float(env)
        if value < 0:
            raise ValueError("NEXUS_BT_SPREAD_PRICE must be >= 0")
        return value
    key = _lookup(symbol)
    return MEASURED_MEDIAN_SPREAD_PRICE[key] if key else None


def reference_spread_pips(
    symbol: str,
    fallback: float = 1.5,
    unit_size: float | None = None,
) -> float:
    """Measured median spread expressed in pips of ``symbol``.

    ``unit_size`` overrides the pip size used for the conversion. Callers that
    convert P&L with a custom ``pip_value`` must pass it here so the spread and
    the P&L stay in the same unit.

    ``fallback`` is only used for symbols with no measurement; it is returned
    unchanged so callers keep their historical behaviour rather than silently
    inventing a cost.
    """
    env = os.getenv("NEXUS_BT_SPREAD_PIPS", "").strip()
    if env:
        value = float(env)
        if value < 0:
            raise ValueError("NEXUS_BT_SPREAD_PIPS must be >= 0")
        return value

    price = reference_spread_price(symbol)
    if price is None:
        return float(fallback)

    if unit_size is not None:
        pip_size = float(unit_size)
    else:
        try:
            pip_size = float(get_asset_spec(symbol).pip_size)
        except Exception:  # unknown spec → no conversion is possible
            return float(fallback)
    if pip_size <= 0:
        return float(fallback)
    return price / pip_size


def spread_source(symbol: str) -> str:
    """Human-readable provenance for the spread used in a backtest."""
    if os.getenv("NEXUS_BT_SPREAD_PIPS", "").strip():
        return "env:NEXUS_BT_SPREAD_PIPS"
    if os.getenv("NEXUS_BT_SPREAD_PRICE", "").strip():
        return "env:NEXUS_BT_SPREAD_PRICE"
    key = _lookup(symbol)
    return MEASURED_SPREAD_SOURCE.get(key, "fallback:unmeasured-symbol")
