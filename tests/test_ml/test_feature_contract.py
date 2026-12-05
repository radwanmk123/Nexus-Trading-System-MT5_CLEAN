"""F1912/F1914 — عقد ترتيب الميزات بين التدريب والخدمة.

الخلل الذي كشفه التشغيل الحي (2026-12-05):
  ردّ ``/api/traders/status`` أظهر ``features_used: 42`` في الإشارة،
  بينما النموذج مدرَّب على 40 ميزة (MODEL_INPUT_FEATURE_NAMES_40).

السبب في ``MLTrader.predict``: عند غياب ``_feature_names`` كان الكود
يبني المتجه من ``list(features.values())`` — أي **ترتيب قاموس الوارد**.
وxgboost لا يتحقق من أسماء الأعمدة، فتمرّ المصفوفة بصمت ويحدث التنبؤ
على ميزات مُبدَّلة المواضع.

هذا أخطر من الفشل: النموذج يُصدر ثقة 0.68 مبنية على ميزات خاطئة،
ولا يظهر أي خطأ في السجل.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.nexus_ml.traders.ml_trader import (  # noqa: E402
    FeatureContractError,
    MLTrader,
)


def _fitted_trader(width: int = 40) -> MLTrader:
    """نموذج حقيقي مُدرَّب على عرض محدد من الميزات."""
    xgb = pytest.importorskip("xgboost")

    trader = MLTrader()
    rng = np.random.RandomState(7)
    X = rng.normal(size=(300, width))
    y = (X[:, 0] + X[:, 1] > 0).astype(int)

    model = xgb.XGBClassifier(n_estimators=5, max_depth=2, random_state=42)
    model._estimator_type = "classifier"
    model.fit(X, y)
    trader._dir_model = model
    trader._feature_names = [f"f{i:02d}" for i in range(width)]
    trader._is_fitted = True
    return trader


# ── 1. العرض المطابق يمر ─────────────────────────────────────────────────────

def test_matching_width_passes():
    trader = _fitted_trader(40)
    features = {f"f{i:02d}": 0.5 for i in range(40)}
    signal = trader.predict(features, symbol="XAUUSD")
    assert signal.features_used == 40
    assert signal.direction in ("BUY", "SELL", "NO_TRADE")


# ── 2. العرض المخالف يُرفض بدل المرور بصمت ──────────────────────────────────

def test_wider_dict_is_rejected_not_silently_passed():
    """42 ميزة لنموذج بـ40 — كان يمرّ بصمت ويُنتج تنبؤاً."""
    trader = _fitted_trader(40)
    features = {f"f{i:02d}": 0.5 for i in range(40)}
    features["extra_a"] = 1.0
    features["extra_b"] = 2.0

    # الأسماء المحفوظة تُحدد المتجه => العرض يبقى 40 (الأسماء الإضافية تُتجاهل)
    signal = trader.predict(features, symbol="XAUUSD")
    assert signal.features_used == 40, (
        "ميزات إضافية يجب ألا تُوسّع المتجه — الترتيب من التدريب لا من الوارد"
    )


def test_array_with_wrong_width_raises():
    """مصفوفة خام بعرض خاطئ يجب أن تفشل صراحةً."""
    trader = _fitted_trader(40)
    with pytest.raises(FeatureContractError) as exc:
        trader.predict(np.zeros((1, 42)))
    assert "FEATURE_WIDTH_MISMATCH" in str(exc.value)


def test_array_with_correct_width_passes():
    trader = _fitted_trader(40)
    signal = trader.predict(np.zeros((1, 40)))
    assert signal.features_used == 40


# ── 3. غياب الأسماء = رفض، لا تخمين ────────────────────────────────────────

def test_missing_feature_names_is_refused():
    """لا يجوز بناء المتجه من ترتيب قاموس الوارد."""
    trader = _fitted_trader(40)
    trader._feature_names = []  # محاكاة نقطة تحقق قديمة

    features = {f"f{i:02d}": 0.5 for i in range(40)}
    with pytest.raises(FeatureContractError) as exc:
        trader.predict(features, symbol="XAUUSD")
    assert "FEATURE_NAMES_MISSING" in str(exc.value)


# ── 4. الترتيب يُحترم حتى لو تغيّر ترتيب القاموس ────────────────────────────

def test_order_follows_training_not_dict_order():
    """إعادة ترتيب القاموس لا يجوز أن تغيّر المتجه."""
    trader = _fitted_trader(40)
    base = {f"f{i:02d}": float(i) for i in range(40)}
    shuffled = {k: base[k] for k in reversed(list(base))}

    a = trader._align_features(base)
    b = trader._align_features(shuffled)
    np.testing.assert_array_equal(a, b), (
        "ترتيب القاموس أثّر على المتجه — F1912/F1914 ما زال قائماً"
    )


# ── 5. الميزات الغائبة تُصفَّر ويُسجَّل ذلك ─────────────────────────────────

def test_missing_features_are_zero_filled_and_logged(caplog):
    trader = _fitted_trader(40)
    partial = {f"f{i:02d}": 1.0 for i in range(20)}  # نصف الميزات فقط

    with caplog.at_level("WARNING"):
        vec = trader._align_features(partial)

    assert vec.shape == (1, 40)
    assert vec[0, 25] == 0.0  # ميزة غائبة => صفر
    assert any("غائبة" in r.message or "missing" in r.message.lower()
               for r in caplog.records), "لم يُسجَّل تحذير الميزات الغائبة"


# ── 6. عرض النموذج يُقرأ من الموديل لا من التخمين ───────────────────────────

def test_expected_width_read_from_model():
    trader = _fitted_trader(40)
    assert trader._expected_width() == 40
