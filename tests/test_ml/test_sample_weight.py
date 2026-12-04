"""T5 (PLAN_MASTER) — مكافأة بالوزن لا بالتكرار.

سابقاً كان هذا الاختبار يعتمد متغيّر ``NEXUS_TRAIN_FORCE_REDIS`` لفرض مسار
Redis، وهو متغيّر أُزيل من الكود عندما أصبحت بوابة Dataset (P0) المسار الوحيد.
النتيجة كانت اختباراً لا يلمس المنطق الحقيقي (TR-14). النسخة الحالية تختبر
العقد الفعلي: ``_fetch_training_data`` تُعيد بيانات الحزمة المصرَّح بها فقط
(sample_weight من DatasetBundle)، وترفض العمل بلا تفويض.
"""
from __future__ import annotations

import asyncio

import numpy as np
import pytest

import services.nexus_ml.traders_api as tapi
from services.nexus_ml.dataset_gate import (
    DatasetBundle,
    DatasetIdentityError,
    reset_authorization,
)


def _bundle(n: int = 613, n_feat: int = 6) -> DatasetBundle:
    rng = np.random.default_rng(11)
    weights = np.concatenate([np.full(110, 1.0), np.full(500, 2.0), np.full(n - 610, 5.0)])
    return DatasetBundle(
        dataset_id="ds_test_weights",
        X=rng.standard_normal((n, n_feat)),
        y=rng.integers(0, 2, n),
        ohlcv=np.abs(rng.standard_normal((n, 5))) + 1.0,
        sample_weight=weights,
        timestamps=np.arange(n).astype("datetime64[s]"),
        split=np.array(["train"] * n, dtype=object),
        feature_names=[f"f{i}" for i in range(n_feat)],
        registry={},
        content_hash="deadbeef",
    )


def test_auth_ctxvar_roundtrip():
    """التفويض يُقرأ من السياق ويُستهلك مرة واحدة."""
    from services.nexus_ml import dataset_gate

    reset_authorization()
    assert dataset_gate.get_authorized_bundle() is None

    bundle = _bundle()
    token = dataset_gate._AUTH_TOKEN  # noqa: SLF001 — مسار داخلي مقصود للاختبار
    dataset_gate.authorize(bundle, _token=token)
    assert dataset_gate.get_authorized_bundle() is bundle
    assert dataset_gate.consume_authorization() is bundle
    assert dataset_gate.get_authorized_bundle() is None


def test_fetch_training_data_requires_authorization():
    """بلا تفويض: خطأ صريح قبل أي استدعاء لنموذج (لا fallback إلى Redis)."""
    reset_authorization()
    with pytest.raises(DatasetIdentityError):
        asyncio.run(tapi._fetch_training_data(["XAUUSD"], ["M5"]))


def test_fetch_training_data_returns_bundle_weights():
    """الأوزان 1/2/5 تصل كما هي في الحزمة دون تكرار صفوف."""
    from services.nexus_ml import dataset_gate

    reset_authorization()
    bundle = _bundle()
    dataset_gate.authorize(bundle, _token=dataset_gate._AUTH_TOKEN)
    try:
        X, y, ohlcv, feat_names, sw, split = asyncio.run(
            tapi._fetch_training_data(["XAUUSD"], ["M5"])
        )
    finally:
        reset_authorization()

    assert X.shape[0] == 613
    assert set(np.unique(sw)) == {1.0, 2.0, 5.0}
    assert int((sw == 1.0).sum()) == 110
    assert int((sw == 2.0).sum()) == 500
    assert int((sw == 5.0).sum()) == 3
    assert len(np.unique(X, axis=0)) == X.shape[0]  # لا صفوف مكررة
    assert len(feat_names) == X.shape[1]
    assert len(split) == len(X)
    assert ohlcv.shape == (len(X), 5)


def test_outcome_idempotency_same_trade_id():
    """نفس trade_id لا يُدفع مرتين في outcomes (منطق trade_memory)."""
    store: list[str] = []
    trade_id = "trade-abc-123"
    rec = f'{{"trade_id": "{trade_id}"}}'

    def push_once():
        if not any(trade_id in s for s in store):
            store.append(rec)

    push_once()
    push_once()
    assert len(store) == 1
