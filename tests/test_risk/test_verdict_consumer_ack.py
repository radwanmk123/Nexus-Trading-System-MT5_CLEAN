import asyncio
import importlib
import sys
from pathlib import Path
from unittest.mock import AsyncMock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from shared.constants import RedisStream, RiskDecision
from shared.events import AgentVerdictEvent


class FakeMsg:
    def __init__(self, event):
        self.event = event
        self.acked = 0

    async def ack(self):
        self.acked += 1


class _FakeR:
    def __init__(self, set_result=True):
        self.set_result = set_result
        self.calls = []

    async def set(self, key, value, nx=False, ex=None):
        self.calls.append((key, value, nx, ex))
        return self.set_result


class FakeRedis:
    def __init__(self, messages):
        self.messages = list(messages)
        self.published = []
        self.r = _FakeR()

    async def connect(self):
        return None

    async def consume_stream(self, *args, **kwargs):
        for msg in self.messages:
            yield msg

    async def publish_event(self, stream, event):
        self.published.append((stream, event))
        return "0-1"


def _run(coro):
    return asyncio.run(coro)


def _load_risk(monkeypatch, messages, dedup_new=True):
    risk = importlib.import_module("services.nexus_risk.main")
    fake = FakeRedis(messages)
    fake.r = _FakeR(set_result=dedup_new)
    monkeypatch.setattr(risk, "redis", fake, raising=False)
    monkeypatch.setattr(risk, "_current_state", {
        "balance": 10000.0, "equity": 10000.0,
        "daily_loss_pct": 0.0, "open_positions_count": 0, "open_positions": [],
    }, raising=False)
    return risk, fake


def test_kill_switch_reject_acks_and_publishes_reject(monkeypatch):
    event = AgentVerdictEvent(
        source="agents", correlation_id="corr-ks",
        symbol="XAUUSD", verdict="BUY", conviction=80,
        data={"entry": 2000.0, "sl": 1995.0, "tp1": 2010.0},
    )
    msg = FakeMsg(event)
    risk, fake = _load_risk(monkeypatch, [msg])
    monkeypatch.setattr(risk, "read_kill_switch", AsyncMock(return_value=(True, {"reason": "manual"})))
    monkeypatch.setattr(risk, "_evaluate_proposal", AsyncMock(name="evaluate"), raising=False)

    _run(risk._risk_stream_consumer())

    assert msg.acked == 1
    assert len(fake.published) == 1
    stream, published = fake.published[0]
    assert stream == RedisStream.RISK_DECISION
    assert published.decision == RiskDecision.REJECT


def test_malformed_proposal_missing_entry_sl_is_acked_without_publish(monkeypatch):
    event = AgentVerdictEvent(
        source="agents", correlation_id="corr-bad",
        symbol="XAUUSD", verdict="WATCH", conviction=0.8,
        data={},
    )
    msg = FakeMsg(event)
    risk, fake = _load_risk(monkeypatch, [msg])
    monkeypatch.setattr(risk, "read_kill_switch", AsyncMock(return_value=(False, None)))
    monkeypatch.setattr(risk, "_evaluate_proposal", AsyncMock(name="evaluate"), raising=False)

    _run(risk._risk_stream_consumer())

    assert msg.acked == 1
    assert fake.published == []


def test_normal_publish_evaluates_publishes_decision_and_acks(monkeypatch):
    event = AgentVerdictEvent(
        source="agents", correlation_id="corr-ok",
        symbol="EURUSD", verdict="WATCH", conviction=0.8,
        data={"entry": 1.1000, "sl": 1.0900, "tp1": 1.1200},
    )
    msg = FakeMsg(event)
    risk, fake = _load_risk(monkeypatch, [msg])
    monkeypatch.setattr(risk, "read_kill_switch", AsyncMock(return_value=(False, None)))
    monkeypatch.setattr(risk, "_evaluate_proposal", AsyncMock(return_value={
        "decision": RiskDecision.APPROVE,
        "approved_size": 0.1,
        "violations": [],
    }), raising=False)

    _run(risk._risk_stream_consumer())

    assert msg.acked == 1
    assert len(fake.published) == 1
    stream, published = fake.published[0]
    assert stream == RedisStream.RISK_DECISION
    assert published.decision == RiskDecision.APPROVE


def test_handler_exception_is_acked(monkeypatch):
    event = AgentVerdictEvent(
        source="agents", correlation_id="corr-err",
        symbol="EURUSD", verdict="WATCH", conviction=0.8,
        data={"entry": 1.1000, "sl": 1.0900, "tp1": 1.1200},
    )
    msg = FakeMsg(event)
    risk, fake = _load_risk(monkeypatch, [msg])
    monkeypatch.setattr(risk, "read_kill_switch", AsyncMock(return_value=(False, None)))
    async def boom(*args, **kwargs):
        raise RuntimeError("boom")
    monkeypatch.setattr(risk, "_evaluate_proposal", boom, raising=False)

    _run(risk._risk_stream_consumer())

    assert msg.acked == 1
    # on error path consumer acks but does not publish a decision
    assert fake.published == []




def test_duplicate_verdict_correlation_is_acked_and_skipped(monkeypatch):
    event = AgentVerdictEvent(
        source="agents", correlation_id="corr-dup",
        symbol="EURUSD", verdict="WATCH", conviction=0.8,
        data={"entry": 1.1000, "sl": 1.0900, "tp1": 1.1200},
    )
    msg = FakeMsg(event)
    risk, fake = _load_risk(monkeypatch, [msg], dedup_new=False)
    monkeypatch.setattr(risk, "read_kill_switch", AsyncMock(return_value=(False, None)))
    evaluate = AsyncMock(name="evaluate")
    monkeypatch.setattr(risk, "_evaluate_proposal", evaluate, raising=False)

    _run(risk._risk_stream_consumer())

    assert msg.acked == 1
    assert evaluate.await_count == 0
    assert fake.published == []
