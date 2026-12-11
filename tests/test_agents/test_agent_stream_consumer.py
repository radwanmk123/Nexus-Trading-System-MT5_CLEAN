"""Regression tests for the agent signal consumer (2026-12-10).

Measured defects on the live stack before these fixes:

* ``nexus-agents-cg`` had **124 consumers** and **120 pending** messages. The
  consumer name was ``agent-worker-<6 random hex>`` per process, and
  ``subscribe_stream`` passed ``reclaim_min_idle_ms=0``, so every signal read by
  a process that restarted before acking was lost silently. The measurable
  symptom was ``stream:agent:verdict`` frozen at 12:56:53 while
  ``stream:signals`` kept receiving entries.
* ``_consume_signals`` used ``cycle_id`` inside its ``except`` blocks although it
  was assigned inside the ``try``: any error before that assignment raised
  ``UnboundLocalError`` from the handler and killed the whole loop.
"""
import asyncio
import os
import socket

import pytest

import services.nexus_agents.main as am
from shared.redis_client import RedisClient


def test_consumer_name_is_stable_per_process():
    assert am.CONSUMER_NAME.startswith("agent-worker-")
    host = socket.gethostname().split(".")[0][:12]
    assert host in am.CONSUMER_NAME
    assert str(os.getpid()) in am.CONSUMER_NAME
    # A fresh random suffix per start is what created 124 ghost consumers.
    src = (
        __import__("pathlib").Path("services/nexus_agents/main.py").read_text(encoding="utf-8")
    )
    assert "agent-worker-{uuid.uuid4().hex[:6]}" not in src


def test_agents_enable_reclaim():
    assert am.AGENT_RECLAIM_IDLE_MS > 0
    src = (
        __import__("pathlib").Path("services/nexus_agents/main.py").read_text(encoding="utf-8")
    )
    assert "reclaim_min_idle_ms=AGENT_RECLAIM_IDLE_MS" in src


def test_other_services_keep_reclaim_disabled_by_default():
    """No behaviour change for risk/executor: reclaim must be opt-in."""
    import inspect

    params = inspect.signature(RedisClient.subscribe_stream).parameters
    assert params["reclaim_min_idle_ms"].default == 0


@pytest.mark.asyncio
async def test_subscribe_stream_forwards_reclaim_params(monkeypatch):
    client = RedisClient(url="redis://127.0.0.1:6379/0")
    captured = {}

    async def fake_consume(stream, group, consumer, **kwargs):
        captured.update(kwargs)
        return
        yield  # pragma: no cover - makes this an async generator

    monkeypatch.setattr(client, "consume_stream", fake_consume)
    async for _ in client.subscribe_stream(
        "stream:signals", "g", "c", reclaim_min_idle_ms=1234, reclaim_interval_sec=5.0
    ):
        pass  # pragma: no cover
    assert captured["reclaim_min_idle_ms"] == 1234
    assert captured["reclaim_interval_sec"] == 5.0
    assert captured["auto_ack"] is True


@pytest.mark.asyncio
async def test_loop_survives_an_event_that_raises_before_cycle_id(monkeypatch):
    """A bad event must not kill the consumer loop (UnboundLocalError regression)."""
    seen = []

    class _Broken:
        event_type = "signal"

        @property
        def symbol(self):
            raise RuntimeError("malformed signal")

    class _Good:
        event_type = "signal"
        symbol = "XAUUSD"
        direction = "SELL"
        confidence = 0.6
        ml_scores = {}
        features = {}

    class _FakeClient:
        async def subscribe_stream(self, *args, **kwargs):
            yield _Broken()
            yield _Good()

    async def fake_cycle(**kwargs):
        seen.append(kwargs["symbol"])
        return {"verdict": "WATCH"}

    monkeypatch.setattr(am, "redis_client", _FakeClient())
    monkeypatch.setattr(am, "_run_evaluation_cycle", fake_cycle)
    monkeypatch.setattr(am, "_last_agent_cycle_ts", {})

    # Must terminate on its own; previously the handler raised and the task died.
    await asyncio.wait_for(am._consume_signals(), timeout=5)
    assert seen == ["XAUUSD"]
