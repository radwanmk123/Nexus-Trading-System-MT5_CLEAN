"""Stale-tick guard: a missing live tick must be None + tick_stale, never 0.0.

Regression guard for the 2026-12-06 finding: ``nexus:tick:latest:XAUUSD``
has a 300s TTL and the MT5 connector suppresses unchanged-tick polls, so on
a closed/gapped market the key disappears. nexus-features used to write
``spread=0.0`` / ``tick_intensity=0.0`` — plausible values that passed the
spread pre-filter. It now writes ``None`` + ``tick_stale=True`` and every
gate refuses explicitly.
"""
from __future__ import annotations

import json
import math

import pytest

from services.nexus_features.main import _tick_derived_features
from services.nexus_ml.traders.trading_mode import (
    Session,
    TradingMode,
    get_mode_config,
    market_quality_gate,
    spread_filter_ok,
)
from services.nexus_ml.traders_api import _spread_from_features


# ── nexus-features producer ──────────────────────────────────────────────────

def test_missing_tick_is_stale_not_zero():
    out = _tick_derived_features(None, 0)
    assert out["tick_stale"] is True
    assert out["spread"] is None
    assert out["spread_pips"] is None
    assert out["spread_real"] is None
    assert out["tick_intensity"] is None


def test_malformed_tick_payload_is_stale():
    out = _tick_derived_features("not-json{{{", 5)
    assert out["tick_stale"] is True
    assert out["spread"] is None


def test_live_tick_computes_spread_and_intensity():
    raw = json.dumps({"bid": 3795.08, "ask": 3795.36})
    out = _tick_derived_features(raw, n_ticks=99)
    assert out["tick_stale"] is False
    assert out["spread"] == pytest.approx(0.28)
    assert out["spread_real"] == pytest.approx(0.28)
    assert out["spread_pips"] == pytest.approx(28.0)
    assert out["tick_intensity"] == pytest.approx(math.log1p(99))


# ── gates ────────────────────────────────────────────────────────────────────

def test_spread_filter_rejects_unavailable_spread():
    cfg = get_mode_config(TradingMode.SCALPING)
    ok, reason = spread_filter_ok(None, 1.0, cfg, Session.OVERLAP)
    assert ok is False
    assert "unavailable" in reason


def test_spread_filter_still_accepts_a_real_spread():
    cfg = get_mode_config(TradingMode.SCALPING)
    ok, _ = spread_filter_ok(0.5, 1.0, cfg, Session.OVERLAP)
    assert ok is True


def test_market_quality_gate_rejects_unavailable_spread():
    ok, reason = market_quality_gate(
        {"atr_14": 4.0, "atr_sma": 4.0}, current_spread=None, avg_spread=1.0
    )
    assert ok is False
    assert "unavailable" in reason


# ── consumer extraction ──────────────────────────────────────────────────────

def test_spread_from_features_honours_stale_flag():
    assert _spread_from_features({"spread": None, "tick_stale": True}) is None
    assert _spread_from_features({"spread": 0.28, "tick_stale": False}) == pytest.approx(0.28)


def test_spread_from_features_falls_back_to_pips():
    assert _spread_from_features({"spread_pips": 28.0}) == pytest.approx(28.0)
    assert _spread_from_features({}) is None
    assert _spread_from_features(None) is None
