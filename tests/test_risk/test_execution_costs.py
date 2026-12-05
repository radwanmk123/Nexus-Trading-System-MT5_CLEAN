from __future__ import annotations

from types import SimpleNamespace

import pytest

from shared import execution_costs as costs


@pytest.fixture(autouse=True)
def xau_spec(monkeypatch):
    monkeypatch.setattr(
        costs, "get_asset_spec",
        lambda symbol: SimpleNamespace(
            symbol="XAUUSD", pip_size=0.01, pip_value_per_lot=1.0
        ),
    )


def _quote(**overrides):
    values = {
        "symbol": "XAUUSD",
        "side": "BUY",
        "price_basis": "bid",
        "entry_spread_price": 0.08,
        "exit_spread_price": 0.10,
        "entry_slippage_price": 0.02,
        "exit_slippage_price": 0.03,
        "commission_per_lot_round_trip": 7.0,
        "commission_currency": "USD",
        "pnl_currency": "USD",
        "lot_size": 0.5,
        "spread_source": "observed_ticks",
        "slippage_source": "broker_deals",
        "commission_source": "broker_deals",
    }
    values.update(overrides)
    return costs.calculate_round_trip_cost(**values)


def test_bid_buy_cost_uses_entry_spread_and_converts_commission():
    result = _quote()

    assert result.contract_version == 1
    assert result.spread_price == pytest.approx(0.08)
    assert result.commission_price == pytest.approx(0.07)
    assert result.total_round_trip_price == pytest.approx(0.20)
    assert result.total_round_trip_cash == pytest.approx(10.0)


def test_bid_sell_cost_uses_exit_spread():
    result = _quote(side="SELL")

    assert result.spread_price == pytest.approx(0.10)
    assert result.total_round_trip_price == pytest.approx(0.22)
    assert result.total_round_trip_cash == pytest.approx(11.0)


def test_mid_price_cost_uses_average_entry_exit_spread():
    result = _quote(price_basis="mid")

    assert result.spread_price == pytest.approx(0.09)
    assert result.total_round_trip_price == pytest.approx(0.21)


@pytest.mark.parametrize(
    "changes",
    [
        {"side": "HOLD"},
        {"price_basis": "last"},
        {"entry_spread_price": -0.01},
        {"entry_slippage_price": -0.01},
        {"commission_per_lot_round_trip": -1.0},
        {"lot_size": 0.0},
        {"spread_source": ""},
        {"pnl_currency": "EUR", "commission_currency": "EUR"},
        {"commission_currency": "EUR"},
    ],
)
def test_invalid_cost_inputs_fail_closed(changes):
    with pytest.raises(ValueError):
        _quote(**changes)
