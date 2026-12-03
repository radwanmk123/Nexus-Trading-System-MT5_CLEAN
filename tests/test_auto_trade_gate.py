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
    monkeypatch.setattr(risk, "ALLOW_OFF_HOURS", True, raising=False)
    # minimal proposal/state; gate should reject before deeper checks
    proposal = risk.TradeProposal(symbol="XAUUSD", direction="BUY", entry=2000.0, sl=1995.0, tp1=2010.0, conviction=0.8)
    result = _run(risk._evaluate_proposal(proposal, {}))
    assert result["decision"] == risk.RiskDecision.REJECT
    assert any(v["rule"] == "auto_trade_disabled" for v in result["violations"])


def test_risk_precheck_does_not_increment_daily_count(monkeypatch):
    risk = importlib.import_module("services.nexus_risk.main")
    fake = _FakeCacheRedis(True)
    monkeypatch.setattr(risk, "redis", fake, raising=False)
    monkeypatch.setattr(risk, "ALLOW_OFF_HOURS", True, raising=False)
    monkeypatch.setattr(risk, "_daily_trade_count", 0, raising=False)
    monkeypatch.setattr(risk, "_current_state", {"balance": 10000, "equity": 10000, "open_positions_count": 0, "open_positions": []}, raising=False)
    monkeypatch.setattr(risk, "_trades_paused", False, raising=False)
    # stub internals to isolate precheck mutation behavior
    monkeypatch.setattr(risk.anti_tilt, "get_tilt_status", lambda: risk.TiltStatus.NORMAL, raising=False)
    monkeypatch.setattr(risk.anti_tilt, "get_state_dict", lambda: {"status": "NORMAL", "consecutive_losses": 0}, raising=False)
    monkeypatch.setattr(risk, "_check_circuit_breaker", AsyncMock(return_value=None), raising=False)
    monkeypatch.setattr(risk, "_check_ergodic_circuit_breaker", AsyncMock(return_value=None), raising=False)
    monkeypatch.setattr(risk, "_stack_cooldown_remaining", AsyncMock(return_value=0.0), raising=False)
    monkeypatch.setattr(risk, "_direction_block_remaining", AsyncMock(return_value=0.0), raising=False)
    monkeypatch.setattr(risk, "_mark_stack_cooldown", AsyncMock(), raising=False)
    monkeypatch.setattr(risk.rules_engine, "check_all_rules", lambda proposal, state: (True, []), raising=False)
    monkeypatch.setattr(risk.rules_engine, "apply_runtime_overrides", lambda s: None, raising=False)
    monkeypatch.setattr(risk.runtime_settings, "get_settings", AsyncMock(return_value={}), raising=False)
    monkeypatch.setattr(risk, "_get_ergodic_lot_multiplier", AsyncMock(return_value=(1.0, {})), raising=False)
    monkeypatch.setattr(risk.position_sizer, "calculate_size", lambda **kwargs: type("S", (), {"lots": 0.1, "risk_pct_used": 0.5, "kelly_fraction": 0.1, "vol_factor": 1, "tilt_factor": 1, "session_factor": 1, "capped": False})(), raising=False)
    monkeypatch.setattr(risk.position_sizer, "scale_by_conviction", lambda lots, c: lots, raising=False)
    monkeypatch.setattr(risk.position_sizer, "max_allowed_lots", lambda balance: 10.0, raising=False)

    proposal = risk.TradeProposal(symbol="XAUUSD", direction="BUY", entry=2000.0, sl=1995.0, tp1=2010.0, conviction=0.8)
    result = _run(risk._evaluate_proposal(proposal, {}, precheck=True))
    assert result["decision"] == risk.RiskDecision.APPROVE
    assert risk._daily_trade_count == 0