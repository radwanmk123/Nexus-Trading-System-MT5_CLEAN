import asyncio
import importlib
import json
import sys
from pathlib import Path
from unittest.mock import AsyncMock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


def _run(coro):
    return asyncio.run(coro)


def _close_event(ex, close_id="deal:123"):
    return ex.TradeCloseEvent(
        trade_id="T1", symbol="XAUUSD", side="BUY",
        entry_price=2000.0, exit_price=2001.0, pnl_usd=10.0,
        reason="manual", opened_at="2026-01-01T00:00:00Z",
        deal_ticket=123, position_id=123, close_id=close_id,
    )


def _isolated(ex, tmp_path, monkeypatch):
    monkeypatch.setattr(ex, "TRADE_CLOSE_OUTBOX_DIR", tmp_path / "outbox")
    monkeypatch.setattr(ex, "TRADE_CLOSE_OUTBOX_QUARANTINE_DIR", tmp_path / "outbox_q")
    ex._RECENT_TRADE_CLOSE_EMITS.clear()
    ex._TRADE_CLOSE_PUBLISH_LOCKS.clear()
    monkeypatch.setattr(ex, "_trade_close_published_marker_seen", AsyncMock(return_value=False))
    monkeypatch.setattr(ex, "_mark_trade_close_published", AsyncMock())
    ex.redis = type("R", (), {"publish_event": AsyncMock()})()
    return ex


def test_close_intent_written_before_publish(monkeypatch, tmp_path):
    ex = _isolated(importlib.import_module("services.nexus_executor.main"), tmp_path, monkeypatch)
    event = _close_event(ex, close_id="deal:1001")
    expected = ex._trade_close_outbox_path("deal:1001")

    async def _publish_asserting(*args, **kwargs):
        assert expected.exists(), "close-intent/outbox must exist before publish call"
        envelope = json.loads(expected.read_text(encoding="utf-8"))
        assert envelope["close_id"] == "deal:1001"
        assert envelope["status"] == "pending_publish"

    ex.redis.publish_event = AsyncMock(side_effect=_publish_asserting)
    res = _run(ex._publish_trade_close_event(event, source_path="rest_close_position"))

    assert ex.redis.publish_event.await_count == 1
    assert res["published"] is True
    assert res["pending"] is False


def test_publish_failure_keeps_close_intent(monkeypatch, tmp_path):
    ex = _isolated(importlib.import_module("services.nexus_executor.main"), tmp_path, monkeypatch)
    event = _close_event(ex, close_id="deal:1002")
    intent = ex._trade_close_outbox_path("deal:1002")
    ex.redis.publish_event = AsyncMock(side_effect=RuntimeError("redis down"))

    res = _run(ex._publish_trade_close_event(event, source_path="rest_close_position"))

    assert res["published"] is False
    assert res["pending"] is True
    assert res["durable_outbox"] is True
    assert res["close_id"] == "deal:1002"
    assert intent.exists()
    envelope = json.loads(intent.read_text(encoding="utf-8"))
    assert envelope["close_id"] == "deal:1002"
    assert envelope["event"]["close_id"] == "deal:1002"


def test_intent_write_failure_prevents_publish(monkeypatch, tmp_path):
    ex = _isolated(importlib.import_module("services.nexus_executor.main"), tmp_path, monkeypatch)
    event = _close_event(ex, close_id="deal:1003")
    ex.redis.publish_event = AsyncMock()

    async def _boom(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(ex, "_ensure_trade_close_intent", AsyncMock(side_effect=_boom))
    res = _run(ex._publish_trade_close_event(event, source_path="rest_close_position"))

    assert ex.redis.publish_event.await_count == 0
    assert res["published"] is False
    assert res["durable_outbox"] is False
    assert res["pending"] is False
    assert not ex._trade_close_outbox_path("deal:1003").exists()
