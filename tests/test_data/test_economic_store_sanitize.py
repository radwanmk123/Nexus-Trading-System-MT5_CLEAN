"""Regression: nexus-data must never re-import the zero-filled MT5 calendar tail.

`services/nexus_data/economic_store.csv_path` mirrors the EA's file from the MT5
Common folder into ``data/economic/``. It used to do that with
``read_bytes``/``write_bytes``, so the 2.2 MB of NUL bytes written when the
terminal died on 2026-12-08 were copied over the repaired local file on the next
restart — undoing the manual fix and re-breaking ``sync_from_csv``
(``field larger than field limit``), which feeds ``economic_events`` in DuckDB.

Run:
    .venv\\Scripts\\python -m pytest tests/test_data/test_economic_store_sanitize.py -q
"""
from __future__ import annotations

from pathlib import Path

import pytest

from services.nexus_data import economic_store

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
VALID = f"{HEADER}\n{ROW_1}\n{ROW_2}\n".encode("utf-8")


def _write(path: Path, data: bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


@pytest.fixture(autouse=True)
def _no_env_override(monkeypatch):
    monkeypatch.delenv("NEXUS_ECONOMIC_CSV", raising=False)


def test_mirroring_a_corrupt_common_file_writes_a_repaired_copy(tmp_path, monkeypatch):
    common = _write(tmp_path / "common" / "nexus_economic_events.csv", VALID + b"\x00" * 4096)
    project = tmp_path / "project" / "nexus_economic_events.csv"
    monkeypatch.setattr(economic_store, "_mt5_common_path", lambda: common)

    resolved = economic_store.csv_path(project)

    assert resolved == project, "a corrupt Common copy must not be served as-is"
    stored = project.read_bytes()
    assert b"\x00" not in stored
    assert stored.startswith(HEADER.encode("utf-8"))
    assert stored.endswith(b"\n")


def test_mirroring_a_clean_common_file_keeps_reading_common(tmp_path, monkeypatch):
    common = _write(tmp_path / "common" / "nexus_economic_events.csv", VALID)
    project = tmp_path / "project" / "nexus_economic_events.csv"
    monkeypatch.setattr(economic_store, "_mt5_common_path", lambda: common)

    resolved = economic_store.csv_path(project)

    assert resolved == common
    assert project.read_bytes() == VALID


def test_an_all_zero_common_file_never_empties_the_good_project_copy(tmp_path, monkeypatch):
    project = _write(tmp_path / "project" / "nexus_economic_events.csv", VALID)
    project.touch()
    common = _write(tmp_path / "common" / "nexus_economic_events.csv", b"\x00" * 512)
    monkeypatch.setattr(economic_store, "_mt5_common_path", lambda: common)

    resolved = economic_store.csv_path(project)

    assert resolved == project
    assert project.read_bytes() == VALID, "the working copy must survive a broken source"


def test_load_csv_rows_parses_a_nul_tailed_file(tmp_path):
    corrupt = _write(tmp_path / "nexus_economic_events.csv", VALID + b"\x00" * 400_000)

    rows = economic_store.load_csv_rows(corrupt)

    assert [r[0] for r in rows] == ["1001", "1002"]
    assert rows[0][1] == "CPI m/m"
    assert rows[0][4] == "high"          # importance mapping
    assert rows[0][8] == pytest.approx(3.0)
    assert rows[1][6].isoformat().startswith("2026-11-15T18:00")


def test_mirroring_keeps_rows_the_ea_appended_after_the_zero_block(tmp_path, monkeypatch):
    """The unrepaired terminal keeps exporting: new rows land after the 2.2 MB of NULs.

    The very first line after the zero block is glued to it, so it cannot be
    trusted and is dropped; every later complete line must survive. Otherwise the
    calendar would stay frozen on the crash date forever.
    """
    glued = (
        "1003,Jobless Claims,United States,USD,MODERATE,2026.11.19 15:30:00,"
        "2026.11.19 12:30:00,10800,2500000,2.5,2400000,2.4,2300000,2.3,0,,"
        "276451,2026.11.18 20:00:00,MT5-CALENDAR-ONEROYAL"
    )
    row_4 = (
        "1004,Retail Sales,United States,USD,LOW,2026.11.20 14:00:00,"
        "2026.11.20 11:00:00,10800,1200000,1.2,1100000,1.1,1000000,1.0,0,,"
        "276452,2026.11.19 20:00:00,MT5-CALENDAR-ONEROYAL"
    )
    common = _write(
        tmp_path / "common" / "nexus_economic_events.csv",
        VALID + b"\x00" * 4096 + f"{glued}\n{row_4}\n".encode("utf-8"),
    )
    project = tmp_path / "project" / "nexus_economic_events.csv"
    monkeypatch.setattr(economic_store, "_mt5_common_path", lambda: common)

    resolved = economic_store.csv_path(project)

    assert resolved == project
    ids = [r[0] for r in economic_store.load_csv_rows(project)]
    assert ids == ["1001", "1002", "1004"], "post-crash exports must not be frozen out"


