"""Dashboard dataset discovery must expose only explicitly approved registry rows."""
from __future__ import annotations

import asyncio

import pytest

duckdb = pytest.importorskip("duckdb")


def _make_registry(path):
    con = duckdb.connect(str(path))
    con.execute("""
        CREATE TABLE dataset_registry (
            dataset_id VARCHAR,
            symbol VARCHAR,
            timeframe VARCHAR,
            dataset_status VARCHAR,
            dataset_row_count BIGINT,
            dataset_min_ts TIMESTAMP,
            dataset_max_ts TIMESTAMP,
            approved_by VARCHAR,
            approved_at TIMESTAMP
        )
    """)
    con.execute("""
        INSERT INTO dataset_registry VALUES
        ('ds_approved', 'XAUUSD', 'M5', 'approved', 1000,
         TIMESTAMP '2025-01-01 00:00:00', TIMESTAMP '2025-01-04 11:00:00',
         'owner', TIMESTAMP '2026-12-05 10:00:00'),
        ('ds_valid', 'XAUUSD', 'M5', 'valid', 2000,
         TIMESTAMP '2025-01-01 00:00:00', TIMESTAMP '2025-01-08 22:00:00',
         NULL, NULL),
        ('ds_other_tf', 'XAUUSD', 'H1', 'approved', 3000,
         TIMESTAMP '2025-01-01 00:00:00', TIMESTAMP '2025-03-05 00:00:00',
         'owner', TIMESTAMP '2026-12-05 09:00:00')
    """)
    con.close()


def test_dashboard_lists_only_approved_matching_datasets(tmp_path, monkeypatch):
    db = tmp_path / "training.duckdb"
    _make_registry(db)

    from services.nexus_ml import dataset_gate
    from services.nexus_ml.traders_api import list_approved_datasets

    monkeypatch.setattr(dataset_gate, "default_training_db", lambda: str(db))
    result = asyncio.run(list_approved_datasets(symbol="XAUUSD", timeframe="M5"))

    assert result["status"] == "ok"
    assert [row["dataset_id"] for row in result["datasets"]] == ["ds_approved"]
    assert result["datasets"][0]["dataset_row_count"] == 1000


def test_dashboard_reports_missing_registry_without_fallback(tmp_path, monkeypatch):
    db = tmp_path / "training.duckdb"
    con = duckdb.connect(str(db))
    con.execute("CREATE TABLE training_dataset (dataset_id VARCHAR)")
    con.close()

    from services.nexus_ml import dataset_gate
    from services.nexus_ml.traders_api import list_approved_datasets

    monkeypatch.setattr(dataset_gate, "default_training_db", lambda: str(db))
    result = asyncio.run(list_approved_datasets(symbol="XAUUSD", timeframe="M5"))

    assert result["status"] == "registry_missing"
    assert result["datasets"] == []
