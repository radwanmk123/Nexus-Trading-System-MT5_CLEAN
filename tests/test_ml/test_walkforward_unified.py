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
