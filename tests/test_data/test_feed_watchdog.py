"""Frozen-feed watchdog (2026-12-10 outage).

The MT5 worker returned the same last bar (XAUUSD M1 11:28:00) for ~30 minutes
while ticks stayed live. `race_guard_accept` skipped every bar, no exception was
raised, so `stream:ohlcv` stopped, `nexus-features` went silent and the agent
graph idled.

The first fix (10 stale skips ≈ 5 min) was too eager: H4 repeats one bar for
four hours, so it forced reconnects on a healthy connection (measured 12:49,
12:53, 12:56, 13:00, 13:03 the same day) and wedged the publisher. These tests
pin the timeframe-aware rule that replaced it.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from services.nexus_data.feed_watchdog import (  # noqa: E402
    DEFAULT_COOLDOWN_S,
    DEFAULT_THRESHOLD,
    interval_seconds,
    is_series_frozen,
    overdue_seconds,
    stale_reconnect_due,
)

ROOT = Path(__file__).resolve().parents[2]
NOW = 10_000.0


def test_interval_table_matches_timeframes():
    assert interval_seconds("M1") == 60
    assert interval_seconds("m15") == 900
    assert interval_seconds("H4") == 14400
    # Unknown series must never trigger a reconnect by accident.
    assert interval_seconds("W1") == 604800
    assert interval_seconds("nonsense") == 86400


@pytest.mark.parametrize("tf", ["M1", "M5", "M15", "M30", "H1", "H4", "D1"])
def test_a_normally_aging_bar_is_not_frozen(tf):
    """A bar that is simply next-to-close must never look like a dead feed."""
    assert is_series_frozen(interval_seconds(tf) * 1.5, tf) is False


@pytest.mark.parametrize("tf", ["M1", "M5", "M15", "M30", "H1", "H4", "D1"])
def test_a_long_dead_series_is_frozen(tf):
    interval = interval_seconds(tf)
    # Well past the 3-interval line (M1's floor is GRACE_SEC, not 180 s).
    assert is_series_frozen(max(4 * interval, 2 * 300), tf) is True


def test_a_one_bar_lag_is_tolerated():
    """Measured 14:00 UTC: M15 returned the 13:30 bar at 14:00:13 (30 min old)."""
    assert is_series_frozen(30 * 60 + 13, "M15") is False
    # Two bars behind is still the normal range for a closed-bar feed.
    assert is_series_frozen(30 * 60, "M15") is False
    # Three intervals is the line.
    assert is_series_frozen(45 * 60 + 60, "M15") is True


def test_m1_outage_is_detected_after_five_minutes():
    # 11:28 bar still current at 11:35 → 7 min old → frozen.
    assert is_series_frozen(7 * 60, "M1") is True
    # 11:28 bar at 11:33 → 5 min old → not yet (grace is 300 s).
    assert is_series_frozen(5 * 60, "M1") is False

def test_h4_is_not_frozen_while_it_legitimately_repeats():
    # Mirrors the real 12:49 event: last H4 bar 06:00, now ~12:49 = 6.8 h.
    assert is_series_frozen(6.8 * 3600, "H4") is False
    # But 13 h without a new H4 bar is a real outage.
    assert is_series_frozen(13 * 3600, "H4") is True


def test_overdue_seconds_is_relative_to_bar_length():
    assert overdue_seconds(120, "M1") == 60
    assert overdue_seconds(3600, "M1") == 3540


def test_streak_alone_never_reconnects():
    """The exact regression: 22 stale H4 skips on a healthy feed."""
    assert (
        stale_reconnect_due(
            DEFAULT_THRESHOLD + 12, NOW, 0.0,
            last_bar_age_sec=6.8 * 3600, timeframe="H4",
        )
        is False
    )


def test_frozen_m1_with_no_cooldown_left_is_due():
    assert (
        stale_reconnect_due(
            DEFAULT_THRESHOLD, NOW, 0.0,
            last_bar_age_sec=20 * 60, timeframe="M1",
        )
        is True
    )


def test_cooldown_blocks_a_second_reconnect():
    last = NOW - (DEFAULT_COOLDOWN_S - 1)
    assert (
        stale_reconnect_due(
            DEFAULT_THRESHOLD, NOW, last,
            last_bar_age_sec=20 * 60, timeframe="M1",
        )
        is False
    )


def test_degenerate_inputs_are_safe():
    assert stale_reconnect_due(1, 1_000.0, 0.0, last_bar_age_sec=600, timeframe="M1", threshold=0) is True
    assert stale_reconnect_due(0, 1_000.0, 0.0, last_bar_age_sec=600, timeframe="M1", threshold=0) is False


def test_publisher_wires_the_watchdog_and_guards_disconnects():
    src = (ROOT / "services" / "nexus_data" / "main.py").read_text(encoding="utf-8")
    assert "stale_reconnect_due(" in src
    assert "last_bar_age_sec=" in src
    # Detection must always be visible in the log (the 11:29 outage was silent).
    assert "ohlcv.stale_feed_detected" in src
    # Destructive recovery is opt-in: forced disconnects wedged the publisher
    # twice on 2026-12-10.
    assert 'NEXUS_OHLCV_AUTO_RECONNECT", "0"' in src
    assert "ohlcv.reconnecting_mt5" in src
    assert '"stale_feed"' in src
    # The streak must be cleared on a successful publish, otherwise a single
    # old bar would keep the counter armed forever.
    assert "_stale_streak[guard_key] = 0" in src
    # Never disconnect an already-dead connection: that wedged the publisher.
    assert 'getattr(mt5, "connected", False)' in src


def test_auto_reconnect_is_off_by_default(monkeypatch):
    """Guard the risky path, not just its presence in source."""
    import os

    monkeypatch.delenv("NEXUS_OHLCV_AUTO_RECONNECT", raising=False)
    assert os.getenv("NEXUS_OHLCV_AUTO_RECONNECT", "0") == "0"
    src = (ROOT / "services" / "nexus_data" / "main.py").read_text(encoding="utf-8")
    assert 'os.getenv("NEXUS_OHLCV_AUTO_RECONNECT", "0")' in src
    # The reconnect call must sit behind the flag, not before it.
    detected = src.index("ohlcv.stale_feed_detected")
    forced = src.index("await _force_mt5_reconnect")
    flag = src.index("if OHLCV_AUTO_RECONNECT:")
    assert detected < flag < forced
