"""Staleness watchdog for the OHLCV publisher (nexus-data).

Why this exists
---------------
2026-12-10 outage: between 11:29 and 12:2x UTC the MT5 worker kept returning
the **same** last bar (``XAUUSD M1 11:28:00``) while the tick feed stayed live.
``race_guard_accept`` correctly rejected every bar as stale, so the publisher
cached the same bars over and over, published nothing to ``stream:ohlcv``, and
raised **no exception** — the reconnect path only fires on failures
(``ohlcv_publisher_error``). Downstream, ``nexus-features`` went silent and so
did ``stream:signals`` and the agent graph.

Timeframe-aware rule (fix for the first, too-eager version)
-----------------------------------------------------------
The first version counted *polls* only (10 stale skips ≈ 5 min), which is right
for M1 but wrong for every slower series: H4 returns the same bar for four
hours, so it "looked" frozen permanently and triggered reconnect after
reconnect on a perfectly healthy feed. Measured the same day: reconnects were
forced at 12:49 (H4), 12:53 (H1), 12:56 (M15), 13:00 (M30), 13:03 (H4) while
``connected: true``, and the publisher wedged afterwards.

So a series is only considered frozen when a bar is genuinely overdue:

    age(last_bar) > max(3 * interval, GRACE_SEC)

``nexus-data`` publishes the last **closed** bar, so its age normally varies
between one and two intervals; three intervals leaves one full bar of slack.
A cooldown keeps several series from reconnecting in the same cycle, and the
caller never reconnects a connection that is already down (the connector owns
that recovery path).

The decision is a pure function so it can be tested without Redis, MT5, or the
service lifespan.
"""
from __future__ import annotations

# 10 cycles at the default 30 s poll ≈ 5 minutes of a frozen M1 feed.
DEFAULT_THRESHOLD = 10
# At most one forced reconnect per 3 minutes, however many series are overdue.
DEFAULT_COOLDOWN_S = 180.0
# Minimum lateness beyond the expected next bar before declaring a feed frozen.
GRACE_SEC = 300.0

# Bar length per timeframe. Unknown/slow series fall back to D1 semantics, which
# simply means "this series alone will never trigger a reconnect".
TF_INTERVAL_SEC: dict[str, int] = {
    "M1": 60,
    "M2": 120,
    "M3": 180,
    "M5": 300,
    "M15": 900,
    "M30": 1800,
    "H1": 3600,
    "H4": 14400,
    "D1": 86400,
    "W1": 604800,
}
_FALLBACK_INTERVAL = 86400


def interval_seconds(timeframe: str) -> int:
    """Bar length of ``timeframe`` in seconds (safe fallback: one day)."""
    return TF_INTERVAL_SEC.get((timeframe or "").strip().upper(), _FALLBACK_INTERVAL)


def overdue_seconds(last_bar_age_sec: float, timeframe: str) -> float:
    """How late the predicted next bar is.

    ``last_bar_age_sec`` is ``now - timestamp(last_bar)``. A bar is normally
    ``interval`` seconds old, so anything beyond that is lateness.
    """
    return float(last_bar_age_sec) - interval_seconds(timeframe)


def is_series_frozen(last_bar_age_sec: float, timeframe: str) -> bool:
    """True when the last bar is older than three full intervals.

    ``nexus-data`` publishes the **last closed** bar, so its age normally runs
    from one to two intervals (1–2 min for M1, 1–2 h for H1). Three intervals
    therefore leaves exactly one bar of slack for broker/worker lag.

    Measured 2026-12-10 14:00 UTC: M15 returned the 13:30 bar at 14:00:13
    (one bar behind) and the older two-interval rule fired on it, so the slack
    must be one full bar rather than zero.
    """
    interval = interval_seconds(timeframe)
    required = max(3 * interval, GRACE_SEC)
    return float(last_bar_age_sec) > required


def stale_reconnect_due(
    streak: int,
    now_mono: float,
    last_forced_mono: float,
    *,
    last_bar_age_sec: float,
    timeframe: str = "M1",
    threshold: int = DEFAULT_THRESHOLD,
    cooldown_s: float = DEFAULT_COOLDOWN_S,
) -> bool:
    """Return True when a frozen feed warrants one forced reconnect.

    ``streak`` is the number of consecutive stale bars seen for one
    ``(symbol, timeframe)``; ``now_mono``/``last_forced_mono`` are
    ``time.monotonic()`` readings so wall-clock jumps cannot trigger storms.
    """
    if streak < max(1, int(threshold)):
        return False
    if not is_series_frozen(last_bar_age_sec, timeframe):
        return False
    return (now_mono - last_forced_mono) >= max(0.0, float(cooldown_s))
