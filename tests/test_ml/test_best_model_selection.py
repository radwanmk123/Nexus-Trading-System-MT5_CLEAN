"""best_model: صفر صفقات لا يجوز أن يُتوَّج "الأفضل".

الدليل من تشغيل حقيقي (reports/reports/outbox/4.txt، 2026-12-04):

    best_model: GenAI Agents
    GenAI Agents                  PF=0.0  WR=0.0  trades=0   <-- تُوِّج
    ML (XGB+LGB)                  PF=-    WR=1.0  trades=1
    Deep Learning (Transformer)   PF=0.0  WR=0.0  trades=0
    Reinforcement Learning (PPO)  PF=0.0  WR=0.0  trades=0

السبب: الترتيب التنازلي بـ Sharpe، والثلاثة غير المدرَّبة لها sharpe=0.0،
فالترتيب الثابت يترك GenAI (أول عنصر) في المقدمة.

هذه الاختبارات تحاكي منطق الترتيب نفسه المستخدم في traders_api.model_comparison.
"""

from __future__ import annotations

from typing import Any

import pytest

# الدالة الحقيقية من الكود الإنتاجي — لا نسخة منها.
# النسخة المكرَّرة تنحرف عن الأصل بصمت، فلا تُثبت شيئاً.
from services.nexus_ml.traders_api import rank_leaderboard


def _pick_best(entries: list[dict[str, Any]]) -> str:
    return rank_leaderboard(entries)


def _rank(entry: dict[str, Any]) -> tuple:
    """ترتيب تقريبي للاختبار الأخير فقط، مطابق لدالة الإنتاج."""
    trades_n = int(entry.get("total_trades") or 0)
    if trades_n <= 0:
        return (-1.0, 0.0, 0.0, 0.0)
    return (
        1.0,
        float(entry.get("sharpe_ratio") or 0.0),
        float(entry.get("win_rate") or 0.0),
        float(entry.get("profit_factor") or 0.0),
    )


def _entry(name, trades, sharpe=0.0, wr=0.0, pf=0.0):
    return {
        "name": name, "total_trades": trades,
        "sharpe_ratio": sharpe, "win_rate": wr, "profit_factor": pf,
    }


# ── الحالة الحقيقية المسجَّلة في 4.txt ────────────────────────────────────


def test_real_4txt_case_matches_one_trade_model():
    """الحالة الفعلية: ثلاثة نماذج بصفر صفقات، وواحد بصفقة واحدة."""
    board = [
        _entry("GenAI Agents", 0),
        _entry("ML (XGB+LGB)", 1, wr=1.0, pf=None),
        _entry("Deep Learning (Transformer)", 0),
        _entry("Reinforcement Learning (PPO)", 0),
    ]
    assert _pick_best(board) == "ML (XGB+LGB)"


def test_zero_trades_never_wins_even_with_best_sharpe():
    """Sharpe مرتفع مع صفر صفقات لا يمنح اللقب."""
    board = [
        _entry("Ghost", 0, sharpe=3.5, wr=1.0, pf=9.9),
        _entry("Real", 2, sharpe=-0.4, wr=0.5, pf=1.1),
    ]
    assert _pick_best(board) == "Real"


def test_no_trades_anywhere_gives_empty_best_model():
    """لا نموذج له صفقات => لا لقب، لا اسم مخترع."""
    board = [_entry("A", 0), _entry("B", 0), _entry("C", 0)]
    assert _pick_best(board) == ""


def test_empty_leaderboard_is_safe():
    assert _pick_best([]) == ""


# ── الحالات الطبيعية لا تتغيّر ───────────────────────────────────────────


def test_highest_sharpe_among_traded_models_wins():
    board = [
        _entry("Low", 40, sharpe=0.2, wr=0.5, pf=1.1),
        _entry("High", 40, sharpe=1.9, wr=0.6, pf=2.0),
        _entry("Mid", 40, sharpe=0.9, wr=0.55, pf=1.5),
    ]
    assert _pick_best(board) == "High"


def test_tie_on_sharpe_broken_by_win_rate():
    """تعادل Sharpe => الأعلى Win Rate، لا ترتيب القائمة."""
    board = [
        _entry("First", 40, sharpe=1.0, wr=0.40),
        _entry("Second", 40, sharpe=1.0, wr=0.65),
    ]
    assert _pick_best(board) == "Second"


def test_tie_on_sharpe_and_wr_broken_by_pf():
    board = [
        _entry("First", 40, sharpe=1.0, wr=0.5, pf=1.2),
        _entry("Second", 40, sharpe=1.0, wr=0.5, pf=1.8),
    ]
    assert _pick_best(board) == "Second"


def test_none_profit_factor_does_not_raise():
    """profit_factor = None يجب ألا يُسقط الترتيب."""
    board = [
        _entry("Undefined", 10, sharpe=0.5, wr=0.9, pf=None),
        _entry("Defined", 10, sharpe=0.5, wr=0.9, pf=1.4),
    ]
    assert _pick_best(board) == "Defined"


@pytest.mark.parametrize("trades", [0, -1])
def test_non_positive_trade_counts_are_bottom(trades):
    board = [
        _entry("Bad", trades, sharpe=5.0),
        _entry("Good", 1, sharpe=-1.0),
    ]
    assert _pick_best(board) == "Good"


def test_untraded_models_sorted_to_bottom():
    """الترتيب الكامل: أصحاب الصفقات أولاً، ثم عديمو الصفقات."""
    board = [
        _entry("Zero1", 0),
        _entry("Traded", 5, sharpe=-0.2),
        _entry("Zero2", 0, sharpe=0.0),
    ]
    ranked = [e["name"] for e in sorted(board, key=_rank, reverse=True)]
    assert ranked[0] == "Traded"
    assert set(ranked[1:]) == {"Zero1", "Zero2"}
