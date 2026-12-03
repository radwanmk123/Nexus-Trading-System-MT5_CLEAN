import asyncio, importlib, sys
from pathlib import Path
from unittest.mock import AsyncMock
import pytest
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


class FakeRedis:
    async def cache_get(self, key, prefix=True):
        if key == "system:auto_trade":
            return True
        if key == "system:kill_switch":
            return False
        return None


def _run(coro):
    return asyncio.run(coro)


def test_executor_internal_token_guard_rejects_missing(monkeypatch):
    ex = importlib.import_module("services.nexus_executor.main")
    monkeypatch.setenv("NEXUS_INTERNAL_TOKEN", "secret")
    with pytest.raises(HTTPException) as ei:
        ex._verify_internal_request(x_nexus_internal_token=None)
    assert ei.value.status_code == 401


def test_executor_internal_token_guard_accepts_correct(monkeypatch):
    ex = importlib.import_module("services.nexus_executor.main")
    monkeypatch.setenv("NEXUS_INTERNAL_TOKEN", "secret")
    ex._verify_internal_request(x_nexus_internal_token="secret")


def test_executor_order_allows_when_guard_satisfied(monkeypatch):
    ex = importlib.import_module("services.nexus_executor.main")
    ex.redis = FakeRedis()
    monkeypatch.setenv("NEXUS_INTERNAL_TOKEN", "secret")
    monkeypatch.setattr(ex, "_paper_demo_order_allowed", lambda: (True, ""))
    monkeypatch.setattr(ex, "_is_duplicate_order", AsyncMock(return_value=False))
    monkeypatch.setattr(ex, "_stacking_blocked", AsyncMock(return_value=False))
    monkeypatch.setattr(ex, "_risk_approve_order", AsyncMock(return_value=(False, "blocked", None)))
    req = ex.SendOrderRequest(symbol="XAUUSD", side="BUY", size=0.1, price=2000, sl=1990, tp=2020)
    # direct call: dependency already satisfied
    resp = _run(ex.send_order(req, _=None))
    assert resp.status == "RISK_REJECTED"