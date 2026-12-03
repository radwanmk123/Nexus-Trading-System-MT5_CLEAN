"""B-01/M-01 — precomputed feature fast-path for OOS evaluation.

The engine's precomputed_features path must use the supplied production row
exactly (no window recomputation) and must skip NaN rows (insufficient-data
parity with the live publisher).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest


@pytest.fixture()
def trending_regime(monkeypatch):
    from services.nexus_backtest import engine as eng_mod

    monkeypatch.setattr(eng_mod, "load_spec", lambda symbol="XAUUSD": {
        "point": 0.01, "trade_tick_value": 1, "trade_tick_size": 0.01,
        "volume_min": 0.01, "volume_max": 35, "volume_step": 0.01,
        "trade_stops_level": 0, "trade_freeze_level": 0, "spread_points": 7,
    })
    import services.nexus_decision as nd
    monkeypatch.setattr(nd, "_REGIME_BOOSTER", None)
    import services.nexus_backtest.features as btf
    monkeypatch.setattr(btf, "_ECONOMIC_EVENTS", [])


def _bars(n: int = 600, seed: int = 3) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    ts = pd.date_range("2026-01-05 00:00", periods=n, freq="5min", tz="UTC")
    close = 3600 + 0.04 * np.arange(n) + np.cumsum(rng.normal(0, 0.35, n))
    o = close + rng.normal(0, 0.08, n)
    hi = np.maximum(o, close) + np.abs(rng.normal(0, 0.12, n)) + 0.05
    lo = np.minimum(o, close) - np.abs(rng.normal(0, 0.12, n)) - 0.05
    return pd.DataFrame({"timestamp": ts, "open": o, "high": hi, "low": lo,
                         "close": close, "volume": rng.integers(50, 500, n).astype(float)})


def _gate_features(adx: float = 30.0, atr: float = 2.0, close: float = 3600.0) -> dict:
    return {"adx": adx, "di_plus": 25.0, "di_minus": 15.0, "event_in_window": 0,
            "next_event_importance": 0, "daily_loss_pct": 0.0, "open_positions": 0,
            "atr_14": atr, "atr": atr, "close": close}


def test_precomputed_features_are_used_verbatim(trending_regime):
    from services.nexus_backtest.engine import BacktestEngine

    df = _bars()
    n = len(df)
    rows = pd.DataFrame([_gate_features(close=float(df["close"].iloc[i])) for i in range(n)])
    seen: list[dict] = []
    eng = BacktestEngine(initial_balance=100_000)
    eng.run(df, start_idx=0, end_idx=n - 1, precomputed_features=rows,
            on_bar=lambda i, feats: seen.append(feats))
    assert len(seen) > 0
    # every bar must have seen the exact supplied row (close matches bar i)
    for i, feats in list(enumerate(seen))[:50]:
        assert feats["close"] == pytest.approx(float(df["close"].iloc[i]))


def test_precomputed_nan_row_yields_no_signal(trending_regime):
    from services.nexus_backtest.engine import BacktestEngine

    df = _bars()
    n = len(df)
    rows = pd.DataFrame([_gate_features(close=float(df["close"].iloc[i])) for i in range(n)])
    rows.loc[:, "adx"] = np.nan            # every bar invalid → no features anywhere
    eng = BacktestEngine(initial_balance=100_000)
    res = eng.run(df, start_idx=0, end_idx=n - 1, precomputed_features=rows)
    assert res.signals == 0
    assert res.rejected.get("insufficient_features", 0) == n - 2
