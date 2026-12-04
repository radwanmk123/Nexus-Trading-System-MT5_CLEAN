import asyncio
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from services.nexus_risk import main as risk_main
from shared.constants import RedisStream
from shared.events import TradeCloseEvent
from shared.redis_client import RedisClient


def _make_client(fake_redis: object) -> RedisClient:
    client = RedisClient.__new__(RedisClient)
    client._redis = fake_redis
    client._url = "redis://fake:6379/0"
    client._max_connections = 10
    client._decode_responses = True
    return client


def _run_one_message(monkeypatch: pytest.MonkeyPatch, fake_redis, event: TradeCloseEvent) -> None:
    client = _make_client(fake_redis)
    monkeypatch.setattr(risk_main, "redis", client)

    async def _noop(*args, **kwargs):
        return None

    monkeypatch.setattr(risk_main, "_add_nexus_daily_pnl", _noop)
    monkeypatch.setattr(risk_main, "_update_direction_streak", _noop)
    monkeypatch.setattr(risk_main, "_cache_risk_state", _noop)
    monkeypatch.setattr(risk_main, "set_kill_switch", _noop)

    class _Tilt:
        value = "NORMAL"

    anti_tilt = risk_main.anti_tilt
    monkeypatch.setattr(anti_tilt, "update", lambda _r: _Tilt())
    monkeypatch.setattr(anti_tilt, "get_state_dict", lambda: {"consecutive_losses": 0})
    monkeypatch.setattr(anti_tilt, "persist_to_redis", _noop)

    fake_redis._xreadgroup_responses = [
        [(str(RedisStream.TRADE_CLOSE), [("1-0", event.to_stream_dict())])],
        asyncio.CancelledError(),
    ]

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(risk_main._trade_close_consumer())


def test_trade_close_external_ignored_is_acked(monkeypatch: pytest.MonkeyPatch, fake_redis):
    event = TradeCloseEvent(
        source="test",
        symbol="XAUUSD",
        side="BUY",
        pnl_usd=-10.0,
        deal_ticket=1001,
        close_id="close-1001",
        data={"source": "manual"},
    )
    _run_one_message(monkeypatch, fake_redis, event)
    assert fake_redis.xack_calls == [
        (str(RedisStream.TRADE_CLOSE), risk_main._TRADE_CLOSE_CG, "1-0")
    ]


def test_trade_close_duplicate_is_acked(monkeypatch: pytest.MonkeyPatch, fake_redis):
    event = TradeCloseEvent(
        source="test",
        symbol="XAUUSD",
        side="BUY",
        pnl_usd=-10.0,
        deal_ticket=1002,
        close_id="close-1002",
        data={"source": "nexus:genai"},
    )
    dedup_key = risk_main._TRADE_CLOSE_DEDUP_KEY.format(identity="close:close-1002")
    fake_redis._cache[dedup_key] = "1"
    _run_one_message(monkeypatch, fake_redis, event)
    assert fake_redis.xack_calls == [
        (str(RedisStream.TRADE_CLOSE), risk_main._TRADE_CLOSE_CG, "1-0")
    ]


def test_trade_close_processed_is_acked(monkeypatch: pytest.MonkeyPatch, fake_redis):
    event = TradeCloseEvent(
        source="test",
        symbol="XAUUSD",
        side="BUY",
        pnl_usd=25.0,
        size=0.1,
        deal_ticket=1003,
        close_id="close-1003",
        data={"source": "nexus:genai"},
    )
    _run_one_message(monkeypatch, fake_redis, event)
    assert fake_redis.xack_calls == [
        (str(RedisStream.TRADE_CLOSE), risk_main._TRADE_CLOSE_CG, "1-0")
    ]
