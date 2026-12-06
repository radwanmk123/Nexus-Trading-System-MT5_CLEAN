"""Provenance guard: an artifact must be explained by an approved dataset.

Regression guard for the 2026-12-06 edge audit finding: the deployed direction
model advertised a 40-input dataset, consumes 42 features, and predates that
dataset's approval by six days.
"""
from __future__ import annotations

import json

import duckdb
import pytest

from services.nexus_ml.model_provenance import (
    allow_unverified,
    lookup_registry,
    verify_model_metadata,
)

FEATURES_42 = [f"f{i}" for i in range(42)]
FEATURES_40 = [f"f{i}" for i in range(40)]


def _make_registry(path, rows):
    con = duckdb.connect(str(path))
    try:
        con.execute(
            "CREATE TABLE dataset_registry ("
            "dataset_id VARCHAR, dataset_status VARCHAR, "
            "model_input_feature_names_json VARCHAR)"
        )
        for row in rows:
            con.execute("INSERT INTO dataset_registry VALUES (?, ?, ?)", row)
    finally:
        con.close()


def _metadata(path, dataset_id):
    meta = path / "traders_metadata.json"
    meta.write_text(json.dumps({"dataset_id": dataset_id}), encoding="utf-8")
    return meta


def test_verified_when_dataset_is_approved_and_contract_matches(tmp_path):
    db = tmp_path / "t.duckdb"
    _make_registry(db, [("ds_ok", "approved", json.dumps(FEATURES_42))])
    meta = _metadata(tmp_path, "ds_ok")

    verdict = verify_model_metadata(meta, expected_feature_count=42, db_path=db)

    assert verdict.state == "verified"
    assert verdict.ok
    assert verdict.registry_features == 42


def test_rejected_on_contract_mismatch(tmp_path):
    db = tmp_path / "t.duckdb"
    _make_registry(db, [("ds_old", "approved", json.dumps(FEATURES_40))])
    meta = _metadata(tmp_path, "ds_old")

    verdict = verify_model_metadata(meta, expected_feature_count=42, db_path=db)

    assert verdict.state == "rejected"
    assert not verdict.ok
    assert "40" in verdict.reason and "42" in verdict.reason


def test_rejected_when_dataset_is_not_approved(tmp_path):
    db = tmp_path / "t.duckdb"
    _make_registry(db, [("ds_pending", "pending", json.dumps(FEATURES_42))])
    meta = _metadata(tmp_path, "ds_pending")

    verdict = verify_model_metadata(meta, expected_feature_count=42, db_path=db)

    assert verdict.state == "rejected"
    assert "pending" in verdict.reason


def test_rejected_when_dataset_is_unknown(tmp_path):
    db = tmp_path / "t.duckdb"
    _make_registry(db, [("ds_ok", "approved", json.dumps(FEATURES_42))])
    meta = _metadata(tmp_path, "ds_missing")

    verdict = verify_model_metadata(meta, expected_feature_count=42, db_path=db)

    assert verdict.state == "rejected"
    assert "not in the registry" in verdict.reason


def test_rejected_when_metadata_has_no_dataset_id(tmp_path):
    meta = tmp_path / "traders_metadata.json"
    meta.write_text(json.dumps({"trained_at": "2026-11-23"}), encoding="utf-8")

    verdict = verify_model_metadata(meta, db_path=tmp_path / "missing.duckdb")

    assert verdict.state == "rejected"
    assert "dataset_id" in verdict.reason


def test_unverifiable_when_registry_is_unreadable_fails_open(tmp_path):
    meta = _metadata(tmp_path, "ds_ok")

    verdict = verify_model_metadata(meta, db_path=tmp_path / "missing.duckdb")

    assert verdict.state == "unverifiable"
    assert verdict.ok  # unreadable registry is not evidence of bad provenance


def test_unverifiable_when_no_metadata(tmp_path):
    verdict = verify_model_metadata(tmp_path / "absent.json", db_path=tmp_path / "x.duckdb")

    assert verdict.state == "unverifiable"
    assert verdict.ok


def test_lookup_registry_returns_row(tmp_path):
    db = tmp_path / "t.duckdb"
    _make_registry(db, [("ds_ok", "approved", json.dumps(FEATURES_42))])

    row = lookup_registry("ds_ok", db_path=db)

    assert row is not None and row["dataset_status"] == "approved"


def test_allow_unverified_env(monkeypatch):
    monkeypatch.delenv("NEXUS_ALLOW_UNVERIFIED_MODELS", raising=False)
    assert allow_unverified() is False
    monkeypatch.setenv("NEXUS_ALLOW_UNVERIFIED_MODELS", "1")
    assert allow_unverified() is True
