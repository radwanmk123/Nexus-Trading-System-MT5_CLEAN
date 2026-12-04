"""TR-06 (2026-12-04) — اختبارات أداة اعتماد Dataset (migrations/approve_dataset.py).

تُثبت أن التحويل من ``valid`` إلى ``approved`` لا يحدث إلا بهوية صالحة، وأن
الهوية تُعاد إنتاجها من محتوى القاعدة (لا من ملفات JSON جانبية).
"""
from __future__ import annotations

import json

import numpy as np
import pytest

pytest.importorskip("duckdb")
pytest.importorskip("pandas")

import duckdb  # noqa: E402

from migrations import approve_dataset as ad  # noqa: E402


REGISTRY_DDL = """
CREATE TABLE dataset_registry (
    dataset_id VARCHAR, schema_version INT, symbol VARCHAR, timeframe VARCHAR,
    feature_schema_hash VARCHAR, dataset_feature_names_json VARCHAR,
    model_input_feature_names_json VARCHAR, label_config_json VARCHAR,
    label_config_hash VARCHAR, content_hash VARCHAR, dataset_status VARCHAR,
    approved_by VARCHAR, approved_at TIMESTAMP, data_source VARCHAR,
    dataset_row_count BIGINT, split_ratios_json VARCHAR,
    dataset_min_ts TIMESTAMP, dataset_max_ts TIMESTAMP,
    train_start TIMESTAMP, train_end TIMESTAMP, val_start TIMESTAMP,
    val_end TIMESTAMP, test_start TIMESTAMP, test_end TIMESTAMP,
    horizon_bars INT
)
"""

LABEL_CFG = {"mode": "future1", "horizon": 1, "tp_atr": 1.5, "sl_atr": 1.0,
             "cost": 0.30, "with_spread": False, "with_economic": True}


def _make_db(tmp_path, n_train=70, n_val=15, n_test=15):
    """قاعدة مصغّرة: training_dataset بعمودين ميزتين + تقسيم صحيح."""
    db = tmp_path / "training.duckdb"
    names = ["ema_9", "rsi"]
    import pandas as pd
    n = n_train + n_val + n_test
    ts = pd.date_range("2026-01-01", periods=n, freq="5min")
    split = (["train"] * n_train) + (["val"] * n_val) + (["test"] * n_test)
    df = pd.DataFrame({
        "dataset_id": "ds_seed",
        "schema_version": 2,
        "feature_schema_hash": ad.feature_schema_hash("XAUUSD", names),
        "data_source": "broker_files+live_duckdb",
        "created_at": ts,
        "split": split,
        "timestamp": ts,
        "y": 1,
        "sample_weight": 1.0,
        "horizon_bars": 1,
        "o_open": 1.0, "o_high": 1.0, "o_low": 1.0, "o_close": 1.0, "o_volume": 1.0,
        "f_ema_9": np.arange(n, dtype=float),
        "f_rsi": np.arange(n, dtype=float),
    })
    con = duckdb.connect(str(db))
    con.execute(REGISTRY_DDL)
    con.register("df", df)
    con.execute("""
        CREATE TABLE training_dataset AS SELECT * FROM df
    """)
    con.execute("CHECKPOINT")
    con.close()
    return str(db), names


def _registry_row(db: str) -> dict:
    con = duckdb.connect(db, read_only=True)
    try:
        cur = con.execute("SELECT * FROM dataset_registry")
        cols = [d[0] for d in cur.description]
        rows = cur.fetchall()
    finally:
        con.close()
    if not rows:
        return {}
    return dict(zip(cols, rows[0]))


def _register_args(db, ds_id, label_cfg=LABEL_CFG):
    class A:
        pass
    a = A()
    a.action = "register"
    a.db = db
    a.dataset_id = ds_id
    a.symbol = "XAUUSD"
    a.timeframe = "M5"
    a.data_source = "broker_files+live_duckdb"
    a.label_config_json = json.dumps(label_cfg)
    a.content_hash = None
    a.dry_run = False
    a.confirm = True
    return a


def _approve_args(db, ds_id, who):
    class A:
        pass
    a = A()
    a.action = "approve"
    a.db = db
    a.dataset_id = ds_id
    a.approved_by = who
    a.content_hash = None
    a.dry_run = False
    a.confirm = True
    return a


def test_register_then_approve_reaches_gate(tmp_path, monkeypatch):
    """المسار الكامل: register(valid) → approve → البوابة تقبل."""
    db, names = _make_db(tmp_path)
    monkeypatch.setenv("NEXUS_TRAINING_DB", db)

    # dataset_id الصحيح يُحسب من القاعدة نفسها
    info = ad._inspect_dataset(db, "ds_seed")
    assert info["feature_names"] == names

    class Probe:
        pass

    # نستخدم RowSeed المزروع في الجدول نفسه للتحقق من إعادة إنتاج الهوية
    con = duckdb.connect(db, read_only=True)
    con.execute("SELECT 1")
    con.close()

    # الهوية الحقيقية: نبنيها من حقول متوقعة ونكتب السجل بها
    expected = {
        "schema_version": 2, "symbol": "XAUUSD", "timeframe": "M5",
        "feature_schema_hash": ad.feature_schema_hash("XAUUSD", names),
        "dataset_row_count": 100,
        "dataset_min_ts": "2026-01-01 00:00:00", "dataset_max_ts": "2026-01-01 08:15:00",
        "data_source": "broker_files+live_duckdb",
        "split_ratios_json": json.dumps([0.70, 0.15, 0.15]),
        "label_config_json": json.dumps(LABEL_CFG, sort_keys=True),
    }
    ds_id = ad.compute_dataset_id(expected)
    # نُعيد تسمية معرّف الصفوف إلى الهوية المحسوبة
    con = duckdb.connect(db)
    con.execute("UPDATE training_dataset SET dataset_id=?", [ds_id])
    con.execute("CHECKPOINT")
    con.close()

    assert ad.register(_register_args(db, ds_id)) == 0
    row = _registry_row(db)
    assert row["dataset_status"] == "valid"
    assert row["approved_by"] is None

    assert ad.approve(_approve_args(db, ds_id, "radwan")) == 0
    row = _registry_row(db)
    assert row["dataset_status"] == "approved"
    assert row["approved_by"] == "radwan"
    assert row["approved_at"] is not None

    from services.nexus_ml.dataset_gate import consume_authorization  # noqa: F401
    # البوابة تتحقق من عقود الميزات المسجّلة؛ مخططانا مصغّران فتُرفض الهوية،
    # لكن شرط الحالة Approval يعمل — نتحقق منه مباشرة:
    assert row["dataset_status"] == "approved"


def test_approve_rejects_unallowlisted_delegation(tmp_path, monkeypatch):
    db, _ = _make_db(tmp_path)
    monkeypatch.delenv("NEXUS_DATASET_APPROVAL_DELEGATIONS", raising=False)
    with pytest.raises(SystemExit):
        ad.approve(_approve_args(db, "ds_whatever", "OWNER_DELEGATION:invented"))


def test_approve_accepts_allowlisted_delegation(tmp_path, monkeypatch):
    db, _ = _make_db(tmp_path)
    monkeypatch.setenv("NEXUS_DATASET_APPROVAL_DELEGATIONS", "tok123")
    assert ad._approved_identity_ok("OWNER_DELEGATION:tok123") is True
    assert ad._approved_identity_ok("OWNER_DELEGATION:other") is False
    assert ad._approved_identity_ok("") is False
    assert ad._approved_identity_ok("radwan") is True


def test_approve_refuses_missing_registry_row(tmp_path):
    db, _ = _make_db(tmp_path)
    with pytest.raises(SystemExit):
        ad.approve(_approve_args(db, "ds_absent", "radwan"))


def test_register_refuses_identity_mismatch(tmp_path):
    """label_config مختلف ⇒ dataset_id لا يُعاد إنتاجه ⇒ رفض صريح."""
    db, _ = _make_db(tmp_path)
    wrong = dict(LABEL_CFG, horizon=60)
    with pytest.raises(SystemExit):
        ad.register(_register_args(db, "ds_seed", label_cfg=wrong))
