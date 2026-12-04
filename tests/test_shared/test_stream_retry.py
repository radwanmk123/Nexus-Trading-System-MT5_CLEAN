import asyncio
import os

from shared.stream_retry import StreamRetryPolicy, handle_stream_message_failure


class _Msg:
    stream = "s"
    group = "g"
    consumer = "c"
    msg_id = "1-0"
    fields = {"a": "1"}
    acked = False
    async def ack(self):
        self.acked = True


class _R:
    def __init__(self, incr_value=1, xadd_exc=None):
        self.calls = []
        self.incr_value = incr_value
        self.xadd_exc = xadd_exc
    async def incr(self, *a, **k): self.calls.append(("incr", a, k)); return self.incr_value
    async def expire(self, *a, **k): self.calls.append(("expire", a, k)); return True
    async def xadd(self, *a, **k):
        self.calls.append(("xadd", a, k))
        if self.xadd_exc:
            raise self.xadd_exc
        return "1-1"
    async def delete(self, *a, **k): self.calls.append(("delete", a, k)); return 1


class _Redis:
    def __init__(self, incr_value=1, xadd_exc=None):
        self.r = _R(incr_value=incr_value, xadd_exc=xadd_exc)


def test_policy_disabled_by_default(monkeypatch):
    for k in list(os.environ):
        if k.startswith("NEXUS_STREAM_DLQ_"):
            monkeypatch.delenv(k, raising=False)
    p = StreamRetryPolicy.from_env()
    assert p.enabled is False
    assert p.max_attempts == 5


def test_disabled_handler_has_no_side_effects():
    msg = _Msg()
    redis = _Redis()
    out = asyncio.run(handle_stream_message_failure(
        redis, msg=msg, policy=StreamRetryPolicy(enabled=False), error=RuntimeError("boom"), service="svc"
    ))
    assert out == "disabled"
    assert msg.acked is False
    assert redis.r.calls == []


def test_retry_pending_increments_and_does_not_ack():
    msg = _Msg()
    redis = _Redis(incr_value=1)
    policy = StreamRetryPolicy(enabled=True, max_attempts=5, retry_ttl_sec=60)
    out = asyncio.run(handle_stream_message_failure(
        redis, msg=msg, policy=policy, error=RuntimeError("boom"), service="svc",
    ))
    assert out == "retry_pending"
    assert msg.acked is False
    assert ("incr", ("nexus:stream_retry:g:1-0",), {}) in redis.r.calls
    assert ("expire", ("nexus:stream_retry:g:1-0", 60), {}) in redis.r.calls
    assert not any(name == "xadd" for name, *_ in redis.r.calls)
    assert not any(name == "delete" for name, *_ in redis.r.calls)


def test_acked_dlq_publishes_acks_and_cleans_up():
    msg = _Msg()
    redis = _Redis(incr_value=5)
    policy = StreamRetryPolicy(enabled=True, max_attempts=5, retry_ttl_sec=60, dlq_maxlen=123)
    out = asyncio.run(handle_stream_message_failure(
        redis, msg=msg, policy=policy, error=ValueError("bad"), service="svc",
    ))
    assert out == "acked_dlq"
    assert msg.acked is True
    xadds = [(a, k) for name, a, k in redis.r.calls if name == "xadd"]
    assert len(xadds) == 1
    (stream, payload), kwargs = xadds[0]
    assert stream == "s:dlq"
    assert kwargs["maxlen"] == 123
    assert kwargs["approximate"] is True
    assert payload["original_stream"] == "s"
    assert payload["group"] == "g"
    assert payload["consumer"] == "c"
    assert payload["msg_id"] == "1-0"
    assert payload["attempts"] == "5"
    assert payload["service"] == "svc"
    assert payload["error_type"] == "ValueError"
    assert payload["error"] == "bad"
    assert payload["fields_json"] == '{"a": "1"}'
    assert ("delete", ("nexus:stream_retry:g:1-0",), {}) in redis.r.calls


def test_xadd_failure_falls_back_disabled_and_does_not_ack():
    msg = _Msg()
    redis = _Redis(incr_value=5, xadd_exc=RuntimeError("xadd down"))
    policy = StreamRetryPolicy(enabled=True, max_attempts=5, retry_ttl_sec=60)
    out = asyncio.run(handle_stream_message_failure(
        redis, msg=msg, policy=policy, error=RuntimeError("boom"), service="svc",
    ))
    assert out == "disabled"
    assert msg.acked is False
    assert any(name == "incr" for name, *_ in redis.r.calls)
    assert not any(name == "delete" for name, *_ in redis.r.calls)
