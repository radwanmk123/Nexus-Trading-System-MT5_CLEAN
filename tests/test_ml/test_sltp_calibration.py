"""معايرة SL/TP و profit_factor — مبنية على 22 صفقة حقيقية.

المصدر: `reports/reports/outbox/2.txt` (تشغيل المستخدم، 2026-12-04)
  وسيط مسافة الإغلاق  $5.53
  الربع الثالث        $10.86
  الـ95%              $24.67   ← يلامس السقف القديم
  أكبر خسارة          $25.41   ← السقف القديم يقصّها
  2 من 22 (9%) لامست 90% من السقف القديم $25

الخلل: `sl_max=2500` pip = $25 على M5، بينما نطاق شمعة M5 الذهبية
$1–4. أي أن الوقف 6–25 ضعف نطاق الشمعة، **ومع ذلك** يقصّ صفقات تحتاج
مساحة أكبر. لا يمنع ضرراً ولا يسمح بحركة طبيعية.

هذه الاختبارات تُثبّت المعايرة الجديدة ضد الانحدار الصامت.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

XAU_PIP = 0.01            # shared/asset_specs.py: pip_size=0.01 للذهب
M5_TYPICAL_RANGE = (1.0, 4.0)   # دولار — نطاق شمعة M5 ذهبية


def _cfg():
    from services.nexus_ml.traders.trading_mode import (
        TradingMode, get_mode_config,
    )
    return get_mode_config(TradingMode.SCALPING)


# ── 1. الحدود الجديدة ───────────────────────────────────────────────────────

def test_scalping_sl_cap_is_within_a_few_m5_ranges():
    """السقف يجب أن يكون 2–4 أضعاف نطاق شمعة M5، لا 6–25 ضعفاً."""
    cfg = _cfg()
    cap_usd = cfg.sl_max * XAU_PIP
    low = M5_TYPICAL_RANGE[1] * 2      # 8.0
    high = M5_TYPICAL_RANGE[1] * 4     # 16.0
    assert low <= cap_usd <= high, (
        f"سقف الوقف ${cap_usd:.2f} خارج النطاق المعقول ${low:.2f}–${high:.2f} "
        f"لإطار M5 (نطاق الشمعة ${M5_TYPICAL_RANGE[0]}–${M5_TYPICAL_RANGE[1]})"
    )


def test_scalping_sl_cap_no_longer_25_dollars():
    """$25 هو الرقم الذي قاس عليه المستخدم الخلل — يجب ألا يعود."""
    cfg = _cfg()
    assert cfg.sl_max * XAU_PIP < 20.0, "عاد السقف إلى $20+ (الخلل الأصلي)"


def test_scalping_sl_floor_is_not_noise_level():
    """وقف $0.50 على M5 يُضرب بالضجيج قبل أي حركة."""
    cfg = _cfg()
    floor_usd = cfg.sl_min * XAU_PIP
    assert floor_usd >= 0.90, (
        f"حد الوقف الأدنى ${floor_usd:.2f} أقل من الحد المعقول ($1) — "
        "يُضرب بالضجيج"
    )


def test_tp_always_wider_than_sl():
    """الهدف يجب أن يبقى أوسع من الوقف (نسبة R:R موجبة)."""
    cfg = _cfg()
    assert cfg.tp_min > cfg.sl_min
    assert cfg.tp_max >= cfg.sl_max


def test_cap_still_covers_observed_p75():
    """السقف الجديد يجب أن يستوعب الربع الثالث المقاس ($10.86)."""
    cfg = _cfg()
    cap_usd = cfg.sl_max * XAU_PIP
    assert cap_usd >= 10.86, (
        f"السقف ${cap_usd:.2f} يقصّ 25% من الصفقات الحقيقية (p75=$10.86)"
    )


# ── 2. profit_factor غير معرَّف ≠ صفر ──────────────────────────────────────

def test_profit_factor_is_none_when_no_losses():
    """ربح بلا خسائر => None، لا 0.0 (الذي يبدو كأداء كارثي)."""
    from services.nexus_ml.traders.live_account_metrics import (
        compute_live_metrics,
    )

    trades = [
        {"symbol": "XAUUSD", "side": "BUY", "pnl_usd": 97.6,
         "pnl_pips": 488.0, "rr_ratio": 1.75, "strategy": "automl",
         "closed_at": "2026-12-01T00:00:00"},
    ]
    m = compute_live_metrics(trades, "ml")
    assert m["profit_factor"] is None, (
        f"profit_factor={m['profit_factor']} — يجب None عند غياب الخسائر"
    )
    assert m["profit_factor_basis"] == "undefined_no_losses"


def test_profit_factor_is_zero_when_no_trades():
    """لا صفقات => 0.0 مع أساس واضح (تمييز عن الحالة أعلاه)."""
    from services.nexus_ml.traders.live_account_metrics import (
        compute_live_metrics,
    )
    m = compute_live_metrics([], "ml")
    assert m["profit_factor"] == 0.0
    assert m["profit_factor_basis"] == "no_closed_trades"


def test_profit_factor_is_computed_normally():
    """الحالة الطبيعية: مجموع الأرباح ÷ مجموع الخسائر."""
    from services.nexus_ml.traders.live_account_metrics import (
        compute_live_metrics,
    )
    trades = [
        {"symbol": "XAUUSD", "side": "BUY", "pnl_usd": 200.0,
         "pnl_pips": 100.0, "rr_ratio": 1.0, "strategy": "automl",
         "closed_at": "2026-12-01T00:00:00"},
        {"symbol": "XAUUSD", "side": "SELL", "pnl_usd": -100.0,
         "pnl_pips": -50.0, "rr_ratio": -0.5, "strategy": "automl",
         "closed_at": "2026-12-01T01:00:00"},
    ]
    m = compute_live_metrics(trades, "ml")
    assert m["profit_factor"] == pytest.approx(2.0)
    assert m["profit_factor_basis"] == "computed"


# ── 3. البوابة تتعامل مع None بلا انهيار ───────────────────────────────────

def test_gate_rejects_none_profit_factor_without_crashing():
    """None يجب أن يُنتج NO_PROFIT_FACTOR لا TypeError."""
    from services.nexus_ml.champion_gate import evaluate

    verdict = evaluate(
        metrics={"profit_factor": None, "total_trades": 500,
                 "max_drawdown": 0.1, "expectancy": 1.0, "win_rate": 0.5},
        champion_metrics=None,
    )
    assert verdict.promoted is False
    assert verdict.code == "NO_PROFIT_FACTOR"


def test_gate_still_computes_normal_profit_factor():
    from services.nexus_ml.champion_gate import evaluate

    verdict = evaluate(
        metrics={"profit_factor": 1.5, "total_trades": 500,
                 "max_drawdown": 0.1, "expectancy": 1.0, "win_rate": 0.5},
        champion_metrics=None,
    )
    assert verdict.promoted is True
