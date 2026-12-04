import asyncio

import services.nexus_agents.main as am


class _FakeRedis:
    def __init__(self, ks):
        self._ks = ks

    async def cache_get(self, key, prefix=True):
        if key == "system:kill_switch":
            return self._ks
        return None


def test_agents_cycle_blocked_when_kill_switch_active(monkeypatch):
    # Active payload -> early NO_TRADE return before any graph work.
    # Proves services/nexus_agents/main.py now reads kill-switch via
    # shared.kill_switch.read_kill_switch and blocks the cycle.
    monkeypatch.setattr(am, "redis_client", _FakeRedis(True))
    state = asyncio.run(am._run_evaluation_cycle("XAUUSD"))
    assert state["verdict"] == "NO_TRADE"
    assert state["verdict_conviction"] == 0
    assert "Kill switch is active" in state["verdict_reasoning"]
