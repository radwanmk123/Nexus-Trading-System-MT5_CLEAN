"""Agent 3 — raw data coverage diagnostics. READ-ONLY everywhere; copies if locked."""
import json, os, shutil, sys, traceback
from pathlib import Path

ROOT = Path(r"D:\Nexus-Trading-System-MT5_CLEAN")
TMP = ROOT / "_diag_tmp"
TMP.mkdir(exist_ok=True)
import duckdb

TARGETS = [
    ROOT / "data" / "nexus.duckdb",
    ROOT / "data" / "nexus_ext.duckdb",
    ROOT / "data" / "training.duckdb",
    ROOT / "data" / "train_copy.duckdb",
    ROOT / "data" / "backups" / "pre_T14" / "nexus.duckdb",
    ROOT / "data" / "backups" / "pre_T14" / "train_copy.duckdb",
]


def open_ro(p: Path):
    try:
        con = duckdb.connect(str(p), read_only=True)
        return con, str(p), False
    except Exception as e:
        print(f"  [lock?] {p.name}: {type(e).__name__}: {e}")
    # copy (with wal)
    dst = TMP / (p.stem + "_copy_for_agent03.duckdb")
    try:
        shutil.copy2(p, dst)
        if Path(str(p) + "-wal").exists():
            shutil.copy2(str(p) + "-wal", str(dst) + "-wal")
    except Exception as e:
        print(f"  [copy failed] {p}: {e}")
        return None, None, False
    try:
        con = duckdb.connect(str(dst), read_only=True)
        return con, str(dst), True
    except Exception as e:
        print(f"  [copy open failed] {dst}: {type(e).__name__}: {e}")
        return None, None, False


def q(con, sql, params=None):
    try:
        return con.execute(sql, params or []).fetchall()
    except Exception as e:
        print(f"  QUERY FAIL: {sql[:120]} -> {e}")
        return []


for p in TARGETS:
    if not p.exists():
        print(f"== {p.name}: MISSING")
        continue
    print(f"\n===== {p.relative_to(ROOT)} ({p.stat().st_size:,} bytes) =====")
    con, used, copied = open_ro(p)
    if con is None:
        continue
    print(f"  opened: {used}  (copy={copied})")
    tabs = q(con, "SELECT table_name, table_type FROM information_schema.tables ORDER BY 1")
    print("  tables:", tabs)
    # per table column info for ohlcv-ish tables
    for tname, _ in tabs:
        cols = q(con, f'PRAGMA table_info("{tname}")')
        if not cols:
            continue
        colnames = [c[1] for c in cols]
        if "timestamp" in colnames and "symbol" in colnames:
            n = q(con, f'SELECT count(*) FROM "{tname}"')[0][0]
            print(f"  -- {tname}: rows={n:,}  cols={colnames}")
            mnmx = q(con, f'SELECT min(timestamp), max(timestamp), typeof(min(timestamp)), typeof(max(timestamp)) FROM "{tname}"')
            print(f"     min/max/typeof: {mnmx}")
            symtf = q(
                con,
                f'SELECT symbol, timeframe, count(*) n, min(timestamp) mn, max(timestamp) mx '
                f'FROM "{tname}" GROUP BY 1,2 ORDER BY 1,2',
            )
            for r in symtf:
                print(f"     {r[0]:<10} {str(r[1]):<8} n={r[2]:<10,} min={r[3]} max={r[4]}")
    con.close()

print("\nDONE")
