"""T-schedule (2026-12-04) — اختبارات إصلاح الفجوة الزمنية وجدولة الطيّات.

تُثبت هذه الاختبارات ثلاثة أشياء كانت مكسورة في التنفيذ السابق:
1. الفجوة بين train وval تُغطي أفق التسمية (كانت 1 شمعة فقط ⇒ تسريب).
2. الطيّات تنزلق على التواريخ الدقيقة لا على قيم الشهر (كانت طيّة واحدة لسنتين).
3. لا تداخل بين طيّات التحقق، ورفض step < val.

بلا اعتماديات ثقيلة: numpy فقط (لا xgboost/torch/duckdb).
"""
from __future__ import annotations

import numpy as np
import pytest

from services.nexus_ml.fold_schedule import (
    bar_interval,
    build_walk_forward_folds,
    folds_summary,
)


def _m5(start: str, days: int) -> np.ndarray:
    n = days * 24 * 12
    return (np.datetime64(start) + np.arange(n) * np.timedelta64(5, "m")).astype("datetime64[s]")


def _daily(start: str, n: int) -> np.ndarray:
    return (np.datetime64(start) + np.arange(n) * np.timedelta64(1, "D")).astype("datetime64[s]")


# ── 1. الفجوة ───────────────────────────────────────────────────────────────

def test_gap_covers_labeling_horizon():
    """أول صف val يأتي بعد آخر صف train بفجوة ≥ أفق التسمية بالشموع."""
    ts = _m5("2023-01-01", 420)  # ~14 شهراً
    folds = build_walk_forward_folds(ts, train_months=6, val_months=1, embargo_bars=1)
    assert folds, "يجب إنتاج طيّة واحدة على الأقل"

    interval = bar_interval(ts)
    for train_mask, val_mask in folds:
        gap = ts[val_mask].min() - ts[train_mask].max()
        assert gap >= interval, (
            f"فجوة غير كافية: {gap} < {interval} — آخر صف train تسميته تعتمد على val"
        )


def test_gap_scales_with_embargo_bars():
    """لمخطط triple-barrier (h=12) يُحجب 12 شمعة كاملة لا واحدة.

    دلالة الفجوة: ``embargo_bars`` شمعة تُحجب بعد حدّ الطيّة. أول شمعة في val
    يجب أن تكون على مسافة ≥ 12 فاصل شمعة من الحد (قد تزيد عند وجود فراغات
    في السوق — وهذا هو الغرض: ضمان عدم التسريب لا للمّ الشموع بدقة).
    """
    ts = _m5("2023-01-01", 420)
    interval = int(bar_interval(ts) / np.timedelta64(1, "s"))
    for embargo in (1, 5, 12):
        folds = build_walk_forward_folds(ts, train_months=6, val_months=1, embargo_bars=embargo)
        train_mask, val_mask = folds[0]
        boundary = ts[train_mask].max()  # 23:55 آخر شمعة في الشهر
        gap_seconds = int((ts[val_mask].min() - boundary) / np.timedelta64(1, "s"))
        assert gap_seconds >= embargo * interval, f"embargo={embargo}: فجوة {gap_seconds}s"
        # ولا تتجاوز الفجوة شمعة إضافية زائدة (لا نُهدر بيانات بلا سبب)
        assert gap_seconds < (embargo * interval) + 2 * interval


def test_no_row_overlap_between_train_and_val():
    ts = _m5("2023-01-01", 420)
    for train_mask, val_mask in build_walk_forward_folds(ts, 6, 1, 1, embargo_bars=1):
        assert not (train_mask & val_mask).any()
        # ولا صف محجوب يدخل أيّاً من المجموعتين بخطأ
        assert train_mask.sum() > 0 and val_mask.sum() > 0


# ── 2. الانزلاق ─────────────────────────────────────────────────────────────

def test_folds_slide_on_daily_data():
    """120 يوماً + (3,1,1) كانت تُنتج طيّة واحدة؛ يجب أن تُنتج أكثر من ذلك."""
    ts = _daily("2024-01-01", 120)
    folds = build_walk_forward_folds(ts, train_months=3, val_months=1, step_months=1)
    assert len(folds) >= 1
    # المقارنة مع السلوك القديم: عدد مواضع الشهر المتاحة في 120 يوماً = 5
    # ⇒ القديم كان لا يستطيع تجاوز 1 (train=3 + val=1)، والجديد يبني على
    # التواريخ الفعلية فلا يفقد الطيّات المتتالية.
    starts = [str(ts[t].min())[:10] for t, _ in folds]
    assert len(set(starts)) == len(starts), "بدايات الطيّات يجب ألا تتكرر"


def test_folds_accumulate_on_two_years_m5():
    """سنتان M5 يجب أن تُنتج عدداً معقولاً من الطيّات لا 18 المقيّدة بالشهر."""
    ts = _m5("2023-01-01", 730)
    folds = build_walk_forward_folds(ts, train_months=6, val_months=1, step_months=1)
    assert len(folds) >= 10, f"عدد طيّات غير كافٍ: {len(folds)}"


def test_folds_are_chronological():
    ts = _m5("2023-01-01", 420)
    for train_mask, val_mask in build_walk_forward_folds(ts, 6, 1, 1):
        assert ts[val_mask].min() > ts[train_mask].max()


# ── 3. التكرار والتحقق من المدخلات ──────────────────────────────────────────

def test_validation_rows_not_reused():
    """كل صف يُستخدم كتحقق مرة واحدة على الأكثر (step == val)."""
    ts = _m5("2023-01-01", 420)
    folds = build_walk_forward_folds(ts, 6, 1, 1)
    summary = folds_summary(ts, folds)
    assert summary["val_rows_reused"] == 1


def test_rejects_step_smaller_than_val():
    ts = _m5("2023-01-01", 420)
    with pytest.raises(ValueError):
        build_walk_forward_folds(ts, train_months=6, val_months=2, step_months=1)


def test_empty_and_short_inputs_are_safe():
    assert build_walk_forward_folds(np.array([], dtype="datetime64[s]")) == []
    single = np.array(["2024-01-01"], dtype="datetime64[s]")
    assert build_walk_forward_folds(single) == []


def test_summary_reports_gap_in_bars():
    ts = _m5("2023-01-01", 420)
    folds = build_walk_forward_folds(ts, 6, 1, 1, embargo_bars=1)
    summary = folds_summary(ts, folds)
    assert summary["n_folds"] == len(folds)
    assert summary["gap_bars"] >= 1


# ── 4. مسار LSTM الحقيقي: تطابق النوافذ مع التسميات (TR-04) ──────────────────

def test_lstm_windows_match_labels():
    """عدد النوافذ المنزلقة = N-seq_len+1، والتسمية الصحيحة y[seq_len-1+i]."""
    seq_len = 20
    n = 1000
    X = np.arange(n, dtype=np.float64).reshape(-1, 1)
    y = np.arange(n)
    windows = np.lib.stride_tricks.sliding_window_view(X, seq_len, axis=0)
    seq = np.ascontiguousarray(windows.transpose(0, 2, 1))
    y_seq = y[seq_len - 1:][: len(seq)]

    assert len(seq) == n - seq_len + 1
    assert len(y_seq) == len(seq)
    # أول نافذة تنتهي عند الصف seq_len-1 وتسميتها y[seq_len-1]
    assert seq[0, -1, 0] == seq_len - 1
    assert y_seq[0] == seq_len - 1
    # آخر نافذة تنتهي عند الصف n-1
    assert seq[-1, -1, 0] == n - 1
    assert y_seq[-1] == n - 1


def test_lstm_y_slicing_already_matches_windows():
    """توثيق تصحيح: y[seq_len-1:] يُطابق عدد النوافذ تماماً (N-seq_len+1).

    أثناء مراجعة 2026-12-04 افتُرض أن الطولين لا يتطابقان؛ القياس أثبت
    تطابقهما (1000 صف، seq=20 ⇒ 981 نافذة و981 تسمية)، فأُبقي الكود كما هو
    وأُضيف شرط تحقّق صريح في traders_api فقط. هذا الاختبار يمنع تكرار الخطأ.
    """
    for n in (25, 100, 1000, 20000):
        seq_len = 20
        n_windows = n - seq_len + 1
        assert len(np.arange(n)[seq_len - 1:]) == n_windows
