"""Repair fake ``duration_s = 0`` rows in ``trades`` using real MT5 deal times.

Background
----------
The TRADE_CLOSE consumer used to store ``opened_at = closed_at = now`` whenever
a close event arrived without a usable ``opened_at``. That is not "a trade that
closed instantly" — it is *unknown* time. The broker's own deal history is
already in this database (``execution_journal_deals``: one IN deal, one OUT
deal per position), so the real holding time is recoverable without contacting
MT5.

What this script touches
------------------------
ONLY ``opened_at``, ``closed_at`` and ``duration_s`` on rows that are provably
degenerate (``duration_s = 0`` AND ``opened_at = closed_at``) AND for which the
journal contains both an IN and an OUT deal with distinct timestamps. Prices,
P&L, strategy, conviction and every other column are left untouched.

Usage
-----
    # read-only report of what would change (default)
    .venv\\Scripts\\python.exe scripts/repair_trade_times_from_journal.py

    # actually write the corrections (requires the stack to be stopped)
    .venv\\Scripts\\python.exe scripts/repair_trade_times_from_journal.py --apply

    # different database file
    .venv\\Scripts\\python.exe scripts/repair_trade_times_from_journal.py --db data/nexus.duckdb
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DEFAULT_DB = Path(os.getenv("NEXUS_DUCKDB_PATH", REPO / "data" / "nexus.duckdb"))

QUERY = """
SELECT t.id, t.symbol, t.side, t.strategy, t.duration_s,
       t.opened_at, t.closed_at, t.pnl_usd,
       (SELECT MIN(d.time) FROM execution_journal_deals d
         WHERE d.position_id = t.position_id
            OR (t.position_id IS NULL AND d.deal_ticket = t.deal_ticket)) AS j_open,
       (SELECT MAX(d.time) FROM execution_journal_deals d
         WHERE d.position_id = t.position_id
            OR (t.position_id IS NULL AND d.deal_ticket = t.deal_ticket)) AS j_close
FROM trades t
ORDER BY t.opened_at
"""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default=str(DEFAULT_DB), help="DuckDB file (default: data/nexus.duckdb)")
    ap.add_argument("--apply", action="store_true", help="write the corrections (default is dry-run)")
    args = ap.parse_args()

    db = Path(args.db)
    if not db.exists():
        print(f"ERROR: database not found: {db}")
        return 2

    import duckdb

    con = duckdb.connect(str(db), read_only=not args.apply)
    try:
        rows = con.execute(QUERY).fetchall()
        cols = [d[0] for d in con.description]
        records = [dict(zip(cols, r)) for r in rows]

        fixes = []
        for r in records:
            degenerate = (
                float(r["duration_s"] or 0) == 0.0
                and r["opened_at"] is not None
                and r["opened_at"] == r["closed_at"]
            )
            if not degenerate:
                continue
            if r["j_open"] is None or r["j_close"] is None:
                continue
            if r["j_open"] >= r["j_close"]:
                continue
            dur = (r["j_close"] - r["j_open"]).total_seconds()
            if dur <= 0:
                continue
            fixes.append({**r, "new_opened": r["j_open"], "new_closed": r["j_close"], "new_dur": dur})

        print(f"database : {db}")
        print(f"mode     : {'APPLY' if args.apply else 'DRY-RUN (read-only)'}")
        print(f"trades   : {len(records)}")
        print(f"repairable: {len(fixes)}\n")

        if not fixes:
            print("Nothing to repair — every zero-duration row lacks broker deal times.")
            return 0

        hdr = f"{'id':>10} {'strategy':<10} {'side':<5} {'old_dur':>9} {'new_dur':>9} {'new_hold':>10} {'pnl':>9}"
        print(hdr)
        print("-" * len(hdr))
        for f in fixes:
            print(f"{str(f['id'])[:10]:>10} {str(f['strategy'])[:10]:<10} {str(f['side'])[:5]:<5} "
                  f"{float(f['duration_s'] or 0):9.1f} {f['new_dur']:9.1f} "
                  f"{_hm(f['new_dur']):>10} {float(f['pnl_usd'] or 0):9.2f}")

        if not args.apply:
            print("\nDry-run only. Re-run with --apply to write these 3 columns.")
            return 0

        with con.cursor() as cur:
            for f in fixes:
                cur.execute(
                    "UPDATE trades SET opened_at = ?, closed_at = ?, duration_s = ? WHERE id = ?",
                    (f["new_opened"], f["new_closed"], f["new_dur"], f["id"]),
                )
        print(f"\nApplied {len(fixes)} corrections.")

        still = con.execute(
            "SELECT COUNT(*) FROM trades WHERE duration_s = 0 AND opened_at = closed_at"
        ).fetchone()[0]
        print(f"Remaining zero-duration rows (no broker deal history): {still}")
        return 0
    finally:
        con.close()


def _hm(seconds: float) -> str:
    m, s = divmod(int(round(seconds)), 60)
    h, m = divmod(m, 60)
    return f"{h}h{m:02d}m" if h else f"{m}m{s:02d}s"


if __name__ == "__main__":
    sys.exit(main())
