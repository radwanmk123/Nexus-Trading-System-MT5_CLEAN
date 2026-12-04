import asyncio
import importlib
import sys
from pathlib import Path
from unittest.mock import AsyncMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


class FakeRedis:
    def __init__(self, kill=False):
        self.kill = kill

    async def cache_get(self, key, prefix=True):
        if key == "system:auto_trade":
            return True
        if key == "system:kill_switch":
            return self.kill
        return None


def _run(coro):
    return asyncio.run(coro)


def _req(ex):
    return ex.SendOrderRequest(
        symbol="XAUUSD", side="BUY", size=0.1, price=2000, sl=1990, tp=2020
    )


def test_send_order_blocked_when_kill_switch_true(monkeypatch):
    ex = importlib.import_module("services.nexus_executor.main")
    ex.redis = FakeRedis(kill=True)
    monkeypatch.setattr(ex, "_paper_demo_order_allowed", lambda: (True, ""))
    resp = _run(ex.send_order(_req(ex)))
    assert resp.status == "KILL_SWITCH_BLOCKED"
    assert resp.error == "Kill switch is active"


def test_send_order_blocked_when_kill_switch_dict_reason(monkeypatch):
    ex = importlib.import_module("services.nexus_executor.main")
    ex.redis = FakeRedis(kill={"active": True, "reason": "anti_tilt"})
    monkeypatch.setattr(ex, "_paper_demo_order_allowed", lambda: (True, ""))
    resp = _run(ex.send_order(_req(ex)))
    assert resp.status == "KILL_SWITCH_BLOCKED"


def test_send_order_not_blocked_when_kill_switch_inactive_dict(monkeypatch):
    """Regression: raw truthiness treated {'active': False} as active. Helper normalizes it."""
    ex = importlib.import_module("services.nexus_executor.main")
    ex.redis = FakeRedis(kill={"active": False, "reason": "reset"})
    monkeypatch.setattr(ex, "_paper_demo_order_allowed", lambda: (True, ""))
    monkeypatch.setattr(ex, "_is_duplicate_order", AsyncMock(return_value=False))
    monkeypatch.setattr(ex, "_stacking_blocked", AsyncMock(return_value=False))
    monkeypatch.setattr(ex, "_risk_approve_order", AsyncMock(return_value=(False, "nope", None)))
    resp = _run(ex.send_order(_req(ex)))
    # Reached the risk precheck => kill-switch gate did not fire.
    assert resp.status != "KILL_SWITCH_BLOCKED"
    assert resp.status == "RISK_REJECTED"
