import asyncio
import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


class FakeMsg:
    def __init__(self, event, msg_id="1-0"):
        self.event = event
        self.msg_id = msg_id
        self.acked = False

    async def ack(self):
        self.acked = True


class FakeRedis:
    def __init__(self, messages):
        self._messages = list(messages)
        self.connected = False
        self.consume_calls = []

    async def connect(self):
        self.connected = True

    async def consume_stream(self, *args, **kwargs):
        self.consume_calls.append((args, kwargs))
        for msg in self._messages:
            yield msg


class RejectEvent:
    decision = "REJECT"
    data = {}


class BoomEvent:
    @property
    def decision(self):
        raise RuntimeError("boom")


def _run(coro):
    return asyncio.run(coro)


def test_execution_stream_consumer_acks_rejected_message(monkeypatch):
    ex = importlib.import_module("services.nexus_executor.main")
    msg = FakeMsg(RejectEvent(), msg_id="reject-1")
    fake = FakeRedis([msg])
    monkeypatch.setattr(ex, "redis", fake)

    _run(ex._execution_stream_consumer())

    assert fake.connected is True
    assert msg.acked is True


def test_execution_stream_consumer_acks_on_handler_exception(monkeypatch):
    ex = importlib.import_module("services.nexus_executor.main")
    msg = FakeMsg(BoomEvent(), msg_id="boom-1")
    fake = FakeRedis([msg])
    monkeypatch.setattr(ex, "redis", fake)

    _run(ex._execution_stream_consumer())

    assert msg.acked is True
