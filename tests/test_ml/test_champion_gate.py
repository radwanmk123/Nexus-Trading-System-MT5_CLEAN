"""TR-19 (2026-12-04) — اختبارات بوابة جودة النماذج (champion gate).

الهدف: إثبات أن النموذج المرفوض **لا يلمس** ملف الإنتاج، وأن الرفض مسجَّل
بسببه، وأن الترقية تُرشف النموذج السابق (تراجع ممكن دائماً).
"""
from __future__ import annotations

import json
import pickle
from pathlib import Path

import pytest

from services.nexus_ml.champion_gate import (
    GatePolicy,
    archive_path_for,
    challenger_path_for,
    evaluate,
    gate_status,
    promote_if_better,
    read_ledger,
)


class _Perf:
    """يحاكي ModelPerformance كما يُخزَّن في pickle."""

    def __init__(self, pf=1.0, trades=100, expectancy=0.1, dd=0.1):
        self.profit_factor = pf
        self.total_trades = trades
        self.expectancy = expectancy
        self.max_drawdown = dd
        self.win_rate = 0.5


def _write_model(path: Path, perf: _Perf) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as fh:
        pickle.dump({"performance": perf, "marker": path.name}, fh)
    return path


def _policy(**kw) -> GatePolicy:
    base = dict(enabled=True, min_profit_factor=1.15, min_trades=30,
                max_drawdown=0.35, must_beat_champion_pf=True,
                champion_pf_tolerance=0.0)
    base.update(kw)
    return GatePolicy(**base)


# ── 1. الحكم (دالة نقية) ────────────────────────────────────────────────────

def test_first_champion_passes_absolute_thresholds():
    v = evaluate({"profit_factor": 1.4, "total_trades": 200}, None, _policy())
    assert v.promoted and v.code == "FIRST_CHAMPION"


def test_below_absolute_pf_rejected():
    v = evaluate({"profit_factor": 1.10, "total_trades": 200}, None, _policy())
    assert not v.promoted
    assert v.code == "BELOW_ABSOLUTE_PF"
    assert "1.15" in v.reason


def test_insufficient_trades_rejected_before_pf():
    """عيّنة صغيرة تُرفض قبل النظر إلى PF (لا حكم اقتصادي على 5 صفقات)."""
    v = evaluate({"profit_factor": 3.0, "total_trades": 5}, None, _policy())
    assert not v.promoted
    assert v.code == "INSUFFICIENT_TRADES"


def test_no_trades_rejected():
    v = evaluate({"profit_factor": 0.0, "total_trades": 500}, None, _policy())
    assert not v.promoted
    assert v.code == "NO_PROFIT_FACTOR"


def test_drawdown_exceeded_rejected():
    v = evaluate({"profit_factor": 1.5, "total_trades": 200, "max_drawdown": 0.6},
                 None, _policy())
    assert not v.promoted and v.code == "DRAWDOWN_EXCEEDED"


def test_worse_than_champion_rejected():
    champ = {"profit_factor": 1.60, "total_trades": 300}
    v = evaluate({"profit_factor": 1.30, "total_trades": 200}, champ, _policy())
    assert not v.promoted
    assert v.code == "WORSE_THAN_CHAMPION"


def test_better_than_champion_promoted():
    champ = {"profit_factor": 1.20, "total_trades": 300}
    v = evaluate({"profit_factor": 1.45, "total_trades": 200}, champ, _policy())
    assert v.promoted and v.code == "BEATS_CHAMPION"


def test_tolerance_allows_small_regression():
    """هامش التسامح يمنع التذبذب بين نموذجين متقاربين."""
    champ = {"profit_factor": 1.301, "total_trades": 300}
    strict = evaluate({"profit_factor": 1.30, "total_trades": 200}, champ,
                      _policy(champion_pf_tolerance=0.0))
    loose = evaluate({"profit_factor": 1.30, "total_trades": 200}, champ,
                     _policy(champion_pf_tolerance=0.01))
    assert not strict.promoted
    assert loose.promoted


def test_gate_disabled_promotes_anything():
    v = evaluate({"profit_factor": 0.01, "total_trades": 0}, None, _policy(enabled=False))
    assert v.promoted and v.code == "GATE_DISABLED"


def test_policy_reads_env(monkeypatch):
    monkeypatch.setenv("NEXUS_GATE_MIN_PF", "1.30")
    monkeypatch.setenv("NEXUS_GATE_MIN_TRADES", "50")
    monkeypatch.setenv("NEXUS_CHAMPION_GATE", "false")
    p = GatePolicy()
    assert p.min_profit_factor == 1.30
    assert p.min_trades == 50
    assert p.enabled is False


# ── 2. الترقية والرفض على ملفات حقيقية ──────────────────────────────────────

def test_rejected_challenger_does_not_touch_production(tmp_path):
    prod = _write_model(tmp_path / "traders" / "MODEL.pkl", _Perf(pf=1.8, trades=300))
    before = prod.read_bytes()
    # مرشّح يجتاز العتبة المطلقة (1.15) لكنه أسوأ من العامل (1.8)
    chall = _write_model(challenger_path_for(prod), _Perf(pf=1.3, trades=300))

    v = promote_if_better(prod, chall, {"profit_factor": 1.3, "total_trades": 300},
                          "ml", _policy(), base_dir=tmp_path)

    assert not v.promoted and v.code == "WORSE_THAN_CHAMPION"
    assert prod.read_bytes() == before, "ملف الإنتاج تغيّر رغم الرفض!"
    assert chall.exists(), "المرشّح يجب أن يبقى للمراجعة"


def test_promotion_archives_previous_champion(tmp_path):
    prod = _write_model(tmp_path / "traders" / "MODEL.pkl", _Perf(pf=1.2, trades=300))
    chall = _write_model(challenger_path_for(prod), _Perf(pf=1.5, trades=300))

    v = promote_if_better(prod, chall, {"profit_factor": 1.5, "total_trades": 300},
                          "ml", _policy(), base_dir=tmp_path)

    assert v.promoted and v.code == "BEATS_CHAMPION"
    assert prod.exists() and not chall.exists()
    with open(prod, "rb") as fh:
        assert pickle.load(fh)["marker"] == "MODEL.pkl"
    archived = list((tmp_path / "traders" / "archive").glob("MODEL.*.pkl"))
    assert len(archived) == 1, "النموذج السابق يجب أن يُؤرشف للتراجع"


def test_first_promotion_without_existing_champion(tmp_path):
    prod = tmp_path / "traders" / "MODEL.pkl"
    chall = _write_model(challenger_path_for(prod), _Perf(pf=1.3, trades=100))
    v = promote_if_better(prod, chall, {"profit_factor": 1.3, "total_trades": 100},
                          "ml", _policy(), base_dir=tmp_path)
    assert v.promoted and v.code == "FIRST_CHAMPION"
    assert prod.exists()
    assert not list((tmp_path / "traders" / "archive").glob("*"))


def test_missing_challenger_is_reported(tmp_path):
    prod = _write_model(tmp_path / "traders" / "MODEL.pkl", _Perf(pf=1.2))
    v = promote_if_better(prod, challenger_path_for(prod), {"profit_factor": 2.0, "total_trades": 100},
                          "ml", _policy(), base_dir=tmp_path)
    assert not v.promoted and v.code == "CHALLENGER_MISSING"


# ── 3. السجل والحالة ────────────────────────────────────────────────────────

def test_ledger_records_every_verdict(tmp_path):
    prod = _write_model(tmp_path / "traders" / "A.pkl", _Perf(pf=1.9, trades=300))
    chall = _write_model(challenger_path_for(prod), _Perf(pf=1.2, trades=300))
    promote_if_better(prod, chall, {"profit_factor": 1.2, "total_trades": 300},
                      "ml", _policy(), base_dir=tmp_path)

    rows = read_ledger(tmp_path)
    assert len(rows) == 1
    assert rows[0]["promoted"] is False
    assert rows[0]["code"] == "WORSE_THAN_CHAMPION"
    assert rows[0]["champion_metrics"]["profit_factor"] == pytest.approx(1.9)


def test_ledger_survives_corrupt_line(tmp_path):
    (tmp_path / "gate_ledger.jsonl").write_text(
        '{"promoted": true, "code": "X"}\nnot-json\n', encoding="utf-8")
    rows = read_ledger(tmp_path)
    assert len(rows) == 1 and rows[0]["code"] == "X"


def test_gate_status_shape(tmp_path):
    _write_model(tmp_path / "traders" / "A.pkl", _Perf(pf=1.3))
    _write_model(tmp_path / "traders" / "challenger" / "B.pkl", _Perf(pf=1.1))
    status = gate_status(tmp_path / "traders")
    assert status["champions"] == ["A.pkl"]
    assert status["pending_challengers"] == ["B.pkl"]
    assert "policy" in status and "recent_verdicts" in status


def test_archive_path_is_unique_and_typed(tmp_path):
    p = tmp_path / "M.pkl"
    a = archive_path_for(p, ts=0)
    assert a.parent.name == "archive"
    assert a.suffix == ".pkl"
    assert a != archive_path_for(p, ts=1_000_000)


# ── 4. تطابق مسار الحفظ مع بوابة الجودة لكل نوع (انحدار 2026-12-04) ────────

def test_default_path_matches_save_for_every_trader(tmp_path):
    """``_default_path()`` يجب أن يطابق الملف الذي تكتبه ``save()`` فعلاً.

    الخلل الذي أُصلح: DL/RL كانا يكتبان ``dl_transformer.pkl`` / ``rl_ppo.pkl``
    بينما ``_default_path()`` يعيد ``{model_name}.pkl`` ⇒ بوابة الجودة تفحص
    ملفاً غير موجود فتُرقّي كل شيء تلقائياً (FIRST_CHAMPION).
    """
    pytest.importorskip("torch")
    from services.nexus_ml.traders.base_trader import BaseModelTrader

    expected = {"ml": "{model_name}.pkl", "dl": "dl_transformer.pkl", "rl": "rl_ppo.pkl"}
    assert BaseModelTrader.LEGACY_FILENAMES == expected

    from services.nexus_ml.traders.dl_trader import DLTrader
    from services.nexus_ml.traders.ml_trader import MLTrader
    from services.nexus_ml.traders.rl_trader import RLTrader

    for cls in (MLTrader, DLTrader, RLTrader):
        model_dir = tmp_path / cls.__name__
        trader = cls(model_dir=model_dir)
        default = trader._default_path()
        trader.save()
        produced = {p.name for p in model_dir.glob("*.pkl")}
        assert produced == {default.name}, (
            f"{cls.__name__}: الحفظ أنتج {produced} والبوابة تفحص {default.name}"
        )
