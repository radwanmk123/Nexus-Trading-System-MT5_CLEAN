"""F1367 / F1048 / F1304 — Early Stopping الحقيقي ومقاييس خارج العينة.

الخلل الأصلي (F1367): ``early_stopping_rounds`` كان يُقرأ من البارامترات
ويُخزَّن في ``self._early_stopping_rounds``، لكنه **لا يُمرَّر إلى fit()**
إطلاقاً. النتيجة: التوقيت المبكر كان معلناً في الإعداد وغير مُنفَّذ.

الخلل الثاني (F1048 / F1304): الـfit النهائي كان يمرّر
``eval_set=[(X, y)]`` — أي يُوقف التدريب على نفس بيانات التدريب، ثم
تُسجَّل مقاييس داخل العينة كأنها أداء النموذج.

ملاحظة على الحارس: كل تدريب يمر عبر ``dataset_gate.guard`` الذي يرفض
العمل بلا Dataset معتمد (P0). الاختبارات هنا تُفوّض حزمة صريحة عبر
الواجهة الداخلية للبوابة — ولا تتجاوز الحارس. اختبار مستقل يُثبت أن
التدريب بلا تفويض يُرفض فعلاً.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.nexus_ml import dataset_gate as gate  # noqa: E402
from services.nexus_ml.models.xgboost_direction import XGBoostDirectionModel  # noqa: E402

pytest.importorskip("xgboost")


def _data(n: int = 400, seed: int = 7, n_features: int = 6):
    rng = np.random.default_rng(seed)
    X = rng.normal(size=(n, n_features))
    y = (X[:, 0] + 0.5 * X[:, 1] > 0).astype(int)
    return X, y


def _bundle(X, y) -> "gate.DatasetBundle":
    return gate.DatasetBundle(
        dataset_id="ds_test_es",
        X=X,
        y=y,
        ohlcv=np.zeros((len(y), 5), dtype=float),
        sample_weight=np.ones(len(y), dtype=float),
        timestamps=np.arange(len(y)),
        split=np.array(["train"] * len(y)),
        feature_names=[f"f{i}" for i in range(X.shape[1])],
        registry={},
        content_hash="deadbeef",
    )


@pytest.fixture
def authorized():
    """تفويض صريح عبر الواجهة الداخلية، ثم تنظيف بعده."""
    def _apply(X, y):
        gate.authorize(_bundle(X, y), _token=gate._AUTH_TOKEN)
        return gate.get_authorized_bundle()

    yield _apply
    gate.reset_authorization()


# ── 0. الحارس نفسه ───────────────────────────────────────────────────────────

def test_training_without_authorization_is_refused():
    """إثبات أن الحارس يعمل: لا تدريب بلا Dataset معتمد."""
    gate.reset_authorization()
    X, y = _data()
    model = XGBoostDirectionModel({"n_estimators": 10})
    with pytest.raises(gate.DatasetIdentityError) as exc:
        model.train(X, y, n_splits=2)
    assert exc.value.field == "training_authorization"


# ── 1. F1367 — التوقيت المبكر يُمرَّر فعلاً ──────────────────────────────────

def test_early_stopping_actually_triggers_on_folds(authorized):
    """F1367: لا يكفي وجود البارامتر — يجب أن يُوقف التدريب فعلاً.

    الأثر القابل للقياس: ``best_iteration`` أصغر من عدد الأشجار المطلوب
    داخل الطيّة، أي أن الحلقة توقفت قبل استنفاد n_estimators.
    """
    X, y = _data(n=500)
    authorized(X, y)
    model = XGBoostDirectionModel(
        {"n_estimators": 400, "early_stopping_rounds": 3, "learning_rate": 0.5}
    )

    captured = {}
    real_fit = model.model.fit

    captured["fold"] = []

    def spy(X_, y_, **kwargs):
        is_fold = len(X_) < len(X)
        real_fit(X_, y_, **kwargs)
        if is_fold:  # الـfit النهائي يُعطّل التوقيت عمداً — لا نقيسه
            captured["fold"].append({
                "best_iteration": getattr(model.model, "best_iteration", None),
                "configured": model.model.get_params().get("early_stopping_rounds"),
            })

    model.model.fit = spy
    model.train(X, y, n_splits=2)
    assert captured["fold"], "لا طيّات"

    for c in captured["fold"]:
        assert c["configured"] == 3, (
            "early_stopping_rounds غير مضبوط على الموديل في الطيّة — F1367"
        )
        assert c["best_iteration"] is not None, (
            "لا best_iteration — التوقيت المبكر لم يُنفَّذ فعلاً"
        )
        assert c["best_iteration"] < 400, "التدريب لم يتوقف مبكراً قط"


def test_zero_early_stopping_rounds_is_omitted_not_passed_as_zero(authorized):
    """القيمة 0 تعني الإيقاف التعطيل، لا تمرير 0 إلى xgboost."""
    X, y = _data()
    authorized(X, y)
    model = XGBoostDirectionModel({"n_estimators": 10, "early_stopping_rounds": 0})

    seen = []
    real_fit = model.model.fit

    def spy(X_, y_, **kwargs):
        seen.append(dict(kwargs))
        return real_fit(X_, y_, **kwargs)

    model.model.fit = spy
    model.train(X, y, n_splits=2)
    assert all("early_stopping_rounds" not in k for k in seen)


# ── 2. F1048 — الـfit النهائي بلا eval_set على بيانات التدريب ────────────────

def test_final_fit_passes_no_eval_set(authorized):
    X, y = _data()
    authorized(X, y)
    model = XGBoostDirectionModel({"n_estimators": 30, "early_stopping_rounds": 5})

    calls = []
    real_fit = model.model.fit

    def spy(X_, y_, **kwargs):
        calls.append({"n": len(X_), "kwargs": dict(kwargs)})
        return real_fit(X_, y_, **kwargs)

    model.model.fit = spy
    model.train(X, y, n_splits=3)

    final = [c for c in calls if c["n"] == len(X)]
    assert len(final) == 1, "يجب أن يكون هناك fit نهائي واحد على كل البيانات"
    assert "eval_set" not in final[0]["kwargs"], (
        "الـfit النهائي يمرر eval_set على بيانات التدريب نفسها — F1048"
    )
    # بعد الـfit النهائي يجب أن يكون التوقيت المبكر معطّلاً (لا eval_set)
    assert model.model.get_params().get("early_stopping_rounds") in (None, 0)


# ── 3. F1304 — المقاييس موسومة خارج العينة ──────────────────────────────────

def test_metrics_scope_is_out_of_fold(authorized):
    X, y = _data()
    authorized(X, y)
    model = XGBoostDirectionModel({"n_estimators": 20, "early_stopping_rounds": 5})
    model.train(X, y, n_splits=3)

    assert model._metrics_scope == "out_of_fold"
    assert model._cv_metrics == model._train_metrics
    assert model._train_metrics


def test_metrics_shape_and_range(authorized):
    X, y = _data()
    authorized(X, y)
    model = XGBoostDirectionModel({"n_estimators": 20, "early_stopping_rounds": 5})
    m = model.train(X, y, n_splits=3)

    assert set(m) == {"accuracy", "f1", "log_loss"}
    assert all(np.isfinite(v) for v in m.values())
    assert 0.0 <= m["accuracy"] <= 1.0


# ── 4. عدد الأشجار النهائي يُشتق من الطيّات ─────────────────────────────────

def test_final_estimator_count_derived_from_best_iteration(authorized):
    X, y = _data()
    authorized(X, y)
    model = XGBoostDirectionModel({"n_estimators": 200, "early_stopping_rounds": 10})
    model.train(X, y, n_splits=3)
    n_final = model.model.get_params()["n_estimators"]
    assert 1 <= n_final <= 200


def test_training_is_deterministic_with_fixed_seed(authorized):
    X, y = _data()
    ma = None
    for _ in range(2):
        authorized(X, y)
        m = XGBoostDirectionModel({"n_estimators": 15, "random_state": 42})
        cur = m.train(X, y, n_splits=3)
        if ma is None:
            ma = cur
        else:
            assert cur == pytest.approx(ma), "التدريب غير حتمي رغم تثبيت random_state"
