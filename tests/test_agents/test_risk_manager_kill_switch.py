import asyncio
from unittest.mock import AsyncMock, patch

from services.nexus_agents.agents.risk_manager import RiskManagerAgent


class _FakeRedis:
    def __init__(self, kill_switch_value):
        self._kill_switch_value = kill_switch_value

    async def cache_get(self, key, prefix=True):
        if key == "system:kill_switch":
            return self._kill_switch_value
        return None


def _run(coro):
    return asyncio.run(coro)


def _state():
    return {
        "symbol": "XAUUSD",
        "verdict": "BUY",
        "verdict_conviction": 80,
        "session": "LONDON",
        "features": {"close": 2000.0, "atr_14": 5.0, "atr": 5.0},
        "open_positions": [],
    }


def _patched_breakers(agent, state, equity=1000.0):
    with (
        patch("services.nexus_agents.agents.risk_manager.check_exposure", AsyncMock(return_value={})),
        patch("services.nexus_agents.agents.risk_manager.get_trade_count_today", AsyncMock(return_value=0)),
        patch("services.nexus_agents.agents.risk_manager.seconds_since_last_trade", return_value=9999),
        patch("services.nexus_agents.agents.risk_manager.get_open_positions", AsyncMock(return_value=[])),
    ):
        return _run(agent._check_circuit_breakers(state, equity))


def test_kill_switch_bool_true_triggers_breaker_not_swallowed():
    agent = RiskManagerAgent(redis_client=_FakeRedis(True))
    breakers = _patched_breakers(agent, _state())
    ks = [b for b in breakers if b["name"] == "kill_switch"]
    assert len(ks) == 1
    assert ks[0]["triggered"] is True
    assert "kill switch" in ks[0]["reason"].lower()


def test_kill_switch_dict_reason_preserved():
    agent = RiskManagerAgent(redis_client=_FakeRedis({"reason": "anti_tilt"}))
    breakers = _patched_breakers(agent, _state())
    ks = [b for b in breakers if b["name"] == "kill_switch"]
    assert len(ks) == 1
    assert ks[0]["triggered"] is True
    assert "anti_tilt" in ks[0]["reason"]


def test_kill_switch_dict_active_false_does_not_trigger():
    agent = RiskManagerAgent(redis_client=_FakeRedis({"active": False, "reason": "reset"}))
    breakers = _patched_breakers(agent, _state())
    ks = [b for b in breakers if b["name"] == "kill_switch"]
    assert ks == []
