"""Profit Factor: التمييز بين "غير معرَّف" و"صفر" (F-profit_factor، 2026-12-04).

الخلل الأصلي: كل المسارات كانت تُعيد 0.0 عندما لا توجد خسائر، فيظهر
win_rate=1.0 مع profit_factor=0.0 — أي "أداء كارثي" في حين أن الحقيقة
"لا بيانات كافية للحكم". والأسوأ: مسار GenAI كان يُعيد مجموع الأرباح
الخام كأنه نسبة (مثلاً 37.5 بدل "غير معرَّف").
"""

from __future__ import annotations

import pytest

from services.nexus_ml.champion_gate import GatePolicy, evaluate
from services.nexus_ml.traders.live_account_metrics import compute_live_metrics


def _trade(pnl: float, model: str = "automl") -> dict:
    """صفقة كاملة الترتيب — matches_model يتطلب وسم الإسناد."""
    return {
        "symbol": "XAUUSD",
        "direction": "BUY",
        "entry_price": 2600.0,
        "exit_price": 2600.0 + pnl,
        "pnl_usd": pnl,          # الاسم الذي يقرأه compute_live_metrics فعلاً
        "pnl_pips": pnl * 100.0,
        "strategy": model,
        "closed_at": "2026-12-01T00:00:00",
    }


# ── compute_live_metrics ─────────────────────────────────────────────────


def test_no_losses_gives_none_not_zero():
    """ربح بلا خسائر => None، لا صفر مضلّل."""
    m = compute_live_metrics([_trade(10.0), _trade(5.0)], "ml")
    assert m["profit_factor"] is None
    assert m["profit_factor_basis"] == "undefined_no_losses"
    # ونسبة النجاح تبقى صحيحة — التناقض المربك هو ما نُصلحه
    assert m["win_rate"] == 1.0


def test_no_closed_trades_gives_zero_with_basis():
    """لا صفقات => 0.0 مع أساس واضح، لا None."""
    m = compute_live_metrics([], "ml")
    assert m["profit_factor"] == 0.0
    assert m["profit_factor_basis"] == "no_closed_trades"


def test_normal_case_still_computed():
    """الحالة الطبيعية لا تتغيّر: 20 ربح / 10 خسارة = 2.0."""
    m = compute_live_metrics([_trade(20.0), _trade(-10.0)], "ml")
    assert m["profit_factor"] == 2.0
    assert m["profit_factor_basis"] == "computed"


def test_only_losses_gives_zero():
    """خسائر بلا أرباح => 0.0 حقيقي ومُحتسَب، والأساس computed."""
    m = compute_live_metrics([_trade(-10.0), _trade(-5.0)], "ml")
    assert m["profit_factor"] == 0.0
    assert m["profit_factor_basis"] == "computed"


def test_zero_pnl_trade_does_not_crash():
    """صفقة بـ pnl_usd = 0 كانت تُصنَّف خسارة صفرية => ZeroDivisionError.

    هذا ما يُسقط /comparison كاملاً بـ500 عند أول صفقة تعادل.
    """
    m = compute_live_metrics([_trade(10.0), _trade(0.0), _trade(-5.0)], "ml")
    assert m["profit_factor"] == 2.0          # 10 / 5
    assert m["profit_factor_basis"] == "computed"
    assert m["flat_trades"] == 1


def test_missing_pnl_field_does_not_crash():
    """pnl_usd = None (شائع في صفقات مستوردة) => لا انفجار، ويُعدّ تعادلاً."""
    trades = [_trade(10.0), _trade(-5.0)]
    trades.append({
        "symbol": "XAUUSD", "direction": "BUY",
        "entry_price": 2600.0, "exit_price": 2600.0,
        "pnl_usd": None, "strategy": "automl",
        "closed_at": "2026-12-01T02:00:00",
    })
    m = compute_live_metrics(trades, "ml")
    assert m["profit_factor"] == 2.0
    assert m["flat_trades"] == 1


def test_all_flat_trades_is_not_a_real_pf():
    """كل الصفقات تعادل => غير معرَّف، لا 0.0 ولا انفجار."""
    m = compute_live_metrics([_trade(0.0), _trade(0.0)], "ml")
    assert m["profit_factor"] == 0.0
    assert m["profit_factor_basis"] == "undefined_no_pnl"
    assert m["flat_trades"] == 2


# ── champion_gate: يجب ألا ينفجر ولا يرقّي ───────────────────────────────


def _metrics(**over) -> dict:
    base = {
        "profit_factor": 1.8,
        "expectancy": 0.5,
        "win_rate": 0.55,
        "max_drawdown": 0.08,
        "total_trades": 120,
    }
    base.update(over)
    return base


def test_gate_none_pf_yields_verdict_not_typeerror():
    """None كان يُسقط الكود بـ TypeError عند المقارنة."""
    v = evaluate(_metrics(profit_factor=None), None, GatePolicy())
    assert v.promoted is False
    assert v.code == "NO_PROFIT_FACTOR"


def test_gate_zero_pf_still_rejected():
    """0.0 يبقى مرفوضاً — لم نُرخِ البوابة."""
    v = evaluate(_metrics(profit_factor=0.0), None, GatePolicy())
    assert v.promoted is False
    assert v.code == "NO_PROFIT_FACTOR"


def test_gate_healthy_pf_passes():
    """السياسة نفسها لم تُغيَّر."""
    v = evaluate(_metrics(profit_factor=1.8), None, GatePolicy())
    assert v.promoted is True
    assert v.code == "FIRST_CHAMPION"


@pytest.mark.parametrize("bad", [None, 0.0, -1.0])
def test_gate_never_raises_on_bad_pf(bad):
    """أي قيمة غير صالحة => حكم، لا استثناء."""
    v = evaluate(_metrics(profit_factor=bad), None, GatePolicy())
    assert v.promoted is False
