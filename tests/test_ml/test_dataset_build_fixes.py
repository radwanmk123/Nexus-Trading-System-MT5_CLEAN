"""Dataset-build root fixes (2026-12-07): trend parity, dead-feature abort, tick variants.

Guards against the ds_aeac failure mode: build-time features silently zeroed
(trend_*, cross-asset, tick_intensity) while live serving computed real
values — train/serve skew with no build-time alarm.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location(
    "build_training_dataset", ROOT / "scripts" / "build_training_dataset.py"
)
btd = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(btd)


def _synthetic_feats(n: int = 400) -> pd.DataFrame:
    from services.nexus_features.indicators import calculate_all

    rng = np.random.default_rng(11)
    close = 3800 + np.cumsum(rng.normal(0.4, 1.8, n))
    df = pd.DataFrame({
        "timestamp": pd.date_range("2026-01-01", periods=n, freq="5min"),
        "open": close - 0.4, "high": close + 1.3, "low": close - 1.3,
        "close": close, "volume": rng.integers(100, 900, n).astype(float),
    })
    return calculate_all(df.copy())


def test_trend_series_matches_live_last_bar():
    from services.nexus_features.trend_analyzer import calculate_trend_score, detect_trend

    feats = _synthetic_feats()
    strength, score = btd._trend_series(feats)
    live_score = calculate_trend_score(feats)
    live_strength = detect_trend(feats).strength
    assert float(score.iloc[-1]) == pytest.approx(live_score, abs=0.01)
    assert float(strength.iloc[-1]) == pytest.approx(live_strength, abs=0.01)


def test_trend_series_varies_along_the_series():
    feats = _synthetic_feats()
    strength, score = btd._trend_series(feats)
    assert strength.nunique() > 50
    assert score.abs().max() > 30  # synthetic drift must register as trend


def test_constant_model_input_aborts_build():
    data = pd.DataFrame({
        "trend_score": [0.0] * 5,
        "rsi": [1.0, 2.0, 3.0, 4.0, 5.0],
        "eco_events_24h_back": [0.0] * 5,  # eco_* are not model inputs
    })
    with pytest.raises(SystemExit, match="trend_score"):
        btd._assert_model_inputs_vary(data, ["trend_score", "rsi", "eco_events_24h_back"])


def test_varying_inputs_pass_and_eco_constant_ignored():
    data = pd.DataFrame({
        "a": [1.0, 2.0, 3.0],
        "eco_surprise_last24h": [0.0, 0.0, 0.0],
    })
    btd._assert_model_inputs_vary(data, ["a", "eco_surprise_last24h"])  # no raise


def test_tick_symbol_variants_include_broker_form():
    variants = btd._tick_symbol_variants("XAUUSD")
    assert "XAUUSD" in variants
    assert "XAUUSDs" in variants


def test_live_tf_seconds_mapping():
    from services.nexus_features.main import _tf_seconds

    assert _tf_seconds("M1") == 60
    assert _tf_seconds("M5") == 300
    assert _tf_seconds("H1") == 3600
    assert _tf_seconds("D1") == 86400
    assert _tf_seconds("XX") == 300
