"""
Unified trading session detection — single source of truth.

All services (agents, ML traders, trade_memory, risk) must import from here.
Schedule aligned with config/sessions.yaml (UTC).
"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from enum import StrEnum, unique


@unique
class TradingSession(StrEnum):
    SYDNEY = "SYDNEY"
    TOKYO = "TOKYO"
    LONDON = "LONDON"
    NEW_YORK = "NEW_YORK"
    OVERLAP = "OVERLAP"
    OFF_HOURS = "OFF_HOURS"


# UTC hour ranges (inclusive start, exclusive end unless noted)
_SESSION_SCHEDULE: dict[TradingSession, tuple[int, int]] = {
    TradingSession.SYDNEY: (22, 6),    # wraps midnight
    TradingSession.TOKYO: (0, 8),
    TradingSession.LONDON: (7, 16),
    TradingSession.NEW_YORK: (12, 21),
    TradingSession.OVERLAP: (12, 16),
}


def detect_session(
    utc_hour: int | None = None,
    utc_weekday: int | None = None,
) -> TradingSession:
    """Detect active session from UTC hour. OVERLAP takes priority 12-16.

    When ``utc_weekday`` is given (Mon=0) the weekly market closure is applied
    first: Friday from 21:00 UTC, all Saturday, and Sunday before 22:00 UTC map
    to OFF_HOURS. Before this, a Saturday afternoon returned OVERLAP — i.e. a
    "tradeable" session on a closed market — and the Session Governor, once it
    started trusting this function, would have inherited that.
    """
    if utc_hour is None:
        utc_hour = datetime.now(timezone.utc).hour
    if utc_weekday is not None and is_market_closed(utc_weekday, utc_hour):
        return TradingSession.OFF_HOURS

    if 12 <= utc_hour < 16:
        return TradingSession.OVERLAP
    if 7 <= utc_hour < 12:
        return TradingSession.LONDON
    if 16 <= utc_hour < 21:
        return TradingSession.NEW_YORK
    if 0 <= utc_hour < 8:
        return TradingSession.TOKYO
    if utc_hour >= 22 or utc_hour < 6:
        return TradingSession.SYDNEY
    return TradingSession.OFF_HOURS


def is_market_closed(utc_weekday: int, utc_hour: int) -> bool:
    """Weekly FX/metals closure: Fri >= 21:00 UTC, Sat, Sun < 22:00 UTC.

    Aligned with ``config/sessions.yaml`` (``friday_wind_down`` 18:00,
    ``sunday_open.market_open`` 22:00) and with the broker feed, which stops
    ticking on Friday evening.
    """
    if utc_weekday == 5:
        return True
    if utc_weekday == 4 and utc_hour >= 21:
        return True
    if utc_weekday == 6 and utc_hour < 22:
        return True
    return False


def detect_session_now() -> TradingSession:
    now = datetime.now(timezone.utc)
    return detect_session(now.hour, now.weekday())


def session_to_key(session: TradingSession | str) -> str:
    """Normalize session name for YAML/config lookups (lowercase)."""
    s = str(session).upper()
    mapping = {
        "OVERLAP": "london_ny_overlap",
        "NEW_YORK": "new_york",
        "OFF_HOURS": "off_hours",
    }
    return mapping.get(s, s.lower())


# ── Session tradeability — single source of truth (P0-1) ─────────────────────
# nexus-risk and the Session Governor must agree on *which* sessions may open a
# trade. Before this helper each service had its own table, so at 21:00–22:00 UTC
# the governor said SYDNEY while risk said OFF_HOURS and every order was rejected
# after the decision had already been taken.
ALLOW_OFF_HOURS: bool = os.getenv("NEXUS_ALLOW_OFF_HOURS", "false").strip().lower() == "true"

TRADEABLE_SESSIONS: frozenset[str] = frozenset(
    s.strip().upper()
    for s in os.getenv("NEXUS_ALLOWED_SESSIONS", "LONDON,NEW_YORK,OVERLAP").split(",")
    if s.strip()
)


def is_session_tradeable(session: TradingSession | str) -> bool:
    """Return True when a new position may be opened in ``session``.

    ``NEXUS_ALLOW_OFF_HOURS=true`` disables the gate entirely (kept for parity
    with the legacy nexus-risk behaviour).
    """
    if ALLOW_OFF_HOURS:
        return True
    return str(session).upper() in TRADEABLE_SESSIONS


# Session size multipliers for risk (aligned with risk_rules.yaml)
SESSION_SIZE_FACTORS: dict[str, float] = {
    "sydney": 0.5,
    "tokyo": 0.75,
    "london": 1.0,
    "new_york": 1.0,
    "overlap": 1.25,
    "london_ny_overlap": 1.25,
    "off_hours": 0.0,
    "unknown": 0.5,
}


def get_session_size_factor(session: TradingSession | str) -> float:
    key = session_to_key(session)
    return SESSION_SIZE_FACTORS.get(key, 0.5)
