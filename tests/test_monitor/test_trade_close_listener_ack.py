import asyncio
import importlib
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


class FakeMsg:
    def __init__(self, event):
        self.event = event
        self.acked = False

    async def ack(self):
        self.acked = True


class FakeR:
    def __init__(self, set_results):
        self._set_results = list(set_results)
        self.set_calls = []

    async def set(self, key, value, nx=False, ex=None):
        self.set_calls.append({"key": key, "value": value, "nx": nx, "ex": ex})
        if self._set_results:
            return self._set_results.pop(0)
        return True


class FakeRedis:
    def __init__(self, messages, *, set_results=None):
        self.r = FakeR(set_results=set_results or [])
        self._messages = list(messages)
        self.consume_calls = []

    async def consume_stream(self, stream, group, consumer, **kwargs):
        self.consume_calls.append({"stream": stream, "group": group, "consumer": consumer, **kwargs})
        for msg in self._messages:
            yield msg


def _run(coro):
    return asyncio.run(coro)


def _make_event(*, close_id="close-1", symbol="XAUUSD"):
    return SimpleNamespace(
        symbol=symbol,
        side="BUY",
        pnl_pips=10.0,
        pnl_usd=100.0,
        rr_ratio=2.0,
        deal_ticket=0,
        position_id=0,
        trade_id="T1",
        close_id=close_id,
        data={},
    )


def _load_monitor():
    return importlib.import_module("services.nexus_monitor.main")


def test_trade_close_listener_acks_new_event(monkeypatch):
    monitor = _load_monitor()
    msg = FakeMsg(_make_event(close_id="close-new-1"))
    fake_redis = FakeRedis([msg], set_results=[True])
    monkeypatch.setattr(monitor, "redis", fake_redis)
    monkeypatch.setattr(monitor.metrics, "update_trade_metrics", MagicMock())
    monkeypatch.setattr(monitor.telegram, "alert_trade_closed", AsyncMock())

    _run(monitor._trade_close_listener())

    assert msg.acked is True


def test_trade_close_listener_acks_duplicate_dedup(monkeypatch):
    monitor = _load_monitor()
    msg = FakeMsg(_make_event(close_id="close-dup-1"))
    fake_redis = FakeRedis([msg], set_results=[None])
    monkeypatch.setattr(monitor, "redis", fake_redis)
    update_metrics = MagicMock()
    alert_trade_closed = AsyncMock()
    monkeypatch.setattr(monitor.metrics, "update_trade_metrics", update_metrics)
    monkeypatch.setattr(monitor.telegram, "alert_trade_closed", alert_trade_closed)

    _run(monitor._trade_close_listener())

    assert msg.acked is True
    update_metrics.assert_not_called()
    alert_trade_closed.assert_not_awaited()
