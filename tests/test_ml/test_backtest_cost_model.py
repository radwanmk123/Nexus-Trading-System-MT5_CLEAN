"""The backtest cost model must charge the measured gold spread, not 1.5 pips.

Regression guard for the 2026-12-06 edge audit: every backtest defaulted to
``spread_pips=1.5`` (= 0.015 USD/oz on gold) while the broker tick file
measures a median of 0.2486 USD/oz — a 16.6x understatement that inflated the
profit factor shown by the training screens and the champion gate.
"""
from __future__ import annotations

import pytest

from services.nexus_ml.backtester import SimpleBacktester
from services.nexus_ml.traders.sl_tp_backtester import SLTPBacktester
from services.nexus_ml.traders.trading_mode import TradingMode, get_mode_config
from shared.spread_reference import (
    reference_spread_pips,
    reference_spread_price,
    spread_source,
)


def test_reference_spread_is_measured_not_assumed():
    assert reference_spread_price("XAUUSD") == pytest.approx(0.2486)
    # broker suffixes must resolve to the same measurement
    assert reference_spread_price("XAUUSDs") == pytest.approx(0.2486)
    assert reference_spread_price("XAUUSD.pro") == pytest.approx(0.2486)


def test_reference_spread_pips_uses_the_symbol_pip_size():
    # XAUUSD pip_size = 0.01 → 0.2486 / 0.01
    assert reference_spread_pips("XAUUSD") == pytest.approx(24.86)


def test_env_override_wins(monkeypatch):
    monkeypatch.setenv("NEXUS_BT_SPREAD_PIPS", "7.5")
    assert reference_spread_pips("XAUUSD") == pytest.approx(7.5)
    assert spread_source("XAUUSD") == "env:NEXUS_BT_SPREAD_PIPS"


def test_unmeasured_symbol_keeps_historical_fallback(monkeypatch):
    monkeypatch.delenv("NEXUS_BT_SPREAD_PIPS", raising=False)
    monkeypatch.delenv("NEXUS_BT_SPREAD_PRICE", raising=False)
    assert reference_spread_pips("EURUSD", fallback=1.5) == pytest.approx(1.5)


def test_sltp_backtester_default_charges_the_measured_spread():
    bt = SLTPBacktester(pip_value=0.01, symbol="XAUUSD")
    assert bt.spread_pips == pytest.approx(24.86)
    assert bt.spread_source != "explicit"
    # 0 pips gross → the charge is the spread alone, 1 lot = 100 oz
    net_per_lot = bt._pnl_usd(0.0, size=1.0)
    assert net_per_lot == pytest.approx(-24.86, rel=1e-6)
    assert net_per_lot / 100.0 == pytest.approx(-0.2486, rel=1e-6)


def test_explicit_spread_still_wins():
    bt = SLTPBacktester(spread_pips=1.5, pip_value=0.01, symbol="XAUUSD")
    assert bt.spread_pips == pytest.approx(1.5)
    assert bt.spread_source == "explicit"


def test_simple_backtester_default_is_price_consistent():
    bt = SimpleBacktester(symbol="XAUUSD")
    # SimpleBacktester charges spread_pips * pip_value in price units
    assert bt.spread_pips * bt.pip_value == pytest.approx(0.2486, rel=1e-9)


def test_mode_config_uses_the_measured_cost():
    cfg = get_mode_config(TradingMode.SCALPING)
    assert cfg.bt_spread_pips > 20.0, "backtest spread must not fall back to 1.5 pips"
    assert cfg.bt_spread_pips == pytest.approx(24.86)
