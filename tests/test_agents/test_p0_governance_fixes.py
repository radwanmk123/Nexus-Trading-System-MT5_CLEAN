"""P0 governance fixes — regression tests.

Covers the four P0 items approved on 2026-12-10 plus the bb_bandwidth unit fix:

  P0-1  one session source of truth (nexus-agents == nexus-risk)
  P0-2  no HMM override from a saturated / ambiguous posterior
  P0-3  institutional adjustment is a capped conviction penalty, not a
        threshold above the 0-100 scale
  P0-4  rejections carry their reason (message + Redis record)
  P1-1  bb_bandwidth percentage -> ratio normalisation

Run:
    .venv\\Scripts\\python -m pytest tests/test_agents/test_p0_governance_fixes.py -q
"""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

sessions = importlib.import_module("shared.sessions")
arbitrator = importlib.import_module("services.nexus_agents.agents.arbitrator")
regime_analyst = importlib.import_module("services.nexus_agents.agents.regime_analyst")
session_governor = importlib.import_module("services.nexus_agents.agents.session_governor")


# ── P0-1: session single source of truth ─────────────────────────────────────

def test_off_hours_window_is_not_tradeable():
    """21:00-22:00 UTC: the governor used to say SYDNEY while risk said OFF_HOURS."""
    assert sessions.detect_session(21) is sessions.TradingSession.OFF_HOURS
    assert sessions.is_session_tradeable("OFF_HOURS") is False
    # 20:59 is still New York, 22:00 becomes Sydney.
    assert sessions.detect_session(20) is sessions.TradingSession.NEW_YORK
    assert sessions.is_session_tradeable("NEW_YORK") is True
    assert sessions.detect_session(22) is sessions.TradingSession.SYDNEY
    assert sessions.is_session_tradeable("SYDNEY") is False


def test_weekend_market_closure_is_off_hours_and_not_tradeable():
    """The weekly closure must not look like a live session (Saturday 12:00 used to be OVERLAP)."""
    assert sessions.detect_session(12, 5) is sessions.TradingSession.OFF_HOURS   # Saturday
    assert sessions.detect_session(21, 4) is sessions.TradingSession.OFF_HOURS   # Friday close
    assert sessions.detect_session(20, 4) is sessions.TradingSession.NEW_YORK    # Friday, still open
    assert sessions.detect_session(21, 6) is sessions.TradingSession.OFF_HOURS   # Sunday pre-open
    assert sessions.detect_session(22, 6) is sessions.TradingSession.SYDNEY      # Sunday open
    for hour in range(24):
        assert sessions.is_session_tradeable(sessions.detect_session(hour, 5)) is False


def test_governor_and_risk_share_the_same_allowed_set():
    """nexus-risk must not keep a private copy of the allowed sessions."""
    assert sessions.TRADEABLE_SESSIONS, "allowed set must not be empty"
    for hour in range(24):
        session = sessions.detect_session(hour)
        expected = session.value in sessions.TRADEABLE_SESSIONS
        assert sessions.is_session_tradeable(session) is expected


def test_every_canonical_session_has_a_real_config_entry():
    """A missing key in sessions.yaml falls back to min_conviction=100."""
    agent = session_governor.SessionGovernorAgent(redis_client=None)
    for hour in range(24):
        config = agent._get_session_config(sessions.detect_session(hour).value)
        assert config.get("pairs"), f"fallback config used for hour {hour}"
        assert config.get("min_conviction") != 100


def test_governor_advisory_helper_now_delegates_to_the_canonical_detector():
    """The second hour table is gone; 21:00 UTC and Saturday both say OFF_HOURS."""
    agent = session_governor.SessionGovernorAgent(redis_client=None)
    assert agent._determine_session(21, 2) == "OFF_HOURS"
    assert agent._determine_session(12, 5) == "OFF_HOURS"   # Saturday was OVERLAP
    assert sessions.detect_session(21).value == "OFF_HOURS"
    for hour in range(24):
        assert agent._determine_session(hour, 2) == sessions.detect_session(hour, 2).value


# ── P0-2: HMM override guard ────────────────────────────────────────────────

@pytest.mark.parametrize(
    "label,confidence,probs,reason_prefix",
    [
        ("RANGING", 1.0, {"RANGING": 1.0, "TRENDING_UP": 0.0}, "saturated_posterior"),
        ("RANGING", 0.75, {"RANGING": 0.75, "TRENDING_UP": 0.60}, "ambiguous_posterior"),
        ("RANGING", 0.60, {"RANGING": 0.60, "TRENDING_UP": 0.10}, "low_confidence"),
        ("UNKNOWN", 0.90, {"RANGING": 0.90, "TRENDING_UP": 0.10}, "no_label"),
        ("RANGING", 0.9, {}, "insufficient_posterior"),
    ],
)
def test_hmm_override_blocked(label, confidence, probs, reason_prefix):
    allowed, reason = regime_analyst.hmm_override_allowed(label, confidence, probs)
    assert allowed is False
    assert reason.startswith(reason_prefix)


def test_hmm_override_allowed_for_a_real_posterior():
    allowed, reason = regime_analyst.hmm_override_allowed(
        "TRENDING_UP", 0.82, {"TRENDING_UP": 0.82, "RANGING": 0.12, "HIGH_VOLATILITY": 0.06}
    )
    assert allowed is True, reason


def test_hmm_override_needs_two_consecutive_updates():
    regime_analyst._HMM_LABEL_STATE.clear()
    first, seen = regime_analyst.note_hmm_label("TESTSYM", "RANGING")
    second, seen2 = regime_analyst.note_hmm_label("TESTSYM", "RANGING")
    assert (first, seen) == (False, 1)
    assert (second, seen2) == (True, 2)
    # a different label restarts the streak
    third, seen3 = regime_analyst.note_hmm_label("TESTSYM", "TRENDING_UP")
    assert (third, seen3) == (False, 1)


def test_one_hot_hmm_no_longer_overrides_a_trending_rule_regime():
    """The live incident: rule=TRENDING, HMM=one-hot RANGING 1.0."""
    regime_analyst._HMM_LABEL_STATE.clear()
    allowed, reason = regime_analyst.hmm_override_allowed(
        "RANGING", 1.0, {"RANGING": 1.0, "TRENDING_UP": 0.0}
    )
    regime_analyst.note_hmm_label("XAUUSD", "RANGING")
    assert allowed is False
    assert "saturated" in reason


# ── P0-3: institutional adjustment ─────────────────────────────────────────

def test_institutional_adjustment_is_a_capped_penalty():
    out = arbitrator.apply_institutional_adjustment(90, 40)   # live: 15+25
    assert out["applied"] == 15
    assert out["conviction"] == 75
    assert out["threshold"] == 70


def test_institutional_penalty_never_blocks_a_perfect_signal():
    out = arbitrator.apply_institutional_adjustment(100, 40)
    assert out["conviction"] == 85
    assert out["conviction"] >= out["threshold"]


def test_institutional_penalty_can_still_downgrade_weak_signals():
    out = arbitrator.apply_institutional_adjustment(72, 15)
    assert out["conviction"] == 57
    assert out["conviction"] < out["threshold"]


def test_favourable_adjustment_never_inflates_conviction():
    out = arbitrator.apply_institutional_adjustment(80, -20)
    assert out["conviction"] == 80
    assert out["applied"] == 0


def test_effective_threshold_is_hard_capped():
    out = arbitrator.apply_institutional_adjustment(80, 0, base_threshold=120)
    assert out["threshold"] == arbitrator._MAX_EFFECTIVE_THRESHOLD <= 95


# ── P1-1: bb_bandwidth unit ────────────────────────────────────────────────

def test_bb_bandwidth_percentage_is_normalised():
    agent = regime_analyst.RegimeAnalystAgent(redis_client=None)
    base = {
        "adx": 40.0,
        "di_plus": 0.0,
        "di_minus": 0.0,
        "atr_normalized": 0.3,
        "rsi": 60.0,
        "trend_score": 0.0,
        "trend_direction": "NEUTRAL",
        "vol_regime": "LOW",
        "macd_histogram": 0.1,
    }
    # raw percentage (3.22) must not be read as "wide bands" (+15)
    pct = agent._classify_regime({**base, "bb_bandwidth": 3.22})
    as_ratio = agent._classify_regime({**base, "bb_bandwidth": 0.0322})
    assert pct["bb_bandwidth"] == pytest.approx(0.0322, abs=1e-6)
    assert pct["regime"] == as_ratio["regime"] == "RANGING"


def test_bb_squeeze_is_reachable():
    agent = regime_analyst.RegimeAnalystAgent(redis_client=None)
    feats = {
        "adx": 10.0, "di_plus": 0.0, "di_minus": 0.0, "atr_normalized": 0.9,
        "rsi": 50.0, "trend_score": 0.0, "trend_direction": "NEUTRAL",
        "vol_regime": "HIGH", "macd_histogram": 0.9,
        # bands are the authoritative source: (100.8-100.0)/100.4 = 0.008
        "bb_upper": 100.8, "bb_lower": 100.0, "bb_mid": 100.4,
        "bb_bandwidth": 0.8,
    }
    out = agent._classify_regime(feats)
    assert out["bb_bandwidth"] == pytest.approx(0.00797, abs=1e-4)
    # 0.008 ratio < 0.015 squeeze + ATR expansion + momentum + HIGH vol
    assert out["regime"] == "BREAKOUT"


# ── P0-4: rejection transparency ───────────────────────────────────────────

def test_trade_executor_records_the_reject_reason():
    mod = importlib.import_module("services.nexus_agents.agents.trade_executor")
    assert hasattr(mod.TradeExecutorAgent, "_note_rejection")
    src = Path(mod.__file__).read_text(encoding="utf-8")
    assert 'order["reject_reason"] = reason' in src
    assert "nexus:executor:last_rejection" in src


# ── P0-2 (shared guard used by nexus-ml too) ───────────────────────────────

def test_combine_regime_keeps_rule_when_posterior_is_saturated():
    rg = importlib.import_module("shared.regime_guard")
    out = rg.combine_regime(
        "TRENDING", "RANGING", 1.0,
        {"RANGING": 1.0, "TRENDING_UP": 0.0, "TRENDING_DOWN": 0.0, "HIGH_VOLATILITY": 0.0},
        mapped="RANGING",
    )
    assert out["regime"] == "TRENDING"
    assert out["source"] == "rule_based"
    assert out["hmm_override"]["reason"].startswith("saturated_posterior")


def test_combine_regime_applies_an_informative_posterior():
    rg = importlib.import_module("shared.regime_guard")
    out = rg.combine_regime(
        "TRENDING", "RANGING", 0.72,
        {"RANGING": 0.72, "TRENDING_UP": 0.12, "TRENDING_DOWN": 0.10, "HIGH_VOLATILITY": 0.06},
        mapped="RANGING", confirmed=True,
    )
    assert out["regime"] == "RANGING"
    assert out["source"] == "hmm"
    assert out["hmm_override"]["applied"] is True


def test_combine_regime_needs_confirmation_before_overriding():
    rg = importlib.import_module("shared.regime_guard")
    out = rg.combine_regime(
        "TRENDING", "RANGING", 0.72,
        {"RANGING": 0.72, "TRENDING_UP": 0.12}, mapped="RANGING", confirmed=False,
    )
    assert out["regime"] == "TRENDING" and out["source"] == "rule_based"


def test_ml_regime_publisher_uses_the_shared_guard():
    """The writer of nexus:regime:current must not keep its own 0.65 threshold."""
    src = (
        Path(__file__).resolve().parents[2]
        / "services" / "nexus_ml" / "traders_api.py"
    ).read_text(encoding="utf-8")
    assert "from shared.regime_guard import combine_regime, note_hmm_label" in src
    assert "combine_regime(" in src
    assert '"hmm_override": hmm_override' in src
    assert "HMM posterior saturated" in src


# ── P0-1 (wire level): the flag must survive the LangGraph channels ─────────

def test_agent_state_declares_session_tradeable():
    state_mod = importlib.import_module("services.nexus_agents.state")
    assert "session_tradeable" in state_mod.AgentState.__annotations__
    assert state_mod.AgentStateModel().session_tradeable is False


def test_langgraph_keeps_session_tradeable_between_nodes():
    """Undeclared TypedDict keys are silently dropped by StateGraph."""
    lg = importlib.import_module("langgraph.graph")
    state_mod = importlib.import_module("services.nexus_agents.state")
    seen: dict[str, object] = {}

    def producer(state):
        state["session_tradeable"] = False
        state["session"] = "OFF_HOURS"
        return state

    def consumer(state):
        seen["value"] = state.get("session_tradeable")
        return state

    g = lg.StateGraph(state_mod.AgentState)
    g.add_node("producer", producer)
    g.add_node("consumer", consumer)
    g.set_entry_point("producer")
    g.add_edge("producer", "consumer")
    g.add_edge("consumer", lg.END)
    out = g.compile().invoke(state_mod.validate_state({"symbol": "XAUUSD"}))

    assert seen["value"] is False
    assert out["session_tradeable"] is False

# ── P0-1b: the governor must not publish capacity it has withdrawn ───────────


def _governor_state(symbol: str = "XAUUSD") -> dict:
    return {"symbol": symbol, "messages": [], "errors": [], "cycle_id": "test"}


def _no_llm(self, **_kwargs):
    raise RuntimeError("llm offline (test)")


def test_advisory_session_table_no_longer_has_its_own_hours():
    """`_determine_session` must delegate: the old table said 21:00 -> SYDNEY."""
    gov = session_governor.SessionGovernorAgent(redis_client=None)
    assert gov._determine_session(21, 2) == "OFF_HOURS"
    assert gov._determine_session(20, 4) == "NEW_YORK"     # Friday, still open
    assert gov._determine_session(12, 5) == "OFF_HOURS"    # Saturday, closed
    for hour in range(24):
        assert gov._determine_session(hour, 2) == sessions.detect_session(hour, 2).value


@pytest.mark.asyncio
async def test_governor_zeroes_capacity_when_session_not_tradeable(monkeypatch):
    gov = session_governor.SessionGovernorAgent(redis_client=None)
    monkeypatch.setattr(
        session_governor, "detect_session_now",
        lambda: sessions.TradingSession.NEW_YORK,
    )
    monkeypatch.setattr(session_governor, "is_session_tradeable", lambda _s: False)
    monkeypatch.setattr(session_governor.SessionGovernorAgent, "_get_llm", _no_llm)

    out = await gov.invoke(_governor_state())

    assert out["session"] == "NEW_YORK"
    assert out["session_tradeable"] is False
    msg = [m for m in out["messages"] if m.get("type") == "session"][-1]
    assert msg["max_trades"] == 0, "a blocked session must not advertise capacity"
    assert msg["tradeable"] is False


@pytest.mark.asyncio
async def test_pair_ineligibility_does_not_rename_the_session(monkeypatch):
    gov = session_governor.SessionGovernorAgent(redis_client=None)
    monkeypatch.setattr(
        session_governor, "detect_session_now",
        lambda: sessions.TradingSession.NEW_YORK,
    )
    monkeypatch.setattr(session_governor, "is_session_tradeable", lambda _s: True)
    monkeypatch.setattr(session_governor.SessionGovernorAgent, "_get_llm", _no_llm)

    out = await gov.invoke(_governor_state(symbol="EURUSD"))

    assert out["session"] == "NEW_YORK", "the session is a clock fact, not a pair fact"
    assert out["session_tradeable"] is False
    msg = [m for m in out["messages"] if m.get("type") == "session"][-1]
    assert msg["mode"] == "pair_not_eligible"
    assert msg["max_trades"] == 0


# ── Manual evaluate endpoint: features must be hydrated, not assumed empty ───


def _agents_main():
    return importlib.import_module("services.nexus_agents.main")


def test_signal_stream_fields_are_parsed_back_to_numbers():
    main = _agents_main()
    fields = {
        "symbol": "XAUUSD",
        "direction": "SELL",
        "confidence": "0.6485154117856707",
        "features.rsi": "59.913518",
        "features.adx": "24.879617",
        "ml_scores.lstm": "-0.507921576499939",
    }
    parsed = main._signal_from_stream_fields(fields, "xauusd")
    assert parsed is not None
    signal, features = parsed
    assert features["rsi"] == pytest.approx(59.913518)
    assert features["adx"] == pytest.approx(24.879617)
    assert signal["direction"] == "SELL"
    assert signal["confidence"] == pytest.approx(0.6485154117856707)
    assert signal["ml_scores"]["lstm"] == pytest.approx(-0.507921576499939)


def test_signal_stream_fields_reject_other_symbols_and_empty_features():
    main = _agents_main()
    assert main._signal_from_stream_fields({"symbol": "EURUSD", "features.rsi": "50"}, "XAUUSD") is None
    assert main._signal_from_stream_fields({"symbol": "XAUUSD", "direction": "BUY"}, "XAUUSD") is None


@pytest.mark.asyncio
async def test_latest_signal_snapshot_scans_until_the_symbol_matches(monkeypatch):
    main = _agents_main()
    rows = [
        ("3-0", {"symbol": "EURUSD", "features.rsi": "50", "direction": "BUY", "confidence": "0.4"}),
        ("2-0", {"symbol": "XAUUSD", "features.rsi": "61.2", "direction": "SELL", "confidence": "0.65"}),
    ]

    class _FakeRedis:
        async def xrevrange(self, _key, count=0):
            return rows

    class _FakeClient:
        r = _FakeRedis()

    monkeypatch.setattr(main, "redis_client", _FakeClient())
    signal, features = await main._latest_signal_snapshot("XAUUSD")
    assert features["rsi"] == pytest.approx(61.2)
    assert signal["direction"] == "SELL"
    assert signal["confidence"] == pytest.approx(0.65)


@pytest.mark.asyncio
async def test_latest_signal_snapshot_survives_a_missing_stream(monkeypatch):
    main = _agents_main()

    class _BrokenRedis:
        async def xrevrange(self, _key, count=0):
            raise RuntimeError("no such stream")

    class _FakeClient:
        r = _BrokenRedis()

    monkeypatch.setattr(main, "redis_client", _FakeClient())
    assert await main._latest_signal_snapshot("XAUUSD") == ({}, {})


def test_manual_evaluate_cycle_hydrates_missing_features():
    main = _agents_main()
    src = Path(main.__file__).read_text(encoding="utf-8")
    assert "if not features or not ml_signal:" in src
    assert "_latest_signal_snapshot(symbol)" in src


# ── Order submission must outlive a real broker round trip ──────────────────


def test_order_submit_timeout_outlives_a_real_fill():
    """10s was too short: the executor filled 3s after the agent gave up (11:02 UTC)."""
    import inspect

    execution_tools = importlib.import_module("services.nexus_agents.tools.execution_tools")
    assert execution_tools.ORDER_SUBMIT_TIMEOUT_S >= 30
    src = inspect.getsource(execution_tools.send_order)
    assert "new_client(timeout=ORDER_SUBMIT_TIMEOUT_S)" in src
    assert "timeout=10.0" not in src

