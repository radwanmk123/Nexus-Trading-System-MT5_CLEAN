import asyncio
import importlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from shared.events import TradeCloseEvent


class FakeRedis:
    def __init__(self, fail_publish=False):
        self.fail_publish = fail_publish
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
        if self.fail_publish:
            raise RuntimeError("redis down")
        self.published.append((str(stream), event))
        return "1-0"


def _load_executor(monkeypatch, tmp_path, fail_publish=False):
    ex = importlib.import_module("services.nexus_executor.main")
    fake = FakeRedis(fail_publish=fail_publish)
    ex.redis = fake
    ex.redis.client = fake
    monkeypatch.setattr(ex, "TRADE_CLOSE_OUTBOX_DIR", tmp_path / "outbox")
    monkeypatch.setattr(ex, "TRADE_CLOSE_OUTBOX_QUARANTINE_DIR", tmp_path / "quarantine")
    ex._RECENT_TRADE_CLOSE_EMITS.clear()
    ex._TRADE_CLOSE_PUBLISH_LOCKS.clear()
    ex.TRADE_CLOSE_OUTBOX_DIR.mkdir(parents=True, exist_ok=True)
    ex.TRADE_CLOSE_OUTBOX_QUARANTINE_DIR.mkdir(parents=True, exist_ok=True)
    return ex


def _close_event(*, deal_ticket=999, trade_id="123"):
    return TradeCloseEvent(
        source="t",
        trade_id=trade_id,
        symbol="XAUUSD",
        side="BUY",
        position_id=55,
        deal_ticket=deal_ticket,
    )


def test_drain_quarantines_malformed_envelope(monkeypatch, tmp_path):
    ex = _load_executor(monkeypatch, tmp_path, fail_publish=False)
    bad = ex.TRADE_CLOSE_OUTBOX_DIR / "malformed.json"
    bad.write_text(
        json.dumps({"schema": 1, "close_id": "deal:999", "attempts": 0, "event": "not-a-dict"}),
        encoding="utf-8",
    )

    stats = asyncio.run(ex._drain_trade_close_outbox_once())

    assert stats["failed"] == 1
    assert stats["quarantined"] == 1
    assert stats["published"] == 0
    assert list(ex.TRADE_CLOSE_OUTBOX_DIR.glob("*.json")) == []
    quarantined = list(ex.TRADE_CLOSE_OUTBOX_QUARANTINE_DIR.glob("*.json"))
    assert len(quarantined) == 1
    payload = json.loads(quarantined[0].read_text(encoding="utf-8"))
    assert payload["quarantine_reason"] == "malformed_envelope"


def test_drain_quarantines_when_attempts_already_at_max(monkeypatch, tmp_path):
    ex = _load_executor(monkeypatch, tmp_path, fail_publish=False)
    monkeypatch.setattr(ex, "TRADE_CLOSE_OUTBOX_MAX_ATTEMPTS", 3)
    ev = _close_event()
    envelope = {
        "schema": 1,
        "close_id": "deal:999",
        "created_at": "2026-01-01T00:00:00+00:00",
        "attempts": 3,
        "last_error": "redis down",
        "event": ev.model_dump(mode="json"),
    }
    (ex.TRADE_CLOSE_OUTBOX_DIR / "deal_999.json").write_text(json.dumps(envelope), encoding="utf-8")

    stats = asyncio.run(ex._drain_trade_close_outbox_once())

    assert stats["quarantined"] == 1
    assert stats["published"] == 0
    assert list(ex.TRADE_CLOSE_OUTBOX_DIR.glob("*.json")) == []
    payload = json.loads(list(ex.TRADE_CLOSE_OUTBOX_QUARANTINE_DIR.glob("*.json"))[0].read_text(encoding="utf-8"))
    assert payload["quarantine_reason"] == "max_attempts:3"
    assert len(ex.redis.published) == 0


def test_drain_quarantines_when_retry_hits_max_attempts(monkeypatch, tmp_path):
    ex = _load_executor(monkeypatch, tmp_path, fail_publish=True)
    monkeypatch.setattr(ex, "TRADE_CLOSE_OUTBOX_MAX_ATTEMPTS", 2)
    ev = _close_event()
    envelope = {
        "schema": 1,
        "close_id": "deal:999",
        "created_at": "2026-01-01T00:00:00+00:00",
        "attempts": 1,
        "last_error": "redis down",
        "event": ev.model_dump(mode="json"),
    }
    (ex.TRADE_CLOSE_OUTBOX_DIR / "deal_999.json").write_text(json.dumps(envelope), encoding="utf-8")

    stats = asyncio.run(ex._drain_trade_close_outbox_once())

    assert stats["quarantined"] == 1
    assert stats["pending"] == 0
    assert list(ex.TRADE_CLOSE_OUTBOX_DIR.glob("*.json")) == []
    payload = json.loads(list(ex.TRADE_CLOSE_OUTBOX_QUARANTINE_DIR.glob("*.json"))[0].read_text(encoding="utf-8"))
    assert payload["quarantine_reason"] == "max_attempts:2"
    assert payload["attempts"] == 2
