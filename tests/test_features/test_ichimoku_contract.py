"""تثبيت عقد ichimoku ضد تغيّر مكتبة pandas-ta (F1937)."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _frame(n: int = 150):
    rng = np.random.RandomState(0)
    close = 2000 + np.cumsum(rng.randn(n))
    return pd.DataFrame({
        "high": close + 2, "low": close - 2, "close": close,
    })


def test_all_four_ichimoku_columns_are_populated():
    """الأعمدة الأربعة تُسند — لا عمود مفقود بسبب تغيير أسماء أو إرجاع."""
    from services.nexus_features.indicators import calculate_ichimoku

    out = calculate_ichimoku(_frame())
    for col in ("ichi_conversion", "ichi_base", "ichi_span_a", "ichi_span_b"):
        assert col in out.columns, f"عمود مفقود: {col}"
        assert out[col].notna().sum() > 0, f"عمود فارغ: {col}"


def test_raises_no_deprecation_warning():
    """لا يعتمد على السلوك المُعلَن للإزالة."""
    import warnings
    from services.nexus_features.indicators import calculate_ichimoku

    with warnings.catch_warnings():
        warnings.simplefilter("error", DeprecationWarning)
        out = calculate_ichimoku(_frame())
    assert "ichi_conversion" in out.columns


def test_semantic_mapping_not_positional():
    """الإسناد بالمعنى (ITS/ISA/ISB) لا بترتيب الأعمدة."""
    from services.nexus_features.indicators import calculate_ichimoku

    out = calculate_ichimoku(_frame())
    # conversion (9) أسرع استجابة من base (26): تبدأ أبكر => قيم غير فارغة أكثر
    n_conv = out["ichi_conversion"].notna().sum()
    n_base = out["ichi_base"].notna().sum()
    assert n_conv > n_base, "conversion يجب أن يبدأ قبل base (9 < 26)"


def test_short_frame_does_not_crash():
    from services.nexus_features.indicators import calculate_ichimoku

    short = pd.DataFrame({
        "high": [1.0, 2.0, 3.0], "low": [0.5, 1.5, 2.5], "close": [1.0, 2.0, 3.0],
    })
    out = calculate_ichimoku(short)  # لا يرفع
    assert isinstance(out, pd.DataFrame)
