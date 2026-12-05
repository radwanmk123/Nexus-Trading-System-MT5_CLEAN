"""Versioned, symbol-aware execution-cost contract.

All price distances are expressed in the symbol's quoted price units.
The contract is intentionally explicit: it has no guessed spread, slippage,
commission, lot-size, price-basis, or currency defaults.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Literal

from shared.asset_specs import get_asset_spec

COST_CONTRACT_VERSION = 1
PriceBasis = Literal["bid", "mid"]
TradeSide = Literal["BUY", "SELL"]


@dataclass(frozen=True)
class ExecutionCost:
    contract_version: int
    symbol: str
    side: TradeSide
    price_basis: PriceBasis
    entry_spread_price: float
    exit_spread_price: float
    spread_price: float
    entry_slippage_price: float
    exit_slippage_price: float
    commission_price: float
    total_round_trip_price: float
    total_round_trip_cash: float
    pnl_currency: str
    spread_source: str
    slippage_source: str
    commission_source: str

    def to_dict(self) -> dict:
        return asdict(self)


def calculate_round_trip_cost(
    *,
    symbol: str,
    side: TradeSide,
    price_basis: PriceBasis,
    entry_spread_price: float,
    exit_spread_price: float,
    entry_slippage_price: float,
    exit_slippage_price: float,
    commission_per_lot_round_trip: float,
    commission_currency: str,
    pnl_currency: str,
    lot_size: float,
    spread_source: str,
    slippage_source: str,
    commission_source: str,
) -> ExecutionCost:
    """Normalize observed spread, adverse slippage and commission.

    For MT5 bid-price candles:
      * BUY pays the entry bid/ask spread at entry.
      * SELL pays the exit bid/ask spread at exit.

    For mid-price candles, half of each observed spread is charged on its
    respective side, so the round-trip spread component is their average.

    Commission is the actual total open+close commission for one standard lot,
    denominated in the same currency as the symbol's pip-value specification.
    Currency conversion is deliberately not guessed; mismatched currencies
    must be converted upstream using a timestamp-aligned FX rate.
    """
    side_u = str(side).upper()
    basis = str(price_basis).lower()
    if side_u not in ("BUY", "SELL"):
        raise ValueError("side must be BUY or SELL")
    if basis not in ("bid", "mid"):
        raise ValueError("price_basis must be bid or mid")

    numeric = {
        "entry_spread_price": entry_spread_price,
        "exit_spread_price": exit_spread_price,
        "entry_slippage_price": entry_slippage_price,
        "exit_slippage_price": exit_slippage_price,
        "commission_per_lot_round_trip": commission_per_lot_round_trip,
        "lot_size": lot_size,
    }
    for name, value in numeric.items():
        if not math.isfinite(float(value)):
            raise ValueError(f"{name} must be finite")
    for name in (
        "entry_spread_price", "exit_spread_price",
        "entry_slippage_price", "exit_slippage_price",
        "commission_per_lot_round_trip",
    ):
        if float(numeric[name]) < 0:
            raise ValueError(f"{name} must be >= 0")
    if float(lot_size) <= 0:
        raise ValueError("lot_size must be > 0")
    if not commission_currency or not pnl_currency:
        raise ValueError("commission_currency and pnl_currency are required")
    if pnl_currency.upper() != "USD":
        raise ValueError(
            "current AssetSpec pip_value_per_lot is denominated in USD; "
            "non-USD PnL requires an explicit symbol/currency conversion spec"
        )
    if commission_currency.upper() != pnl_currency.upper():
        raise ValueError(
            "commission currency differs from PnL currency; "
            "convert commission upstream with a timestamp-aligned FX rate"
        )
    sources = {
        "spread_source": spread_source,
        "slippage_source": slippage_source,
        "commission_source": commission_source,
    }
    for name, source in sources.items():
        if not isinstance(source, str) or not source.strip():
            raise ValueError(f"{name} is required for auditability")

    spec = get_asset_spec(symbol)
    pip_size = float(spec.pip_size)
    pip_value_per_lot = float(spec.pip_value_per_lot)
    if not math.isfinite(pip_size) or pip_size <= 0:
        raise ValueError(f"invalid pip_size for {symbol}: {pip_size}")
    if not math.isfinite(pip_value_per_lot) or pip_value_per_lot <= 0:
        raise ValueError(
            f"invalid pip_value_per_lot for {symbol}: {pip_value_per_lot}"
        )

    if basis == "bid":
        # Bid OHLC: only the side that crosses the spread incurs it.
        spread_cost = (
            float(entry_spread_price) if side_u == "BUY"
            else float(exit_spread_price)
        )
    else:
        spread_cost = (
            float(entry_spread_price) + float(exit_spread_price)
        ) / 2.0

    # USD (or the validated PnL currency) value of one price unit per lot.
    cash_per_price_unit_per_lot = pip_value_per_lot / pip_size
    commission_price = (
        float(commission_per_lot_round_trip)
        / cash_per_price_unit_per_lot
    )
    entry_slippage = float(entry_slippage_price)
    exit_slippage = float(exit_slippage_price)
    total_price = (
        spread_cost + entry_slippage + exit_slippage + commission_price
    )
    total_cash = (
        total_price / pip_size * pip_value_per_lot * float(lot_size)
    )

    return ExecutionCost(
        contract_version=COST_CONTRACT_VERSION,
        symbol=spec.symbol,
        side=side_u,  # type: ignore[arg-type]
        price_basis=basis,  # type: ignore[arg-type]
        entry_spread_price=float(entry_spread_price),
        exit_spread_price=float(exit_spread_price),
        spread_price=spread_cost,
        entry_slippage_price=entry_slippage,
        exit_slippage_price=exit_slippage,
        commission_price=commission_price,
        total_round_trip_price=total_price,
        total_round_trip_cash=total_cash,
        pnl_currency=pnl_currency.upper(),
        spread_source=spread_source.strip(),
        slippage_source=slippage_source.strip(),
        commission_source=commission_source.strip(),
    )


__all__ = [
    "COST_CONTRACT_VERSION",
    "ExecutionCost",
    "calculate_round_trip_cost",
]
