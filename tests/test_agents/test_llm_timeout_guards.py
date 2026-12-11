"""LLM timeout guards (2026-12-11).

Measured live failure: an evaluation cycle started 17:44:34 and was still
running 20+ minutes later with no ``cycle_timeout`` log, despite the
consumer's 300s ``wait_for``. Cause: ``asyncio.CancelledError`` is an
``Exception`` subclass, and both ``safe_invoke`` and the graph node wrappers
caught generic ``Exception`` — swallowing the cancellation and letting the
graph continue node after node, each with a 600s socket timeout.

These tests pin: cancellation propagates, a slow LLM call is bounded and
degrades to ``None`` (heuristic fallback), and the timeout env parsing.
"""
import asyncio
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pytest

from shared import setup_logger

setup_logger("test-agents")

import services.nexus_agents.agents.base_agent as ba


class _Dummy(ba.BaseAgent):
    def __init__(self, behaviour):
        super().__init__("T1", "Test Agent")
        self._behaviour = behaviour

    async def invoke(self, state):
        return await self._behaviour(state)


class _SlowChain:
    async def ainvoke(self, _input):
        await asyncio.sleep(2)
        return "late"


class _FastChain:
    async def ainvoke(self, _input):
        return "ok"


# ── env parsing ──────────────────────────────────────────────────────────────

def test_timeout_default_120(monkeypatch):
    monkeypatch.delenv("NEXUS_AGENT_LLM_TIMEOUT_SEC", raising=False)
    assert ba._llm_call_timeout_sec() == 120.0


def test_timeout_env_and_floor(monkeypatch):
    monkeypatch.setenv("NEXUS_AGENT_LLM_TIMEOUT_SEC", "45")
    assert ba._llm_call_timeout_sec() == 45.0
    monkeypatch.setenv("NEXUS_AGENT_LLM_TIMEOUT_SEC", "0")
    assert ba._llm_call_timeout_sec() == 5.0  # floor


def test_timeout_bogus_falls_back(monkeypatch):
    monkeypatch.setenv("NEXUS_AGENT_LLM_TIMEOUT_SEC", "soon")
    assert ba._llm_call_timeout_sec() == 120.0


# ── bounded invoke ───────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_slow_llm_call_times_out_to_none(monkeypatch):
    monkeypatch.setattr(ba, "_llm_call_timeout_sec", lambda: 0.05)
    agent = _Dummy(lambda st: st())
    t0 = time.monotonic()
    result = await agent._ainvoke_bounded(_SlowChain(), {"input": "x"})
    assert result is None
    assert time.monotonic() - t0 < 1.5


@pytest.mark.asyncio
async def test_fast_llm_call_returns_result():
    agent = _Dummy(lambda st: st())
    result = await agent._ainvoke_bounded(_FastChain(), {"input": "x"})
    assert result == "ok"


@pytest.mark.asyncio
async def test_budget_path_returns_none_on_timeout(monkeypatch):
    """redis=None branch must surface the bounded None, not hang."""
    monkeypatch.setattr(ba, "_llm_call_timeout_sec", lambda: 0.05)
    agent = _Dummy(lambda st: st())
    assert agent.redis is None
    result = await agent._invoke_with_budget(_SlowChain(), {"input": "x"})
    assert result is None


# ── cancellation propagation ─────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_safe_invoke_propagates_cancellation():
    async def behaviour(_state):
        raise asyncio.CancelledError()

    agent = _Dummy(behaviour)
    with pytest.raises(asyncio.CancelledError):
        await agent.safe_invoke({"errors": [], "messages": []})


@pytest.mark.asyncio
async def test_safe_invoke_still_swallows_real_errors():
    async def behaviour(_state):
        raise ValueError("boom")

    agent = _Dummy(behaviour)
    state = {"errors": [], "messages": []}
    out = await agent.safe_invoke(state)
    assert out is state
    assert state["errors"] and "boom" in state["errors"][0]


@pytest.mark.asyncio
async def test_wait_for_can_actually_cancel_a_cycle(monkeypatch):
    """End-to-end shape of the live bug: wait_for must fire, not hang."""
    monkeypatch.setattr(ba, "_llm_call_timeout_sec", lambda: 30.0)

    async def behaviour(_state):
        await asyncio.sleep(10)
        return _state

    agent = _Dummy(behaviour)
    with pytest.raises(asyncio.TimeoutError):
        await asyncio.wait_for(agent.safe_invoke({"errors": [], "messages": []}), timeout=0.2)


# ── source pins for the graph wrappers ───────────────────────────────────────

def test_graph_wrappers_reraise_cancellation():
    src = (
        Path("services/nexus_agents/graph.py")
        .read_text(encoding="utf-8")
    )
    assert src.count("except asyncio.CancelledError") >= 3
    base = (
        Path("services/nexus_agents/agents/base_agent.py")
        .read_text(encoding="utf-8")
    )
    assert "_ainvoke_bounded" in base
    assert base.count("_ainvoke_bounded(chain, input_dict)") >= 3
