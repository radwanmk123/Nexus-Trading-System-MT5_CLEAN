"""Regression tests for real open/close times on TRADE_CLOSE persistence.

Bug being locked down: a close event without a usable ``opened_at`` used to be
stored with ``opened_at = closed_at = now`` and ``duration_s = 0``, which made
12/23 real paper trades look like instant fills and corrupted every duration
and exit analysis. The broker's IN/OUT deal journal must win over an invented
timestamp.
"""
from datetime import datetime, timedelta, timezone

from services.nexus_data.execution_journal import resolve_trade_times

NOW = datetime(2026, 12, 1, 14, 8, 57, 31792, tzinfo=timezone.utc)
IN = datetime(2026, 12, 1, 12, 52, 43, 322000, tzinfo=timezone.utc)
OUT = datetime(2026, 12, 1, 13, 8, 55, 186000, tzinfo=timezone.utc)


def test_event_open_time_is_trusted():
    opened, closed, dur, source = resolve_trade_times(
        opened_raw="2026-12-01T12:52:43+00:00",
        closed_fallback=NOW,
        journal_opened=IN,
        journal_closed=OUT,
    )
    assert source == "event" or source == "journal"
    assert dur == (closed - opened).total_seconds()
    assert dur > 900  # ~16 minutes, not 0


def test_missing_opened_at_falls_back_to_broker_journal():
    opened, closed, dur, source = resolve_trade_times(
        opened_raw="",
        closed_fallback=NOW,
        journal_opened=IN,
        journal_closed=OUT,
    )
    assert source == "journal"
    assert opened == IN
    assert closed == OUT
    assert dur == 971.864  # 16m 11.864s — the real holding time


def test_zero_and_epoch_values_are_treated_as_missing():
    for raw in ("0", "0.0", 0, None, "None", "nan"):
        opened, closed, dur, source = resolve_trade_times(
            opened_raw=raw,
            closed_fallback=NOW,
            journal_opened=IN,
            journal_closed=OUT,
        )
        assert source == "journal", raw
        assert opened == IN, raw
        assert dur > 900, raw


def test_unknown_time_is_explicit_not_a_fake_instant_fill():
    opened, closed, dur, source = resolve_trade_times(
        opened_raw="",
        closed_fallback=NOW,
        journal_opened=None,
        journal_closed=None,
    )
    assert source == "unknown"
    assert opened == closed
    assert dur == 0.0


def test_future_open_time_is_clamped_not_negative():
    opened, closed, dur, source = resolve_trade_times(
        opened_raw=(NOW + timedelta(minutes=5)).isoformat(),
        closed_fallback=NOW,
        journal_opened=None,
        journal_closed=None,
    )
    assert source == "clamped"
    assert dur == 0.0
    assert opened == closed


def test_epoch_seconds_are_accepted():
    epoch = int(IN.timestamp())
    opened, closed, dur, source = resolve_trade_times(
        opened_raw=epoch,
        closed_fallback=NOW,
        journal_opened=None,
        journal_closed=None,
    )
    assert opened == IN.replace(microsecond=0)  # epoch seconds carry no sub-second part
    assert dur > 900
