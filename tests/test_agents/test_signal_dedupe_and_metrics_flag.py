"""Regressions for live-signal de-duplication and capped-metrics transparency."""
from __future__ import annotations

import asyncio
import ast
import importlib.util
import sys
import types
from pathlib import Path
from typing import Any

import pytest

# Import the module directly: services.nexus_ml.traders.__init__ eagerly loads
# torch/transformers/RL trainers, which is unnecessary for these pure tests.
_ROOT = Path(__file__).resolve().parents[2]
_SPEC = importlib.util.spec_from_file_location(
    "base_trader_direct",
    _ROOT / "services" / "nexus_ml" / "traders" / "base_trader.py",
)
assert _SPEC is not None and _SPEC.loader is not None
_bt = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = _bt
_SPEC.loader.exec_module(_bt)


class _DummyTrader(_bt.BaseModelTrader):
    def train(self, X, y, **kwargs):
        return {}

    def predict(self, features, symbol=""):
        raise NotImplementedError

    def save(self, path=None):
        return None

    def load(self, path=None):
        return False


def _signal(timestamp: str, **overrides) -> _bt.TradeSignal:
    values = dict(
        model_type="dl",
        model_name="Transformer_SLTP",
        symbol="XAUUSD",
        direction="SELL",
        confidence=0.5109,
        sl_pips=463.0,
        tp_pips=934.0,
        reasoning="Transformer probs=[0.5108, ...]",
    )
    values.update(overrides)
    return _bt.TradeSignal(timestamp=timestamp, **values)


def _load_recent_signals_endpoint():
    """Execute the real endpoint body without importing the heavy ML router."""
    path = _ROOT / "services" / "nexus_ml" / "traders_api.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    node = next(
        n for n in tree.body
        if isinstance(n, ast.AsyncFunctionDef) and n.name == "recent_signals"
    )
    module = ast.Module(body=[node], type_ignores=[])
    ast.fix_missing_locations(module)
    holder: list[Any] = []
    namespace: dict[str, Any] = {
        "Any": Any,
        "HTTPException": Exception,
        "router": types.SimpleNamespace(
            get=lambda *args, **kwargs: (lambda func: func),
        ),
        "_get_trader_by_type": lambda model_type: holder[0],
        "signal_signature": _bt.signal_signature,
    }
    exec(compile(module, str(path), "exec"), namespace)
    return namespace["recent_signals"], holder


def test_signature_ignores_timestamp_but_tracks_prediction_content():
    a = _signal("2026-11-27T11:06:21+00:00").to_dict()
    b = _signal("2026-11-27T11:15:21+00:00").to_dict()
    c = _signal("2026-11-27T11:15:21+00:00", confidence=0.57).to_dict()

    assert _bt.signal_signature(a) == _bt.signal_signature(b)
    assert _bt.signal_signature(a) != _bt.signal_signature(c)


def test_record_signal_collapses_repeats_and_refreshes_timestamp():
    trader = _DummyTrader("dl", "Transformer_SLTP")
    trader.record_signal(_signal("2026-11-27T11:06:21+00:00"))
    trader.record_signal(_signal("2026-11-27T11:10:21+00:00"))
    trader.record_signal(_signal("2026-11-27T11:15:21+00:00"))
    trader.record_signal(_signal("2026-11-27T11:15:21+00:00", direction="BUY"))

    signals = trader.performance.to_dict()["recent_signals"]
    assert len(signals) == 2
    sell = next(s for s in signals if s["direction"] == "SELL")
    buy = next(s for s in signals if s["direction"] == "BUY")
    # The retained duplicate carries the newest occurrence, not the first one.
    assert sell["timestamp"] == "2026-11-27T11:15:21+00:00"
    assert buy["timestamp"] == "2026-11-27T11:15:21+00:00"


def test_recent_signals_endpoint_dedupes_by_content_not_timestamp():
    endpoint, holder = _load_recent_signals_endpoint()
    base = _signal("2026-11-27T11:06:21+00:00").to_dict()
    repeated = [
        {**base, "timestamp": f"2026-11-27T11:{minute:02d}:21+00:00"}
        for minute in range(6, 16)
    ]
    different = _signal(
        "2026-11-27T11:16:21+00:00", direction="BUY", confidence=0.57,
    ).to_dict()
    backtest = {**base, "timestamp": "2026-11-27T11:17:21+00:00", "symbol": "BACKTEST"}

    class _FakeTrader:
        _recent_signals = repeated + [backtest, different]

    holder.append(_FakeTrader())
    result = asyncio.run(endpoint("dl", limit=20))

    assert len(result["signals"]) == 2
    assert {s["direction"] for s in result["signals"]} == {"SELL", "BUY"}
    assert all(s["symbol"] != "BACKTEST" for s in result["signals"])


def test_metrics_capped_flag_survives_repeated_reads():
    trader = _DummyTrader("ml", "XGB_LGBM_SLTP")
    trader._performance.sharpe_ratio = 40.0
    trader._performance.sortino_ratio = 12.5
    trader._performance.total_trades = 100

    first = trader.performance.to_dict()
    second = trader.performance.to_dict()

    assert first["sharpe_ratio"] == pytest.approx(10.0)
    assert first["sortino_ratio"] == pytest.approx(10.0)
    assert first["metrics_capped"] is True
    assert second["metrics_capped"] is True
    # Raw values remain intact so every read reports the same truth.
    assert trader._performance.sharpe_ratio == pytest.approx(40.0)


def test_no_trades_does_not_get_fake_drawdown_or_cap_flag():
    trader = _DummyTrader("rl", "PPO_Trader")
    perf = trader.performance.to_dict()

    assert perf["total_trades"] == 0
    assert perf["max_drawdown"] == pytest.approx(0.0)
    assert perf["metrics_capped"] is False


def test_real_drawdown_above_floor_is_capped_and_flagged():
    trader = _DummyTrader("ml", "XGB_LGBM_SLTP")
    trader._performance.total_trades = 10
    trader._performance.max_drawdown = 0.0

    perf = trader.performance.to_dict()

    assert perf["max_drawdown"] == pytest.approx(-0.0001)
    assert perf["metrics_capped"] is True


def test_already_clamped_boundaries_still_report_flag():
    """Model files saved by the first fix already contain the clamp values."""
    trader = _DummyTrader("ml", "XGB_LGBM_SLTP")
    trader._performance.total_trades = 43_094
    trader._performance.sharpe_ratio = 10.0
    trader._performance.sortino_ratio = 10.0
    trader._performance.max_drawdown = -0.0001

    perf = trader.performance.to_dict()

    assert perf["sharpe_ratio"] == pytest.approx(10.0)
    assert perf["max_drawdown"] == pytest.approx(-0.0001)
    assert perf["metrics_capped"] is True


def test_performance_read_tolerates_older_pickle_without_new_field():
    trader = _DummyTrader("ml", "legacy")
    trader._performance.__dict__.pop("metrics_capped", None)

    perf = trader.performance.to_dict()

    assert perf["metrics_capped"] is False
