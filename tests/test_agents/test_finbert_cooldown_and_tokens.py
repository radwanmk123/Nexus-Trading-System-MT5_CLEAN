"""FinBERT failure cooldown + local token cap (2026-12-11).

Live evidence: during agent cycles the log repeated
``tools.finbert_service_failed`` every ~15s (one per headline). The news
service cold-loads FinBERT for minutes on first use, so each agents-side
call burned its full 15s timeout. The cooldown makes repeated calls return
neutral immediately until the window passes; a success clears it.

The token cap bounds local-model generation (800 configured tokens took
minutes per call on CPU); debate nodes only need a short statement.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pytest

from shared import setup_logger

setup_logger("test-agents")

import services.nexus_agents.agents.base_agent as ba
import services.nexus_agents.tools.news_tools as nt


# ── local token cap ──────────────────────────────────────────────────────────

def test_local_cap_default_400(monkeypatch):
    monkeypatch.delenv("NEXUS_AGENT_LLM_MAX_TOKENS", raising=False)
    assert ba._local_max_tokens(800) == 400
    assert ba._local_max_tokens(200) == 200  # below cap: unchanged


def test_local_cap_env_and_floor(monkeypatch):
    monkeypatch.setenv("NEXUS_AGENT_LLM_MAX_TOKENS", "123")
    assert ba._local_max_tokens(800) == 123
    monkeypatch.setenv("NEXUS_AGENT_LLM_MAX_TOKENS", "bogus")
    assert ba._local_max_tokens(800) == 400
    monkeypatch.setenv("NEXUS_AGENT_LLM_MAX_TOKENS", "10")
    assert ba._local_max_tokens(800) == 50  # floor


def test_get_llm_applies_cap_for_local_only(monkeypatch):
    import shared.llm_factory as factory

    captured = {}

    def fake_make_llm(**kwargs):
        captured.update(kwargs)
        return object()

    monkeypatch.setattr(factory, "make_llm", fake_make_llm)
    monkeypatch.setattr(factory, "resolve_provider", lambda: "local")
    monkeypatch.setenv("NEXUS_AGENT_LLM_MAX_TOKENS", "250")

    class _Dummy(ba.BaseAgent):
        async def invoke(self, state):
            return state

    # config {} -> requested tokens defaults to 800 in _get_llm
    _Dummy("T1", "Test Agent")._get_llm()
    assert captured["max_tokens"] == 250


# ── finbert cooldown ─────────────────────────────────────────────────────────

class _FakeClient:
    """Counts posts; always raises like a cold/timing-out news service."""

    def __init__(self, counter):
        self.counter = counter

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def post(self, url, json=None):
        self.counter["n"] += 1
        raise RuntimeError("service cold: timed out")


@pytest.fixture
def _reset_cooldown(monkeypatch):
    monkeypatch.setattr(nt, "_finbert_last_failure_ts", 0.0)
    monkeypatch.setattr(nt, "FINBERT_FAILURE_COOLDOWN_SEC", 60.0)
    monkeypatch.setattr(nt, "FINBERT_FALLBACK_ENABLED", False)


@pytest.mark.asyncio
async def test_failure_cooldown_suppresses_repeat_calls(_reset_cooldown, monkeypatch):
    counter = {"n": 0}
    monkeypatch.setattr(nt, "new_client", lambda timeout=None: _FakeClient(counter))

    first = await nt.finbert_score("gold rallies on weak CPI")
    assert counter["n"] == 1
    assert first["score"] == 0.0

    second = await nt.finbert_score("oil falls after OPEC rises")
    assert counter["n"] == 1, "cooldown must skip the service call entirely"
    assert second["source"] == "cooldown"


@pytest.mark.asyncio
async def test_cooldown_expires_and_retries(_reset_cooldown, monkeypatch):
    counter = {"n": 0}
    monkeypatch.setattr(nt, "new_client", lambda timeout=None: _FakeClient(counter))

    await nt.finbert_score("first headline")
    assert counter["n"] == 1

    # Simulate the window passing.
    monkeypatch.setattr(nt, "_finbert_last_failure_ts", time.monotonic() - 3600)
    await nt.finbert_score("second headline")
    assert counter["n"] == 2


@pytest.mark.asyncio
async def test_success_clears_cooldown(_reset_cooldown, monkeypatch):
    class _OkClient(_FakeClient):
        async def post(self, url, json=None):
            self.counter["n"] += 1

            class _Resp:
                status_code = 200

                def json(self):
                    return {"finbert_score": 0.42}

            return _Resp()

    counter = {"n": 0}
    monkeypatch.setattr(nt, "new_client", lambda timeout=None: _OkClient(counter))
    monkeypatch.setattr(nt, "_finbert_last_failure_ts", time.monotonic())

    # Inside the window: still skipped.
    skipped = await nt.finbert_score("headline")
    assert skipped["source"] == "cooldown" and counter["n"] == 0

    # Window passes -> real call succeeds and clears the failure stamp.
    monkeypatch.setattr(nt, "_finbert_last_failure_ts", time.monotonic() - 3600)
    ok = await nt.finbert_score("headline")
    assert ok["source"] == "nexus-news" and ok["score"] == 0.42
    assert nt._finbert_last_failure_ts == 0.0
