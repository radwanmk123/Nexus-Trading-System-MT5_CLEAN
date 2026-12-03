"""Agent 7 — inspect ohlcv/training datasets: month coverage, duplicates, ordering."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import duckdb
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

out: dict = {}

for db_name in ("training.duckdb", "nexus_ext.duckdb", "train_copy.duckdb"):
    p = ROOT / "data" / db_name
    if not p.exists():
        continue
    con = duckdb.connect(str(p), read_only=True)
    tables = [r[0] for r in con.execute("SHOW TABLES").fetchall()]
    info = {}
    for t in tables:
        try:
            cols = [r[1] for r in con.execute(f"DESCRIBE {t}").fetchall()]
            if "timestamp" not in cols:
                continue
            n = con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
            lo, hi = con.execute(f"SELECT min(timestamp), max(timestamp) FROM {t}").fetchone()
            info[t] = {"n": n, "min": str(lo), "max": str(hi), "cols": cols}
        except Exception as e:  # noqa: BLE001
            info[t] = {"error": str(e)}
    con.close()
    out[db_name] = info

report = {"databases": out}
Path("_diag_tmp/agent07_db_inventory.json").write_text(json.dumps(report, indent=2, default=str))
print(json.dumps(out, indent=2, default=str)[:6000])
