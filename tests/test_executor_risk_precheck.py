import asyncio, importlib, sys
from pathlib import Path
from unittest.mock import AsyncMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


class FakeRedis:
    def __init__(self, auto=True, kill=False):
        self.auto = auto
        self.kill = kill

    async def cache_get(self, key, prefix=True):
        if key == "system:auto_trade":
            return self.auto
        if key == "system:kill_switch":
            return self.kill
        return None


def _run(coro):
    return asyncio.run(coro)


def test_rest_order_rejected_by_risk_precheck(monkeypatch):
    ex = importlib.import_module("services.nexus_executor.main")
    ex.redis = FakeRedis(auto=True, kill=False)
    monkeypatch.setattr(ex, "_paper_demo_order_allowed", lambda: (True, ""))
    monkeypatch.setattr(ex, "_is_duplicate_order", AsyncMock(return_value=False))
    monkeypatch.setattr(ex, "_stacking_blocked", AsyncMock(return_value=False))
    monkeypatch.setattr(ex, "_risk_approve_order", AsyncMock(return_value=(False, "nope", None)))
    req = ex.SendOrderRequest(symbol="XAUUSD", side="BUY", size=0.1, price=2000, sl=1990, tp=2020)
    resp = _run(ex.send_order(req))
    assert resp.status == "RISK_REJECTED"
    assert resp.error == "nope"


def test_rest_order_caps_size_to_risk_approved(monkeypatch):
    ex = importlib.import_module("services.nexus_executor.main")
    ex.redis = FakeRedis(auto=True, kill=False)
    monkeypatch.setattr(ex, "_paper_demo_order_allowed", lambda: (True, ""))
    monkeypatch.setattr(ex, "_is_duplicate_order", AsyncMock(return_value=False))
    monkeypatch.setattr(ex, "_stacking_blocked", AsyncMock(return_value=False))
    monkeypatch.setattr(ex, "_risk_approve_order", AsyncMock(return_value=(True, "", 0.05)))
    monkeypatch.setattr(ex, "_clamp_lot_size", AsyncMock(side_effect=lambda s, sym="": s))
    monkeypatch.setattr(ex, "_mark_order_executed", AsyncMock())
    monkeypatch.setattr(ex, "_store_trade_meta", AsyncMock())
    monkeypatch.setattr(ex, "_save_entry_ctx", AsyncMock())
    monkeypatch.setattr(ex, "_enforce_signal_protection", AsyncMock())

    class R:
        order_id = "1"
        symbol = "XAUUSD"
        side = "BUY"
        order_type = "MARKET"
        requested_price = 2000.0
        fill_price = 2000.0
        size = 0.05
        sl = 1990.0
        tp = 2020.0
        status = ex.OrderStatus.FILLED
        error = ""
        broker = "mt5"
        raw_response = {}

        def is_success(self):
            return True

    class B:
        async def send_order(self, order):
            return R()

    monkeypatch.setattr(ex, "_get_broker", AsyncMock(return_value=B()))
    monkeypatch.setattr(ex.redis, "publish_event", AsyncMock(), raising=False)

    req = ex.SendOrderRequest(symbol="XAUUSD", side="BUY", size=0.10, price=2000, sl=1990, tp=2020)
    resp = _run(ex.send_order(req))
    assert resp.status == "FILLED"
    assert resp.size == 0.05