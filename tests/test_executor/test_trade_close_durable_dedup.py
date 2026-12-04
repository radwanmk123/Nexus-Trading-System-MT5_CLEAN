import asyncio
import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from shared.events import TradeCloseEvent


class FakeRedis:
    def __init__(self):
        self.published = []
        self._cache = {}

    async def get(self, key):
        return self._cache.get(key)

    async def set(self, key, value, ex=None, nx=False):
        if nx and key in self._cache:
            return None
        self._cache[key] = value
        return True

    async def publish_event(self, stream, event):
        self.published.append((str(stream), event))
        return "1-0"


def _load_executor(monkeypatch, tmp_path):
    ex = importlib.import_module("services.nexus_executor.main")
    fake = FakeRedis()
    ex.redis = fake
    ex.redis.client = fake
    ex.redis._redis = fake
    monkeypatch.setattr(ex, "TRADE_CLOSE_OUTBOX_DIR", tmp_path / "outbox")
    monkeypatch.setattr(ex, "TRADE_CLOSE_OUTBOX_QUARANTINE_DIR", tmp_path / "quarantine")
    ex._RECENT_TRADE_CLOSE_EMITS.clear()
    ex._TRADE_CLOSE_PUBLISH_LOCKS.clear()
    ex.TRADE_CLOSE_OUTBOX_DIR.mkdir(parents=True, exist_ok=True)
    return ex


def test_durable_marker_prevents_restart_double_publish(monkeypatch, tmp_path):
    ex = _load_executor(monkeypatch, tmp_path)
    ev = TradeCloseEvent(
        source="t", trade_id="123", symbol="XAUUSD", side="BUY",
        position_id=55, deal_ticket=999,
    )
    r1 = asyncio.run(ex._publish_trade_close_event(ev, source_path="monitor"))
    assert r1["published"] is True
    assert len(ex.redis.published) == 1

    # Simulate restart: in-memory dedup cleared, durable marker remains in redis.
    ex._RECENT_TRADE_CLOSE_EMITS.clear()
    ex._TRADE_CLOSE_PUBLISH_LOCKS.clear()

    r2 = asyncio.run(ex._publish_trade_close_event(ev, source_path="drain"))
    assert r2["duplicate"] is True
    assert len(ex.redis.published) == 1


def test_drain_skips_publish_when_durable_marker_exists(monkeypatch, tmp_path):
    ex = _load_executor(monkeypatch, tmp_path)
    ev = TradeCloseEvent(
        source="t", trade_id="123", symbol="XAUUSD", side="BUY",
        position_id=55, deal_ticket=999,
    )
    # Simulate crash window: outbox file exists and durable marker is already set.
    close_id = "deal:999"
    ex._RECENT_TRADE_CLOSE_EMITS.clear()
    ex._TRADE_CLOSE_PUBLISH_LOCKS.clear()
    ex.redis._cache[f"nexus:trade_close:published:{close_id}"] = "1"
    outbox = ex.TRADE_CLOSE_OUTBOX_DIR / "deal_999.json"
    outbox.write_text('{"schema":1,"close_id":"deal:999","attempts":0,"event":' + ev.model_dump_json() + '}', encoding='utf-8')

    stats = asyncio.run(ex._drain_trade_close_outbox_once())

    assert stats["published"] == 1
    assert len(ex.redis.published) == 0
    assert not outbox.exists()

