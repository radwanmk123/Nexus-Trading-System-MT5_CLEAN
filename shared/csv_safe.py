"""Tolerant reader for the MQL5 economic-calendar export.

Why this exists
---------------
`mql5/economic_calendar_export.mq5` writes the CSV into the MT5 Common folder
and `services/nexus_data/economic_store.py` mirrors it into `data/economic/`.
If the terminal is killed mid-export, the preallocated remainder of the file is
left as **NUL bytes**: the copy on disk on 2026-12-08 was 16.0 MB, of which the
last 2.2 MB (`bytes 13_833_077 … 16_033_263`) were `0x00`.

`csv.DictReader` then raises `field larger than field limit (131072)` because it
never sees a delimiter inside the zero-filled tail. Two consequences, both
silent for two days:

  * ``services/nexus_agents/agents/news_sentinel.py`` logged
    ``A2: local economic gate failed: field larger than field limit`` on **every**
    cycle, so the MT5-calendar veto (high-impact news blackout) never ran;
  * ``services/nexus_news/mt5_calendar.py`` caught ``csv.Error`` and returned an
    empty list, so the news/calendar screen showed no events at all.

A NUL byte never occurs in a valid CSV export, so cutting the text at the first
NUL recovers every complete row and loses only the record that was being written
when the process died. That is a strictly better outcome than "no calendar".

A second case matters just as much: the terminal is **not** repaired after a
crash, so the next export appends fresh rows *after* the zero-filled block. A
plain "cut at the first NUL" would then freeze the calendar forever at the crash
date. ``truncate_at_nul`` therefore drops only the NUL block plus the record
glued to it, and keeps every complete record that follows it.
"""
from __future__ import annotations

import csv
from pathlib import Path

# Far above any legitimate calendar field (the widest real value is a timestamp),
# but still bounded so a corrupt file cannot exhaust memory.
MAX_FIELD_CHARS = 1 << 20  # 1 MiB

_LIMIT_APPLIED = False

DEFAULT_ENCODINGS = ("utf-8-sig", "cp1252", "latin-1")


def _ensure_field_limit() -> None:
    """Raise ``csv``'s per-field cap once per process."""
    global _LIMIT_APPLIED
    if _LIMIT_APPLIED:
        return
    try:
        csv.field_size_limit(MAX_FIELD_CHARS)
    except (OverflowError, ValueError):  # pragma: no cover - platform dependent
        pass
    _LIMIT_APPLIED = True


def _trim_partial_line(prefix: str | bytes) -> str | bytes:
    """Drop a record that has no terminating newline (writer died inside it)."""
    nl = "\n" if isinstance(prefix, str) else b"\n"
    if prefix and not prefix.endswith(nl):
        cut = prefix.rfind(nl)
        return prefix[: cut + len(nl)] if cut >= 0 else prefix[:0]
    return prefix


def truncate_at_nul(text: str) -> str:
    """Drop a zero-filled block and keep the complete records around it.

    * nothing before/after the NULs is lost;
    * the record that was being written when the writer died is removed;
    * records appended *after* the zero block (the next EA run) are kept, minus
      the single fragment glued onto the zeros.

    Files without NUL bytes are returned unchanged (including one without a
    trailing newline).
    """
    idx = text.find("\x00")
    if idx < 0:
        return text
    prefix = _trim_partial_line(text[:idx])
    rest = text[idx:].lstrip("\x00")
    if not rest.strip():
        return prefix
    newline = rest.find("\n")
    if newline < 0:
        return prefix
    suffix = rest[newline + 1 :]
    if not suffix.strip():
        return prefix
    return prefix + suffix


def truncate_bytes_at_nul(data: bytes) -> bytes:
    """Byte-level twin of :func:`truncate_at_nul`.

    Needed by ``services/nexus_data/economic_store.csv_path``: it mirrors the
    MT5 Common CSV into ``data/economic/`` with ``read_bytes``/``write_bytes``,
    which used to copy the zero-filled tail verbatim. Every restart therefore
    re-created the corruption that broke the news gate (2026-12-08 → 2026-12-10),
    even after the local file had been repaired by hand.
    """
    idx = data.find(b"\x00")
    if idx < 0:
        return data
    prefix = _trim_partial_line(data[:idx])
    rest = data[idx:].lstrip(b"\x00")
    if not rest.strip():
        return prefix
    newline = rest.find(b"\n")
    if newline < 0:
        return prefix
    suffix = rest[newline + 1 :]
    if not suffix.strip():
        return prefix
    return prefix + suffix


def read_csv_text(
    path: str | Path,
    *,
    encodings: tuple[str, ...] = DEFAULT_ENCODINGS,
) -> str:
    """Read a calendar CSV as text, tolerating encoding drift and a NUL tail."""
    _ensure_field_limit()
    raw = Path(path).read_bytes()
    for enc in encodings:
        try:
            return truncate_at_nul(raw.decode(enc))
        except UnicodeDecodeError:
            continue
    return truncate_at_nul(raw.decode("utf-8", errors="replace"))
