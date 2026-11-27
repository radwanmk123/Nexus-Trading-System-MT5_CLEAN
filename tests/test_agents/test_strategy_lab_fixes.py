"""Focused regressions for the Strategy Research Lab fixes."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pytest

from services.nexus_agents.research.evaluator import StrategyEvaluator
from services.nexus_agents.research.registry import (
    StrategyRecord,
    normalize_description,
    normalize_name,
    strategy_fingerprint,
)
from shared.asset_specs import get_asset_spec

# Import the backtester module directly: services.nexus_ml.traders.__init__
# eagerly imports torch/transformers/RL trainers and makes focused tests hang.
_ROOT = Path(__file__).resolve().parents[2]
_SPEC = importlib.util.spec_from_file_location(
    "sltp_backtester_direct",
    _ROOT / "services" / "nexus_ml" / "traders" / "sl_tp_backtester.py",
)
assert _SPEC is not None and _SPEC.loader is not None
_sltp = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = _sltp
_SPEC.loader.exec_module(_sltp)
SLTPBacktester = _sltp.SLTPBacktester


def _record(**overrides) -> StrategyRecord:
    values = dict(
        id="S-test",
        name="Mean Reversion with Volume Confluence (opt M5) (opt M15) (opt",
        short_name="MRVC",
        type="Mean Reversion",
        description="[RANGING optimised] [RANGING optimised] Base logic.",
        pairs=["XAUUSD"],
        timeframes=["H1", "M15"],
        entry_logic="RSI(14) < 30 and volume > 1.3x avg",
        exit_logic="TP 1.8 ATR, SL 0.75 ATR",
    )
    values.update(overrides)
    return StrategyRecord(**values)


def test_normalization_removes_accumulated_variant_tags():
    rec = _record()
    assert normalize_name(rec.name) == "Mean Reversion with Volume Confluence"
    assert normalize_description(rec.description) == "Base logic."


def test_fingerprint_stable_across_timeframe_variants():
    base = _record(name="Mean Reversion with Volume Confluence", description="Base logic.", timeframes=["M15"])
    variant = _record(
        name="Mean Reversion with Volume Confluence (opt M5) (opt M15)",
        description="[RANGING optimised] Base logic.",
        timeframes=["M5", "M15"],
    )
    assert strategy_fingerprint(base) == strategy_fingerprint(variant)


def test_fingerprint_separates_different_strategy_ideas():
    a = _record(name="Strategy A", entry_logic="RSI < 30")
    b = _record(name="Strategy A", entry_logic="EMA cross")
    assert strategy_fingerprint(a) != strategy_fingerprint(b)


def test_evaluator_uses_record_primary_timeframe():
    evaluator = StrategyEvaluator()
    assert evaluator._pick_timeframe(_record(timeframes=["H1", "M15"])) == "H1"
    assert evaluator._pick_timeframe(_record(timeframes=[])) == "M5"


def test_sltp_sizing_uses_symbol_pip_value_not_generic_forex_contract():
    spec = get_asset_spec("XAUUSD")
    bt = SLTPBacktester(pip_value=spec.pip_size, symbol="XAUUSD", risk_per_trade=0.01)

    # $100 risk / (10 pips × $1/pip/lot) = 10 lots -> capped at 5.
    # The old 100_000-units formula produced the 0.01-lot floor instead.
    assert bt._position_size(10_000.0, 10.0, 1.0) == pytest.approx(5.0)
    assert bt._pnl_usd(20.0, 0.5) == pytest.approx(
        (20.0 - bt.spread_pips) * spec.pip_value_per_lot * 0.5,
    )


def test_sltp_trade_pnl_usd_matches_pip_pnl_and_spread():
    spec = get_asset_spec("XAUUSD")
    pip = spec.pip_size
    n = 8
    ohlcv = np.full((n, 5), 1000.0, dtype=float)
    ohlcv[1, 1] = 1002.0  # TP (1000 + 20 pips = 1000.20) is hit on bar 1
    ohlcv[1, 3] = 1001.0

    signals = np.zeros(n, dtype=int)
    signals[0] = 1
    confidences = np.full(n, 0.6)

    bt = SLTPBacktester(
        spread_pips=1.5,
        pip_value=pip,
        symbol="XAUUSD",
        risk_per_trade=0.01,
        max_hold_bars=12,
    )
    result = bt.backtest(signals, np.full(n, 10.0), np.full(n, 20.0), ohlcv, confidences)

    assert result.total_trades == 1
    trade = result.trade_log[0]
    assert trade["exit_reason"] == "tp"
    assert trade["pnl_pips"] == pytest.approx(20.0)
    size = bt._position_size(10_000.0, 10.0, 0.6)
    assert trade["pnl_usd"] == pytest.approx(
        (20.0 - 1.5) * spec.pip_value_per_lot * size,
    )
    assert result.total_return == pytest.approx(trade["pnl_usd"] / 10_000.0)
