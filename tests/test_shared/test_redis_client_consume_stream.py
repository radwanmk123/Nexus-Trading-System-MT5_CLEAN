import asyncio
from shared.events import TickEvent
from shared.redis_client import RedisClient


def _make_client(fake_redis):
    client = RedisClient.__new__(RedisClient)
    client._redis = fake_redis
    client._url = "redis://fake:6379/0"
    client._max_connections = 10
    client._decode_responses = True
    return client


def test_subscribe_stream_yields_event(fake_redis):
    client = _make_client(fake_redis)
    msg_fields = TickEvent(source="t", symbol="XAUUSD", bid=1.0, ask=1.1, last=1.05).to_stream_dict()
    fake_redis._xreadgroup_responses = [
        [("stream:ticks", [("1-0", msg_fields)])],
        asyncio.CancelledError(),
    ]

    async def run():
        out = []
        async for ev in client.subscribe_stream("stream:ticks", "g", "c"):
            out.append(ev)
        return out

    try:
        asyncio.run(run())
    except asyncio.CancelledError:
        pass

    # The wrapper should have yielded one Event and auto-acked
    # (CancelledError raised after loop continued past empty? we injected after first batch)
    assert len(fake_redis.xack_calls) >= 1
    assert fake_redis.xack_calls[0][2] == "1-0"


def test_consume_stream_manual_ack(fake_redis):
    client = _make_client(fake_redis)
    msg_fields = TickEvent(source="t", symbol="XAUUSD", bid=1.0, ask=1.1, last=1.05).to_stream_dict()
    fake_redis._xreadgroup_responses = [
        [("stream:ticks", [("1-0", msg_fields)])],
        asyncio.CancelledError(),
    ]

    async def run():
        async for msg in client.consume_stream("stream:ticks", "g", "c", auto_ack=False):
            assert msg.msg_id == "1-0"
            assert msg.event.symbol == "XAUUSD"
            assert fake_redis.xack_calls == []
            await msg.ack()
            break

    asyncio.run(run())
    assert fake_redis.xack_calls == [("stream:ticks", "g", "1-0")]


def test_consume_stream_reclaim_disabled_by_default(fake_redis):
    client = _make_client(fake_redis)
    fields = TickEvent(source="t", symbol="XAUUSD", bid=1.0, ask=1.1, last=1.05).to_stream_dict()
    fake_redis._xreadgroup_responses = [
        [("stream:ticks", [("1-0", fields)])],
        asyncio.CancelledError(),
    ]
    fake_redis._xautoclaim_responses = [("0-0", [("9-0", fields)])]

    out = []

    async def run():
        async for msg in client.consume_stream("stream:ticks", "g", "c"):
            out.append(msg)

    try:
        asyncio.run(run())
    except asyncio.CancelledError:
        pass

    assert fake_redis.xautoclaim_calls == []
    assert len(fake_redis._xautoclaim_responses) == 1
    assert [m.msg_id for m in out] == ["1-0"]


def test_consume_stream_reclaim_enabled_yields_claimed(fake_redis):
    client = _make_client(fake_redis)
    fields = TickEvent(source="t", symbol="XAUUSD", bid=1.0, ask=1.1, last=1.05).to_stream_dict()
    fake_redis._xautoclaim_responses = [("0-0", [("5-0", fields)])]
    fake_redis._xreadgroup_responses = [asyncio.CancelledError()]

    out = []

    async def run():
        async for msg in client.consume_stream(
            "stream:ticks", "g", "c",
            count=10, reclaim_min_idle_ms=1000, reclaim_interval_sec=30.0,
        ):
            out.append(msg)
            break

    asyncio.run(run())

    assert [m.msg_id for m in out] == ["5-0"]
    assert len(fake_redis.xautoclaim_calls) == 1
    call = fake_redis.xautoclaim_calls[0]
    assert call == {
        "stream": "stream:ticks", "group": "g", "consumer": "c",
        "min_idle_time": 1000, "start_id": "0-0", "count": 10,
    }
    assert len(fake_redis._xreadgroup_responses) == 1


def test_consume_stream_reclaim_error_falls_back_to_xreadgroup(fake_redis):
    client = _make_client(fake_redis)
    fields = TickEvent(source="t", symbol="XAUUSD", bid=1.0, ask=1.1, last=1.05).to_stream_dict()
    fake_redis._xautoclaim_responses = [RuntimeError("autoclaim unavailable")]
    fake_redis._xreadgroup_responses = [
        [("stream:ticks", [("1-0", fields)])],
        asyncio.CancelledError(),
    ]

    out = []

    async def run():
        async for msg in client.consume_stream("stream:ticks", "g", "c", reclaim_min_idle_ms=1000):
            out.append(msg)

    try:
        asyncio.run(run())
    except asyncio.CancelledError:
        pass

    assert len(fake_redis.xautoclaim_calls) == 1
    assert [m.msg_id for m in out] == ["1-0"]

