"""T-schedule (2026-12-04) — جدولة Walk-forward زمنية دقيقة مع فجوة تسمية صريحة.

سبب الوجود (إصلاح TR-02/TR-03 من مراجعة التدريب):
- التنفيذ السابق في ``training.py::_generate_folds`` كان يحوّل الزمن إلى
  ``datetime64[M]`` ثم يطابق الأشهر بـ``np.isin``. أثره:
    1) آخر صف في train وأول صف في val متجاوران زمنياً ⇒ لا فجوة تغطي أفق
       التسمية، فتسمية آخر صفوف train تعتمد على شموع داخل val (تسريب).
    2) مجموعة المواضع تُقاس بالشهر، فبيانات يومية/ساعية تعطي عدداً قليلاً من
       قيم الشهر ⇒ الانزلاق لا يحدث إلا كل 12 شهراً بيانات (طيّة واحدة لسنتين
       من M5 بعد التجميع الشهري في بعض الحالات).
- هذا الملف دالة نقية بلا اعتماديات ثقيلة (numpy فقط) لتكون قابلة للاختبار
  المباشر: لا xgboost ولا torch ولا duckdb.

العقد:
- الشرائح تُحسب بتوقيتات دقيقة ``datetime64[s]`` لا بأشهر مُقرَّبة.
- فجوة صريحة ``gap = embargo_bars × الفاصل الزمني الوسيط للشمعة`` تُدرج بين
  نهاية train وبداية val (purge/embargo).
- ``step_months < val_months`` مرفوض: يجعل طيّات التحقق متداخلة فتُحتسب
  الصفوف نفسها أكثر من مرة في التقييم.
"""
from __future__ import annotations

import numpy as np

DEFAULT_EMBARGO_BARS = 1  # أفق future1 في shared/label_contract.LABEL_HORIZONS_BARS


def bar_interval(timestamps: np.ndarray) -> np.timedelta64:
    """الفاصل الزمني الوسيط بين شمعتين متتاليتين (ثوانٍ)، بحد أدنى ثانية واحدة."""
    ts = np.asarray(timestamps, dtype="datetime64[s]")
    if ts.size < 2:
        return np.timedelta64(1, "s")
    diffs = np.diff(np.unique(ts)).astype("timedelta64[s]")
    diffs = diffs[diffs > np.timedelta64(0, "s")]
    if diffs.size == 0:
        return np.timedelta64(1, "s")
    return np.timedelta64(int(np.median(diffs.astype("int64"))), "s")


def _as_seconds(value: np.datetime64) -> np.datetime64:
    return np.datetime64(value, "s")


def build_walk_forward_folds(
    timestamps: np.ndarray,
    train_months: int = 6,
    val_months: int = 1,
    step_months: int = 1,
    embargo_bars: int = DEFAULT_EMBARGO_BARS,
) -> list[tuple[np.ndarray, np.ndarray]]:
    """طيّات walk-forward زمنية: كل val بعد كل train صرامةً مع فجوة صريحة.

    Parameters
    ----------
    timestamps : مصفوفة ``datetime64`` مرتبة زمنياً (تُعاد بنفس ترتيب الإدخال).
    train_months, val_months, step_months : أطوال الطيّة بالأشهر.
    embargo_bars : عدد الشموع المحجوبة بين train وval = أفق التسمية بالشموع.

    Returns
    -------
    list[(train_mask, val_mask)] — أقنعة بولية على نفس طول ``timestamps``.
    """
    ts = np.asarray(timestamps, dtype="datetime64[s]")
    if ts.ndim != 1 or ts.size < 2:
        return []
    if train_months < 1 or val_months < 1 or step_months < 1:
        raise ValueError("train_months/val_months/step_months يجب أن تكون ≥ 1")
    if step_months < val_months:
        raise ValueError(
            "step_months < val_months يُنتج طيّات تحقق متداخلة فتتكرر صفوف "
            f"التقييم (step={step_months}, val={val_months})"
        )
    if embargo_bars < 0:
        raise ValueError("embargo_bars لا يمكن أن يكون سالباً")

    interval_seconds = int(bar_interval(ts) / np.timedelta64(1, "s"))
    gap = np.timedelta64(int(embargo_bars) * max(interval_seconds, 1), "s")

    t_min, t_max = ts.min(), ts.max()
    start_month = t_min.astype("datetime64[M]")

    folds: list[tuple[np.ndarray, np.ndarray]] = []
    i = 0
    while True:
        tr_lo = _as_seconds(start_month + np.timedelta64(i, "M"))
        tr_hi = _as_seconds(start_month + np.timedelta64(i + train_months, "M"))
        va_lo = tr_hi + gap
        va_hi = _as_seconds(start_month + np.timedelta64(i + train_months + val_months, "M"))
        if va_lo > t_max:
            break
        train_mask = (ts >= tr_lo) & (ts < tr_hi)
        val_mask = (ts >= va_lo) & (ts < va_hi)
        if train_mask.any() and val_mask.any():
            folds.append((train_mask, val_mask))
        i += step_months
    return folds


def folds_summary(
    timestamps: np.ndarray,
    folds: list[tuple[np.ndarray, np.ndarray]],
) -> dict[str, object]:
    """بيانات وصفية للطيّات — تُسجَّل مع نتائج التدريب لتوثيق الفجوة فعلياً."""
    ts = np.asarray(timestamps, dtype="datetime64[s]")
    if not folds:
        return {"n_folds": 0, "gap_bars": None, "val_rows_reused": 0}
    first_train, first_val = folds[0]
    gap_seconds = float((ts[first_val].min() - ts[first_train].max()) / np.timedelta64(1, "s"))
    interval = float(bar_interval(ts) / np.timedelta64(1, "s")) or 1.0
    reuse = int(np.asarray([val for _, val in folds]).sum(axis=0).max())
    return {
        "n_folds": len(folds),
        "gap_seconds": gap_seconds,
        "gap_bars": round(gap_seconds / interval, 2),
        "val_rows_reused": reuse,  # 1 = لا تكرار لصفوف التحقق
        "first_train_end": str(ts[first_train].max()),
        "first_val_start": str(ts[first_val].min()),
    }
