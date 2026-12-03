"""I-023 regression: SL/TP distances must respect scalping caps."""
from shared.sl_tp import compute_sltp
import yaml
from pathlib import Path

RULES = yaml.safe_load(
    (Path(__file__).resolve().parents[1] / "config" / "risk_rules.yaml").read_text(encoding="utf-8")
)


def test_sltp_caps_for_gold_m5():
    for atr in (3.0, 12.0, 30.0):
        r = compute_sltp(
            symbol="XAUUSD", side="BUY", entry=3700.0,
            atr=atr, avg_atr=atr, session="london", rules=RULES,
        )
        sl_pips = (r.entry - r.sl) / 0.01
        tp1_pips = (r.tp1 - r.entry) / 0.01
        tp2_pips = (r.tp2 - r.entry) / 0.01
        assert sl_pips <= RULES["execution"]["max_sl_pips"] + 1e-6
        assert tp1_pips <= RULES["execution"]["max_tp1_pips"] + 1e-6
        assert tp2_pips <= RULES["execution"]["max_tp2_pips"] + 1e-6
        assert r.tp1 > r.entry and r.sl < r.entry


def test_sltp_caps_disabled_when_zero():
    rules = {"execution": {"max_sl_pips": 0, "max_tp1_pips": 0, "max_tp2_pips": 0}}
    r = compute_sltp(
        symbol="XAUUSD", side="BUY", entry=3700.0,
        atr=12.0, avg_atr=12.0, session="london", rules=rules,
    )
    assert r.sl < r.entry
