import asyncio
import importlib
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from shared.events import TradeCloseEvent


class FakeRedis:
    def __init__(self):
        self._cache = {}
        self.published = []

    async def get(self, key):
        return self._cache.get(key)

    async def set(self, key, value, ex=None, nx=False):
        if nx and key in self._cache:
            return None
        self._cache[key] = value
        return True

    async def publish_event(self, stream, event):
        self.published.append((stream, event))
        raise RuntimeError("redis down")


def _run(coro):
    return asyncio.run(coro)


def test_rest_pending_does_not_mark_emitted(monkeypatch, tmp_path):
    ex = importlib.import_module("services.nexus_executor.main")
    fake = FakeRedis()
    ex.redis = fake
    ex.redis.client = fake
    ex.TRADE_CLOSE_OUTBOX_DIR = tmp_path / "outbox"
    ex.TRADE_CLOSE_OUTBOX_QUARANTINE_DIR = tmp_path / "quarantine"
    ex._RECENT_TRADE_CLOSE_EMITS.clear()
    ex._TRADE_CLOSE_PUBLISH_LOCKS.clear()

    event = TradeCloseEvent(
        source="test",
        symbol="XAUUSD",
        side="BUY",
        entry_price=2000.0,
        exit_price=1990.0,
        pnl_usd=-10.0,
        pnl_pips=-100.0,
        trade_id="T1",
        position_id=123,
        deal_ticket=456,
    )

    result = _run(ex._publish_trade_close_event(event, source_path="rest_close_position"))
    assert result["pending"] is True
    assert result["published"] is False
    close_id = result["close_id"]
    # Regression: pending outbox must NOT be treated as already emitted.
    assert ex._seen_recent_trade_close_emit(close_id) is False
    # Durable marker must NOT be set on pending.
    assert fake._cache.get(f"nexus:trade_close:published:{close_id}") is None

    # Simulate publish recovery via drain: should publish, not skip-as-duplicate.
    async def ok_publish(stream, event):
        fake.published.append((stream, event))
        return "1-0"

    fake.publish_event = ok_publish
    stats = _run(ex._drain_trade_close_outbox_once())
    assert stats["published"] == 1
    assert stats["pending"] == 0
