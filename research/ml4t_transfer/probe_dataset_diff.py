"""Read-only: compare the deployed model's dataset with the approved dataset."""
from __future__ import annotations

from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[2]
KEYS = ("dataset_id", "dataset_status", "dataset_row_count", "dataset_min_ts", "dataset_max_ts",
        "feature_schema_hash", "content_hash", "horizon_bars", "label_config_hash",
        "train_start", "train_end", "val_start", "val_end", "test_start", "test_end",
        "approved_by", "approved_at", "superseded_by", "rejection_reason", "data_source",
        "source_database")


def show(db: str, ds: str, extra_sql: str | None = None) -> None:
    print(f"\n===== {db} :: {ds} =====")
    con = duckdb.connect(str(ROOT / db), read_only=True)
    try:
        cols = [r[0] for r in con.execute("DESCRIBE dataset_registry").fetchall()]
        row = con.execute("SELECT * FROM dataset_registry WHERE dataset_id = ?", [ds]).fetchone()
        if row is None:
            print("  not present")
            return
        d = dict(zip(cols, row))
        for k in KEYS:
            if k in d:
                print(f"  {k:26s} {d[k]}")
        mifn = d.get("model_input_feature_names_json")
        if mifn:
            import json
            names = json.loads(mifn)
            print(f"  model_input_features      {len(names)}")
        if extra_sql:
            print("  --", extra_sql)
            for r in con.execute(extra_sql).fetchall():
                print("   ", r)
    finally:
        con.close()


show("data/training_contract43.duckdb", "ds_2873c9c9c4f6c5bdc68ca862",
     "SELECT count(*), min(timestamp), max(timestamp) FROM training_dataset")
show("data/training_v3_ticks.duckdb", "ds_aeac0989781c07b48734354a",
     "SELECT count(*), min(timestamp), max(timestamp) FROM training_dataset")

# variance of the disputed features in each dataset
print("\n===== feature variance comparison =====")
for db in ("data/training_contract43.duckdb", "data/training_v3_ticks.duckdb"):
    con = duckdb.connect(str(ROOT / db), read_only=True)
    try:
        cols = {r[0] for r in con.execute("DESCRIBE training_dataset").fetchall()}
        want = [c for c in ("f_trend_strength", "f_trend_score", "f_tick_intensity",
                            "f_dxy_level", "f_spread_real") if c in cols]
        if not want:
            print(f"\n{db}: none of the disputed features exist")
            continue
        sel = ", ".join(
            f"stddev_samp({c}) AS sd_{c}, count({c}) - count(DISTINCT {c}) AS dupish_{c}"
            for c in want
        )
        r = con.execute(f"SELECT {sel} FROM training_dataset").fetchone()
        print(f"\n{db}:")
        for i, c in enumerate(want):
            print(f"  {c:22s} stddev={r[2*i]!r:24s}")
        print(f"  total rows: {con.execute('SELECT count(*) FROM training_dataset').fetchone()[0]}")
    finally:
        con.close()
