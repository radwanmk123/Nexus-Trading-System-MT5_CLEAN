"""Read-only probe of dataset_registry across candidate training DBs."""
from __future__ import annotations

import os
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[2]
DBS = [
    "data/training_v3_ticks.duckdb",
    "data/training_v2_utc.duckdb",
    "data/training_contract43.duckdb",
    "data/training.duckdb",
]

for db in DBS:
    path = ROOT / db
    if not path.exists():
        print(f"\n== {db}: missing ==")
        continue
    print(f"\n===== {db} =====")
    con = duckdb.connect(str(path), read_only=True)
    try:
        tables = {r[0] for r in con.execute("SHOW TABLES").fetchall()}
        print("tables:", sorted(tables))
        if "dataset_registry" not in tables:
            print("  no dataset_registry")
            continue
        cols = [r[0] for r in con.execute("DESCRIBE dataset_registry").fetchall()]
        print("registry columns:", cols)
        rows = con.execute("SELECT * FROM dataset_registry").fetchall()
        for r in rows:
            d = dict(zip(cols, r))
            keys = [k for k in ("dataset_id", "symbol", "timeframe", "n_rows", "status",
                                "approved_by", "approved_at", "feature_contract",
                                "model_input_contract", "ts_min", "ts_max", "db_path")
                    if k in d]
            print("  ", {k: d[k] for k in keys})
            print("   label_config:", d.get("label_config"))
    except Exception as exc:  # noqa: BLE001
        print("  error:", exc)
    finally:
        con.close()
