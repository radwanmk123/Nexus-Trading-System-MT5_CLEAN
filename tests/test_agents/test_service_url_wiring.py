"""Regression tests for the 2026-12-10 agent-tool outage.

Two defects, both silent:

1. ``services/nexus_agents/tools/*.py`` defaulted to ``http://localhost:800N``
   while the real services listen on ``90NN``. With no ``NEXUS_*_URL`` in
   ``.env`` every news/features call from ``nexus-agents`` hit a dead port.
2. ``finbert_score()`` built the transformers pipeline **inside the event loop**
   when the news service was unreachable, blocking uvicorn for ~80 s
   (``GET :9004/health`` measured 83.5 s).

These tests pin the single-source port mapping and the thread offload without
touching Redis, MT5, the network or a real model.
"""
from __future__ import annotations

import ast
import asyncio
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from shared.constants import SERVICE_PORTS  # noqa: E402
from shared.service_urls import data_service_url, service_url  # noqa: E402

TOOLS = ROOT / "services" / "nexus_agents" / "tools"


def test_service_url_uses_service_ports_table():
    assert service_url("NEXUS_NEWS_URL_NOT_SET", "nexus-news") == f"http://127.0.0.1:{SERVICE_PORTS['nexus-news']}"
    assert service_url("NEXUS_FEATURES_URL_NOT_SET", "nexus-features") == "http://127.0.0.1:9002"
    assert service_url("NEXUS_RISK_URL_NOT_SET", "nexus-risk") == "http://127.0.0.1:9006"
    assert service_url("NEXUS_EXECUTOR_URL_NOT_SET", "nexus-executor") == "http://127.0.0.1:9007"


def test_env_override_wins_and_is_normalised(monkeypatch):
    monkeypatch.setenv("NEXUS_NEWS_URL_TEST", "http://10.0.0.5:9999/")
    assert service_url("NEXUS_NEWS_URL_TEST", "nexus-news") == "http://10.0.0.5:9999"


def test_unknown_service_is_a_loud_error():
    with pytest.raises(KeyError):
        service_url("NEXUS_NOPE_URL", "nexus-does-not-exist")


def test_data_service_url_is_unchanged():
    # The pre-existing contract of this module must not regress.
    assert data_service_url().endswith(str(SERVICE_PORTS["nexus-data"]))


@pytest.mark.parametrize(
    ("filename", "env_var"),
    [
        ("analysis_tools.py", "NEXUS_FEATURES_URL"),
        ("market_tools.py", "NEXUS_FEATURES_URL"),
        ("news_tools.py", "NEXUS_NEWS_URL"),
        ("risk_tools.py", "NEXUS_RISK_URL"),
        ("risk_tools.py", "NEXUS_EXECUTOR_URL"),
        ("execution_tools.py", "NEXUS_EXECUTOR_URL"),
    ],
)
def test_no_dead_port_defaults_remain(filename, env_var):
    src = (TOOLS / filename).read_text(encoding="utf-8")
    assert "shared.service_urls" in src, f"{filename} must resolve URLs through shared.service_urls"
    # The dead pattern this fixes: os.getenv("NEXUS_X_URL", "http://localhost:800N")
    assert f'os.getenv("{env_var}", "http://localhost:80' not in src, (
        f"{filename} still falls back to a port in the 8000s for {env_var}"
    )


def test_news_tools_module_resolves_to_the_real_port():
    src = (TOOLS / "news_tools.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    names = {n.targets[0].id for n in tree.body if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)}
    assert "NEWS_SERVICE_URL" in names


def test_finbert_fallback_runs_in_a_worker_thread(monkeypatch):
    """The blocking pipeline call must not execute on the loop thread."""
    from services.nexus_agents.tools import news_tools

    calls: list[str] = []

    def fake_infer(text: str):
        import threading

        calls.append(text)
        assert threading.current_thread() is not threading.main_thread(), "FinBERT ran on the event loop thread"
        return {"text": text[:100], "label": "neutral", "score": 0.0}

    async def boom(*args, **kwargs):
        raise RuntimeError("news service down")

    monkeypatch.setattr(news_tools, "_finbert_infer", fake_infer)
    monkeypatch.setattr(news_tools, "new_client", boom)
    monkeypatch.setattr(news_tools, "FINBERT_FALLBACK_ENABLED", True)

    result = asyncio.run(news_tools.finbert_score("gold rallied on CPI"))

    assert result["label"] == "neutral"
    assert calls == ["gold rallied on CPI"]


def test_finbert_local_fallback_is_off_by_default(monkeypatch):
    """Default config must not spend minutes of CPU loading transformers."""
    from services.nexus_agents.tools import news_tools

    def must_not_run(text: str):  # pragma: no cover - asserted by not calling
        raise AssertionError("local FinBERT pipeline must stay disabled by default")

    async def boom(*args, **kwargs):
        raise RuntimeError("news service down")

    monkeypatch.setattr(news_tools, "_finbert_infer", must_not_run)
    monkeypatch.setattr(news_tools, "new_client", boom)
    monkeypatch.setattr(news_tools, "FINBERT_FALLBACK_ENABLED", False)
    # Reset the failure-cooldown stamp (2026-12-11): a previous test's failed
    # service call must not short-circuit this one into the cooldown path.
    monkeypatch.setattr(news_tools, "_finbert_last_failure_ts", 0.0)

    result = asyncio.run(news_tools.finbert_score("gold rallied on CPI"))

    assert result == {"text": "gold rallied on CPI", "label": "neutral", "score": 0.0, "source": "disabled"}


def test_finbert_pipeline_is_cached(monkeypatch):
    from services.nexus_agents.tools import news_tools

    builds: list[int] = []

    class FakePipe:
        def __call__(self, text):  # noqa: D401 - test double
            return [{"label": "positive", "score": 0.91}]

    def fake_load():
        builds.append(1)
        return FakePipe()

    news_tools._load_finbert.cache_clear()
    monkeypatch.setattr(news_tools, "_load_finbert", news_tools.lru_cache(maxsize=1)(fake_load))

    first = news_tools._finbert_infer("a")
    second = news_tools._finbert_infer("b")

    assert first["score"] == pytest.approx(0.91)
    assert second["label"] == "positive"
    assert len(builds) == 1, "the FinBERT pipeline must be built once per process"
