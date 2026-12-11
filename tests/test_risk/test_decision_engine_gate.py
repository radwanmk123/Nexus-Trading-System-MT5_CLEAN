"""One decision gate for both entry paths (2026-12-10 incident).

Evidence that motivated these tests:
    11:02:29  nexus-executor  mt5.order.sent FILLED (ticket 47958695)
    11:03:04  nexus-risk      REJECT "DecisionEngine: regime=RANGING not tradable"

The agent graph filled a trade that the signal-stream gate rejected, because
``POST /api/risk/evaluate`` (REST) never called ``decide()``. The gate now lives
in ``services.nexus_risk.main._decision_engine_veto`` and both paths use it.
"""
from __future__ import annotations

import asyncio
import importlib
import inspect
import sys
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from shared.constants import RiskDecision
from shared.models import TradeProposal


def _run(coro):
    return asyncio.run(coro)


@pytest.fixture()
def risk(monkeypatch):
    mod = importlib.import_module("services.nexus_risk.main")
    monkeypatch.setattr(
        mod,
        "_decision_features",
        AsyncMock(return_value={"adx": 30.0, "atr": 5.0, "close": 3800.0}),
        raising=False,
    )
    monkeypatch.setattr(mod, "_economic_features", AsyncMock(return_value={}), raising=False)
    return mod


def test_both_entry_paths_use_the_same_gate(risk):
    """The stream consumer and the REST evaluator must not diverge again."""
    assert "_decision_engine_veto(" in inspect.getsource(risk._risk_stream_consumer)
    assert "_decision_engine_veto(" in inspect.getsource(risk._evaluate_proposal)


def test_gate_vetoes_a_ranging_market(risk, monkeypatch):
    monkeypatch.setattr(risk, "_decision_features", AsyncMock(return_value={"adx": 10.0, "atr": 5.0}))

    veto, reason, trace = _run(
        risk._decision_engine_veto(symbol="XAUUSD", conviction=0.8, entry=3800.0)
    )

    assert veto is True
    assert reason.startswith("DecisionEngine:")
    assert "regime=RANGING" in reason
    assert trace["timeframe"] == risk.DECISION_TF


def test_gate_passes_a_trending_market(risk):
    veto, reason, trace = _run(
        risk._decision_engine_veto(symbol="XAUUSD", conviction=0.8, entry=3800.0)
    )

    assert veto is False
    assert reason == ""
    assert trace.get("regime", {}).get("regime") == "TRENDING"


def test_gate_fails_open_on_internal_error(risk, monkeypatch):
    import services.nexus_decision as nd

    def boom(**kwargs):
        raise RuntimeError("gate exploded")

    monkeypatch.setattr(nd, "decide", boom)

    veto, reason, trace = _run(
        risk._decision_engine_veto(symbol="XAUUSD", conviction=0.8, entry=3800.0)
    )

    assert (veto, reason, trace) == (False, "", {})


def test_rest_evaluation_rejects_when_the_gate_vetoes(risk, monkeypatch):
    """A REST/precheck proposal must be rejected exactly like the stream."""
    monkeypatch.setattr(risk, "read_kill_switch", AsyncMock(return_value=(False, None)))
    monkeypatch.setattr(risk, "ALLOW_OFF_HOURS", False)
    monkeypatch.setattr(risk, "is_session_tradeable", lambda *_a, **_k: True)
    monkeypatch.setattr(
        risk,
        "_decision_engine_veto",
        AsyncMock(return_value=(True, "DecisionEngine: regime=RANGING not tradable (mode=trending_only)", {})),
    )

    proposal = TradeProposal(
        symbol="XAUUSD",
        direction="SELL",
        entry=3800.0,
        sl=3810.0,
        tp1=3780.0,
        conviction=0.77,
    )

    result = _run(risk._evaluate_proposal(proposal, {}, precheck=True))

    assert result["decision"] == RiskDecision.REJECT
    assert result["approved_size"] == 0.0
    assert result["violations"][0]["rule"] == "decision_engine"
    assert "DecisionEngine:" in result["violations"][0]["message"]
