import asyncio
from pathlib import Path

from shared.events import TradeCloseEvent


class FakeRedis:
    def __init__(self, fail_publish=False):
        self.fail_publish = fail_publish
        self.published = []

    async def publish_event(self, stream, event):
        if self.fail_publish:
            raise RuntimeError("redis down")
        self.published.append((str(stream), event))
        return "1-0"


def _load_executor(monkeypatch, tmp_path, fail_publish=False):
    import importlib
    ex = importlib.import_module("services.nexus_executor.main")
    ex.redis = FakeRedis(fail_publish=fail_publish)
    monkeypatch.setattr(ex, "TRADE_CLOSE_OUTBOX_DIR", tmp_path / "outbox")
    monkeypatch.setattr(ex, "_RECENT_TRADE_CLOSE_EMITS", {})
    ex.TRADE_CLOSE_OUTBOX_DIR.mkdir(parents=True, exist_ok=True)
    return ex


def test_close_id_prefers_deal_ticket(monkeypatch, tmp_path):
    ex = _load_executor(monkeypatch, tmp_path)
    ev = TradeCloseEvent(source="t", trade_id="123", deal_ticket=999, position_id=55)
    assert ex._canonical_trade_close_id(ev) == "deal:999"


def test_publish_trade_close_outbox_on_failure(monkeypatch, tmp_path):
    ex = _load_executor(monkeypatch, tmp_path, fail_publish=True)
    ev = TradeCloseEvent(source="t", trade_id="123", symbol="XAUUSD", side="BUY", position_id=55, deal_ticket=999)
    res = asyncio.run(ex._publish_trade_close_event(ev, source_path="test"))
    assert res["published"] is False
    assert res["pending"] is True
    assert res["close_id"] == "deal:999"
    files = list((tmp_path / "outbox").glob("*.json"))
    assert len(files) == 1


def test_drain_publishes_outbox(monkeypatch, tmp_path):
    ex = _load_executor(monkeypatch, tmp_path, fail_publish=True)
    ev = TradeCloseEvent(source="t", trade_id="123", symbol="XAUUSD", side="BUY", position_id=55, deal_ticket=999)
    asyncio.run(ex._publish_trade_close_event(ev, source_path="test"))
    # now recover redis
    ex.redis.fail_publish = False
    stats = asyncio.run(ex._drain_trade_close_outbox_once())
    assert stats["published"] == 1
    assert list((tmp_path / "outbox").glob("*.json")) == []
    assert len(ex.redis.published) == 1


def test_duplicate_publish_skipped(monkeypatch, tmp_path):
    ex = _load_executor(monkeypatch, tmp_path, fail_publish=False)
    ev = TradeCloseEvent(source="t", trade_id="123", symbol="XAUUSD", side="BUY", position_id=55, deal_ticket=999)
    r1 = asyncio.run(ex._publish_trade_close_event(ev, source_path="test"))
    r2 = asyncio.run(ex._publish_trade_close_event(ev, source_path="test"))
    assert r1["duplicate"] is False
    assert r2["duplicate"] is True
    assert len(ex.redis.published) == 1
