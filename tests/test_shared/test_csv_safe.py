"""Regression: a NUL-filled tail in the MQL5 calendar export must not kill readers.

On 2026-12-08 the exporter left a 2.2 MB zero-filled tail at the end of
``data/economic/nexus_economic_events.csv``. ``csv`` raised
``field larger than field limit (131072)``, so:

* ``nexus_agents`` logged ``A2: local economic gate failed`` on **every** cycle
  (no news-blackout veto at all);
* ``nexus_news.mt5_calendar.load_mt5_csv`` caught ``csv.Error`` and returned
  ``[]`` (empty calendar screen, no visible error).

Both readers now go through ``shared.csv_safe.read_csv_text``.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

HEADER = (
    "event_id,event_name,country,currency,importance,time_broker,time_utc,"
    "server_offset_sec,actual_raw,actual,forecast_raw,forecast,previous_raw,"
    "previous,revised_previous_raw,revised_previous,change_id,fetched_at_utc,source"
)
ROW_1 = (
    "1001,CPI m/m,United States,USD,HIGH,2026.11.12 15:30:00,"
    "2026.11.12 12:30:00,10800,3000000,3.0,2900000,2.9,3100000,3.1,0,,"
    "276449,2026.11.11 20:00:00,MT5-CALENDAR-ONEROYAL"
)
ROW_2 = (
    "1002,FOMC Rate Decision,United States,USD,HIGH,2026.11.15 21:00:00,"
    "2026.11.15 18:00:00,10800,3500000,3.5,3500000,3.5,3500000,3.5,0,,"
    "276450,2026.11.11 20:00:00,MT5-CALENDAR-ONEROYAL"
)


def _write_corrupt(path: Path) -> Path:
    """Two complete rows, then 400 KB of NUL bytes (the observed failure)."""
    body = f"{HEADER}\n{ROW_1}\n{ROW_2}\n".encode("utf-8")
    path.write_bytes(body + b"\x00" * 400_000)
    return path


def test_truncate_at_nul_keeps_valid_rows():
    from shared.csv_safe import truncate_at_nul

    text = "a,b\n1,2\n" + "\x00" * 50
    assert truncate_at_nul(text) == "a,b\n1,2\n"


def test_truncate_at_nul_drops_a_half_written_record():
    from shared.csv_safe import truncate_at_nul

    text = "a,b\n1,2\n3,4" + "\x00" * 10
    assert truncate_at_nul(text) == "a,b\n1,2\n"


def test_truncate_at_nul_is_a_noop_for_clean_text():
    from shared.csv_safe import truncate_at_nul

    text = "a,b\n1,2"          # no trailing newline, no NUL
    assert truncate_at_nul(text) == text


def test_truncate_at_nul_recovers_records_appended_after_the_zero_block():
    """The EA keeps appending to the same file; a plain cut would freeze the calendar."""
    from shared.csv_safe import truncate_at_nul

    text = "a,b\n1,2\n3,4" + "\x00" * 40 + "5,6\n7,8\n"
    # "3,4" has no newline before the zeros → it is the half-written record;
    # "5,6" is glued to the zeros and cannot be trusted; "7,8" is complete.
    assert truncate_at_nul(text) == "a,b\n1,2\n7,8\n"


def test_truncate_at_nul_keeps_a_clean_record_after_the_zero_block():
    from shared.csv_safe import truncate_at_nul

    text = "a,b\n1,2\n" + "\x00" * 40 + "5,6\n7,8\n"
    assert truncate_at_nul(text) == "a,b\n1,2\n7,8\n"


def test_economic_reader_survives_nul_tail(tmp_path: Path):
    from services.nexus_economic import load_events

    events = load_events(_write_corrupt(tmp_path / "nexus_economic_events.csv"))
    assert [e.event_name for e in events] == ["CPI m/m", "FOMC Rate Decision"]
    assert events[0].importance == "HIGH"
    assert events[0].actual == pytest.approx(3.0)
    assert events[0].time_utc == datetime(2026, 11, 12, 12, 30, tzinfo=timezone.utc)


def test_news_calendar_reader_survives_nul_tail(tmp_path: Path):
    from services.nexus_news.mt5_calendar import load_mt5_csv

    events = load_mt5_csv(_write_corrupt(tmp_path / "nexus_economic_events.csv"))
    assert [e.event_name for e in events] == ["CPI m/m", "FOMC Rate Decision"]
    assert events[1].impact == "high"


def test_field_size_limit_is_raised():
    import csv

    from shared.csv_safe import MAX_FIELD_CHARS, _ensure_field_limit

    _ensure_field_limit()
    assert csv.field_size_limit() >= MAX_FIELD_CHARS


def test_truncate_bytes_at_nul_matches_the_text_helper():
    from shared.csv_safe import truncate_bytes_at_nul

    body = b"a,b\n1,2\n3,4"
    assert truncate_bytes_at_nul(body + b"\x00" * 10) == b"a,b\n1,2\n"


def test_truncate_bytes_at_nul_is_a_noop_for_clean_bytes():
    from shared.csv_safe import truncate_bytes_at_nul

    body = b"a,b\n1,2"
    assert truncate_bytes_at_nul(body) is body


def test_truncate_bytes_at_nul_recovers_records_after_the_zero_block():
    from shared.csv_safe import truncate_bytes_at_nul

    body = b"a,b\n1,2\n3,4" + b"\x00" * 40 + b"5,6\n7,8\n"
    assert truncate_bytes_at_nul(body) == b"a,b\n1,2\n7,8\n"


