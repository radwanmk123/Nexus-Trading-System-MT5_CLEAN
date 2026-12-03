"""Agent 3 retry — raw data coverage diagnostics (READ-ONLY + copies)."""
import json, shutil, sys, traceback
from pathlib import Path

import duckdb

ROOT = Path(r"D:\Nexus-Trading-System-MT5_CLEAN")
TMP = ROOT / "_diag_tmp"
TMP.mkdir(exist_ok=True)

RESULTS = []

def log(*a):
    print(*a, flush=True)

def open_ro(p: Path):
    try:
        con = duckdb.connect(str(p), read_only=True)
        return con, str(p), False
    except Exception as e:
        log(f"  [lock?] {p.name}: {type(e).__name__}: {e}")
    dst = TMP / (p.stem + "_copy_for_agent03.duckdb")
    try:
        shutil.copyfile(p, dst)
        if Path(str(p) + "-wal").exists():
            shutil.copyfile(str(p) + "-wal", str(dst) + "-wal")
    except Exception as e:
        log(f"  [copy failed] {p}: {e}")
        return None, None, False
    try:
        con = duckdb.connect(str(dst), read_only=True)
        return con, str(dst), True
    except Exception as e:
        log(f"  [copy open failed] {dst}: {type(e).__name__}: {e}")
        return None, None, False

def q(con, sql, params=None):
    try:
        return con.execute(sql, params or []).fetchall()
    except Exception as e:
        log(f"  QUERY FAIL: {sql[:150]} -> {e}")
        return []

def months_between(mn, mx):
    """return sorted list of month starts (first day) between mn and mx inclusive"""
    out = []
    y, m = mn.year, mn.month
    while (y, m) <= (mx.year, mx.month):
        out.append(f"{y:04d}-{m:02d}")
        m += 1
        if m > 12:
            m = 1
            y += 1
    return out

def month_gaps(con, sym, tf, ts_col="timestamp"):
    rows = q(con, f'SELECT DISTINCT strftime(timestamp AT TIME ZONE ?, ?, \'YYYY-MM\') AS ym FROM ohlcv WHERE symbol=? AND timeframe=? ORDER BY 1', ["UTC", sym, tf])
    return rows

def probe_db(path: Path, label: str):
    log(f"\n===== {path.relative_to(ROOT)} ({path.stat().st_size:,} bytes) =====")
    con, used, copied = open_ro(path)
    if con is None:
        log(f"  !! could not open: {used}")
        return
    log(f"  opened: {used}  (copy={copied})")
    tabs = q(con, "SELECT table_name, table_type FROM information_schema.tables ORDER BY 1")
    log(f"  tables: {tabs}")
    for (tname, _tt) in tabs:
        cols = q(con, f'PRAGMA table_info("{tname}")')
        if not cols:
            continue
        colnames = [c[1] for c in cols]
        log(f"  -- {tname}: cols={colnames}")
        if "timestamp" in colnames and "symbol" in colnames and "timeframe" in colnames:
            n = q(con, f'SELECT count(*) FROM "{tname}"')[0][0]
            log(f"     rows={n:,}")
            mnmx = q(con, f'SELECT min(timestamp), max(timestamp), typeof(min(timestamp)), typeof(max(timestamp)) FROM "{tname}"')
            log(f"     min/max/typeof: {mnmx}")
            symtf = q(con, f'SELECT symbol, timeframe, count(*) n, min(timestamp) mn, max(timestamp) mx FROM "{tname}" GROUP BY 1,2 ORDER BY 1,2')
            for r in symtf:
                log(f"     {str(r[0]):<10} {str(r[1]):<8} n={r[2]:<10,} min={r[3]} max={r[4]}")
    con.close()

for p in [ROOT / "data" / "nexus.duckdb", ROOT / "data" / "training.duckdb", ROOT / "data" / "train_copy.duckdb", ROOT / "data" / "backups" / "pre_T14" / "nexus.duckdb", ROOT / "data" / "backups" / "pre_T14" / "train_copy.duckdb", ROOT / "data" / "nexus_ext.duckdb"]:
    if not p.exists():
        log(f"\n===== {p.relative_to(ROOT)}: MISSING")
        continue
    probe_db(p, p.name)

# ---- detailed ohlcv coverage checks on train_copy + copies ----
log("\n############ DETAILED OHLVC COVERAGE CHECKS ############")
for dbp in [ROOT / "data" / "train_copy.duckdb", ROOT / "data" / "backups" / "pre_T14" / "nexus.duckdb", TMP / "nexus_copy_for_agent03.duckdb"]:
    if not dbp.exists():
        log(f"skip {dbp}")
        continue
    con, used, copied = open_ro(dbp)
    if con is None:
        continue
    log(f"\n--- detailed: {dbp.name} (copy={copied}) ---")
    tabs = q(con, "SELECT table_name FROM information_schema.tables")
    for (t,) in tabs:
        cols = q(con, f'PRAGMA table_info("{t}")')
        cn = [c[1] for c in cols]
        if "timestamp" in cn and "symbol" in cn and "timeframe" in cn and "open" in cn:
            n = q(con, f'SELECT count(*) FROM "{t}"')[0][0]
            log(f"  {t}: rows={n:,}")
            for (sym, tf) in q(con, f'SELECT DISTINCT symbol, timeframe FROM "{t}" ORDER BY 1,2'):
                rows = q(con, f'SELECT min(timestamp) mn, max(timestamp) mx, count(DISTINCT timestamp) nd, count(*) n FROM "{t}" WHERE symbol=? AND timeframe=?', [sym, tf])
                mn, mx, nd, n_ = rows[0]
                log(f"    {sym} {tf}: n={n_:,} distinct_ts={nd:,} min={mn} max={mx}")
                # month gap check
                ym_rows = q(con, f"SELECT DISTINCT strftime(timestamp AT TIME ZONE 'UTC', '%Y-%m') AS ym FROM \"{t}\" WHERE symbol=? AND timeframe=? ORDER BY 1", [sym, tf])
                yms = [r[0] for r in ym_rows]
                allm = []
                y, m = mn.year, mn.month
                while (y, m) <= (mx.year, mx.month):
                    allm.append(f"{y:04d}-{m:02d}")
                    m += 1
                    if m > 12:
                        m = 1; y += 1
                missing = [x for x in allm if x not in yms]
                if missing:
                    log(f"      !! MONTH GAPS for {sym} {tf}: {missing}")
    con.close()

log("\nDONE")
