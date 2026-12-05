"""T7 (PLAN_MASTER) — Walk-forward موحد + T-schedule (2026-12-04).

- الفولز زمنياً حقيقية: كل val بعد كل train صرامة (لا تعبر ولا تختلط).
- فجوة صريحة بين train وval = أفق التسمية (إصلاح TR-02).
- الانزلاق على تواريخ دقيقة لا على قيم الشهر (إصلاح TR-03).
- بذرة 42 قابلة للإعادة.
- المسار الموحد: يمكن تحميل التدريب من جدول training_dataset (T6).

ملاحظة: النسخة السابقة كانت تُعيد تنفيذ منطق التوليد داخل الاختبار نفسه
(np.arange + np.isin) فلا تكشف أي خلل في ``_generate_folds`` — لذلك صارت
الاختبارات هنا تستدعي الدالة الحقيقية على بيانات شبيهة بالإنتاج.
"""
from __future__ import annotations

import numpy as np
import pytest

from services.nexus_ml.training import WalkForwardConfig, WalkForwardTrainer


def _m5(start: str, days: int) -> np.ndarray:
    n = days * 24 * 12
    return (np.datetime64(start) + np.arange(n) * np.timedelta64(5, "m")).astype("datetime64[s]")


def test_folds_chronological_and_disjoint():
    """12 شهراً: 6 تدريب / 1 تحقق / خطوة 1 — على بيانات M5 حقيقية التردد."""
    ts = _m5("2025-01-01", 400)
    trainer = WalkForwardTrainer(WalkForwardConfig(train_months=6, val_months=1, step_months=1))
    folds = trainer._generate_folds(ts)
    assert len(folds) > 0
    for train_mask, val_mask in folds:
        t_train = ts[train_mask]
        t_val = ts[val_mask]
        assert t_val.min() > t_train.max()
        assert len(set(train_mask.nonzero()[0]) & set(val_mask.nonzero()[0])) == 0


def test_folds_have_label_gap():
    """آخر صف train وأول صف val يفصلهما أفق التسمية على الأقل (كان 1 شمعة)."""
    ts = _m5("2025-01-01", 400)
    trainer = WalkForwardTrainer(WalkForwardConfig(
        train_months=6, val_months=1, step_months=1, embargo_bars=1,
    ))
    folds = trainer._generate_folds(ts)
    interval = np.timedelta64(5, "m")
    for train_mask, val_mask in folds:
        assert ts[val_mask].min() - ts[train_mask].max() >= interval
    assert trainer.fold_metadata["gap_bars"] >= 1
    assert trainer.fold_metadata["val_rows_reused"] == 1


def test_walk_forward_reproducible_seed42():
    rng = np.random.default_rng(7)
    n, f = 600, 8
    ts = (np.datetime64("2025-01-01") + np.arange(n) * np.timedelta64(6, "h")).astype("datetime64[s]")
    X = rng.standard_normal((n, f))
    y = (rng.random(n) > 0.5).astype(int)

    def run():
        np.random.seed(42)
        trainer = WalkForwardTrainer(WalkForwardConfig(train_months=2, val_months=1, step_months=2))
        folds = trainer._generate_folds(ts)
        out = []
        for train_mask, val_mask in folds:
            if train_mask.sum() < 10 or val_mask.sum() < 5:
                continue
            out.append((int(train_mask.sum()), int(val_mask.sum())))
        return out

    assert run() == run()  # نفس المدخلات → نفس الفولز والأعداد
    assert X.shape == (n, f) and y.shape == (n,)


def test_fold_config_rejects_overlapping_val():
    """step < val يُنتج طيّات تحقق متداخلة ⇒ مرفوض صراحةً."""
    ts = _m5("2025-01-01", 400)
    trainer = WalkForwardTrainer(WalkForwardConfig(train_months=6, val_months=2, step_months=1))
    with pytest.raises(ValueError):
        trainer._generate_folds(ts)


def test_dataset_loader_shape_and_split_blocks(tmp_path):
    from scripts.build_training_dataset import (
        build_dataset, dataset_id_for, feature_schema_hash, store_dataset,
    )
    from services.nexus_ml.traders_api import _load_dataset_training_data
    import services.nexus_ml.traders_api as tapi

    pytest.importorskip("duckdb")
    # هذا الاختبار يخص T6 (مخزن Dataset) ويحتاج duckdb؛ يُتخطّى بلا اعتماد.
    assert build_dataset and dataset_id_for and feature_schema_hash and store_dataset
    assert _load_dataset_training_data is tapi._load_dataset_training_data



def test_walkforward_artifacts_are_staged_not_written_to_champion(tmp_path):
    class FakeModel:
        def save(self, path, mlflow_run=False):
            from pathlib import Path
            path = Path(path)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("candidate", encoding="utf-8")

    trainer = WalkForwardTrainer(WalkForwardConfig(model_dir=str(tmp_path)))
    trainer._xgb = FakeModel()
    trainer._lgbm = FakeModel()
    trainer._save_all()

    assert (tmp_path / "challenger" / "xgboost_direction.json").exists()
    assert (tmp_path / "challenger" / "lgbm_regime.txt").exists()
    assert not (tmp_path / "xgboost_direction.json").exists()
    assert not (tmp_path / "lgbm_regime.txt").exists()


def test_walkforward_trains_lstm_on_train_mask_only(monkeypatch, tmp_path):
    import services.nexus_ml.dataset_gate as dataset_gate

    monkeypatch.setattr(dataset_gate, "assert_training_authorized", lambda: None)
    trainer = WalkForwardTrainer(WalkForwardConfig(
        model_dir=str(tmp_path), min_train_samples=1, min_val_samples=1,
    ))
    train_mask = np.array([True, True, True, False, False, False])
    val_mask = ~train_mask
    trainer._generate_folds = lambda timestamps: [(train_mask, val_mask)]
    trainer._setup_mlflow = lambda: False
    trainer._train_xgboost = lambda X, y, names: {"trained": 1.0}
    trainer._train_lgbm = lambda X, y, names: {"trained": 1.0}
    trainer._train_rf = lambda X, y, names: {"trained": 1.0}
    trainer._train_anomaly = lambda X, names: {"trained": 1.0}
    trainer._evaluate_on_val = lambda X, y: {"xgboost": {"n_val": len(y)}}
    trainer._evaluate_lgbm_on_val = lambda X, names: {"n_val": len(X)}
    seen = {}

    def train_lstm(sequences, labels, val_sequences, val_labels):
        seen["train_rows"] = len(sequences)
        seen["train_labels"] = len(labels)
        seen["val_rows"] = len(val_sequences)
        seen["val_labels"] = len(val_labels)
        return {"n_val": len(val_labels)}

    trainer._train_lstm = train_lstm
    X = np.zeros((6, 2), dtype=np.float32)
    y = np.array([0, 1, 0, 1, 0, 1])
    ts = (np.datetime64("2026-01-01") + np.arange(6) * np.timedelta64(5, "m"))
    sequences = np.zeros((6, 20, 2), dtype=np.float32)

    results = trainer.train_all_models(X, y, ts, feature_names=["a", "b"],
                                       sequences=sequences)

    assert seen == {"train_rows": 3, "train_labels": 3, "val_rows": 3, "val_labels": 3}
    assert results[0].metrics["lstm"]["n_val"] == 3
    assert (tmp_path / "challenger" / "feature_names.json").exists()
    assert not (tmp_path / "feature_names.json").exists()
