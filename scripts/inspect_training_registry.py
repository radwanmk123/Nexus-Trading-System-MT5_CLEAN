"""Read-only diagnostic for training_dataset rows and dataset_registry state.

This tool never writes, registers, approves, rebuilds, or deletes datasets.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from shared.training_paths import training_db_path


def inspect(db_path: str) -> dict:
    import duckdb

    path = Path(db_path)
    if not path.is_file():
        return {"status": "database_missing", "database": str(path), "datasets": []}

    con = duckdb.connect(str(path), read_only=True)
    try:
        tables = {row[0] for row in con.execute("SHOW TABLES").fetchall()}
        if "training_dataset" not in tables:
            return {
                "status": "training_dataset_missing",
                "database": str(path),
                "datasets": [],
            }

        columns = {
            row[0] for row in con.execute("DESCRIBE training_dataset").fetchall()
        }
        required = {
            "dataset_id", "timestamp", "split", "schema_version",
            "feature_schema_hash", "data_source",
        }
        missing = sorted(required - columns)
        if missing:
            return {
                "status": "training_dataset_schema_incompatible",
                "database": str(path),
                "missing_columns": missing,
                "datasets": [],
            }

        summaries = con.execute("""
            SELECT dataset_id, COUNT(*) AS row_count,
                   MIN(timestamp) AS min_ts, MAX(timestamp) AS max_ts,
                   MIN(schema_version) AS schema_version,
                   string_agg(DISTINCT feature_schema_hash, ',') AS feature_hashes,
                   string_agg(DISTINCT data_source, ',') AS data_sources
            FROM training_dataset
            GROUP BY dataset_id
            ORDER BY MAX(timestamp) DESC
        """).fetchall()

        registry_exists = "dataset_registry" in tables
        registry = {}
        if registry_exists:
            reg_cols = {
                row[0] for row in con.execute("DESCRIBE dataset_registry").fetchall()
            }
            if {"dataset_id", "dataset_status", "approved_by", "approved_at"} <= reg_cols:
                for row in con.execute("""
                    SELECT dataset_id, dataset_status, approved_by, approved_at
                    FROM dataset_registry
                """).fetchall():
                    registry[row[0]] = {
                        "status": row[1],
                        "approved_by": row[2],
                        "approved_at": str(row[3]) if row[3] is not None else None,
                    }

        datasets = []
        for dsid, count, lo, hi, schema, hashes, sources in summaries:
            split_counts = {
                row[0]: int(row[1])
                for row in con.execute("""
                    SELECT split, COUNT(*) FROM training_dataset
                    WHERE dataset_id=? GROUP BY split
                """, [dsid]).fetchall()
            }
            datasets.append({
                "dataset_id": dsid,
                "rows": int(count),
                "min_ts": str(lo),
                "max_ts": str(hi),
                "schema_version": int(schema),
                "feature_hashes": hashes,
                "data_sources": sources,
                "split_counts": split_counts,
                "registry": registry.get(dsid, {
                    "status": "no_registry_row" if registry_exists else "registry_table_missing",
                    "approved_by": None,
                    "approved_at": None,
                }),
            })

        return {
            "status": "ok",
            "database": str(path.resolve()),
            "registry_table_exists": registry_exists,
            "datasets": datasets,
        }
    finally:
        con.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--db", default=None,
        help="Training DuckDB path (default: shared.training_paths.training_db_path())",
    )
    args = parser.parse_args()
    result = inspect(training_db_path(args.db))
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
