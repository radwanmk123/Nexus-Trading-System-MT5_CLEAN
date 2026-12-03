"""Tests for central auto-trade gate enforcement (executor + risk)."""
from __future__ import annotations

import asyncio
import importlib
import sys
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


class _FakeCacheRedis:
    def __init__(self, value):
        self.value = value

    async def cache_get(self, key, prefix=True):
        if key == "system:auto_trade":
            return self.value
        return None


def _run(coro):
    return asyncio.run(coro)


def test_executor_auto_trade_disabled_blocks(monkeypatch):
    ex = importlib.import_module("services.nexus_executor.main")
    fake = _FakeCacheRedis(False)
    monkeypatch.setattr(ex, "redis", fake, raising=False)
    assert _run(ex._auto_trade_enabled()) is False


def test_executor_auto_trade_missing_defaults_allow(monkeypatch):
    ex = importlib.import_module("services.nexus_executor.main")
    fake = _FakeCacheRedis(None)
    monkeypatch.setattr(ex, "redis", fake, raising=False)
    assert _run(ex._auto_trade_enabled()) is True


def test_risk_auto_trade_disabled_rejects(monkeypatch):
    risk = importlib.import_module("services.nexus_risk.main")
    fake = _FakeCacheRedis(False)
    monkeypatch.setattr(risk, "redis", fake, raising=False)
    # minimal proposal/state; gate should reject before deeper checks
    proposal = risk.TradeProposal(symbol="XAUUSD", direction="BUY", entry=2000.0, sl=1995.0, tp1=2010.0, conviction=0.8)
    result = _run(risk._evaluate_proposal(proposal, {}))
    assert result["decision"] == risk.RiskDecision.REJECT
    assert any(v["rule"] == "auto_trade_disabled" for v in result["violations"])