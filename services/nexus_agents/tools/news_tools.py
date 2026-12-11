"""
News and sentiment tools used by the News Sentinel (A2) and other agents.
"""
from __future__ import annotations

import asyncio
import os
import time
from functools import lru_cache
from typing import Any

from shared.http_client import new_client
from shared.service_urls import service_url
import structlog

logger = structlog.get_logger(__name__)

# Was http://localhost:8005 (no service listens there) → every news/sentiment
# call failed silently and the FinBERT fallback below ran instead.
NEWS_SERVICE_URL = service_url("NEXUS_NEWS_URL", "nexus-news")

# FinBERT on CPU: the news service needs >180 s for its first load (measured
# 2026-12-10) and ~0.2 s once warm. A cold call must therefore never hold an
# agent cycle, so the service call is short and the local fallback is optional.
FINBERT_TIMEOUT_SEC = float(os.getenv("NEXUS_FINBERT_TIMEOUT_SEC", "30"))
FINBERT_SERVICE_TIMEOUT_SEC = float(os.getenv("NEXUS_FINBERT_SERVICE_TIMEOUT_SEC", "15"))
# Local transformers fallback is OFF by default: it costs minutes of CPU for a
# neutral result, and FinBERT reads macro gold news by company-sentiment logic
# (measured: "gold rallies sharply as CPI is much weaker" → -0.90). Enable only
# deliberately with NEXUS_AGENT_FINBERT=1.
FINBERT_FALLBACK_ENABLED = os.getenv("NEXUS_AGENT_FINBERT", "0").strip().lower() in {"1", "true", "yes", "on"}
# Failure cooldown: while the news service is cold, its first FinBERT load
# takes minutes server-side, so every headline used to burn a full 15s
# client timeout (5 identical tools.finbert_service_failed lines per cycle).
# After a failure, skip the service for a short window and answer neutral
# immediately; a success clears the cooldown.
FINBERT_FAILURE_COOLDOWN_SEC = float(os.getenv("NEXUS_FINBERT_FAILURE_COOLDOWN_SEC", "60"))
_finbert_last_failure_ts: float = 0.0


async def fetch_news(query: str) -> list[dict[str, Any]]:
    """Fetch latest news items matching the query from the news service."""
    try:
        async with new_client(timeout=5.0) as client:
            resp = await client.get(
                f"{NEWS_SERVICE_URL}/api/news/latest",
                params={"q": query, "limit": 20},
            )
            if resp.status_code == 200:
                data = resp.json()
                if isinstance(data, dict):
                    return data.get("items", [])
                if isinstance(data, list):
                    return data
    except Exception as exc:
        await logger.awarning("tools.fetch_news_failed", error=str(exc))

    return []


async def get_calendar(hours: int = 24) -> list[dict[str, Any]]:
    """Get upcoming economic calendar events within the specified hours."""
    try:
        async with new_client(timeout=5.0) as client:
            resp = await client.get(
                f"{NEWS_SERVICE_URL}/api/news/calendar",
                params={"hours": hours},
            )
            if resp.status_code == 200:
                data = resp.json()
                if isinstance(data, dict):
                    return data.get("events", data.get("items", []))
                if isinstance(data, list):
                    return data
    except Exception as exc:
        await logger.awarning("tools.get_calendar_failed", error=str(exc))

    return []


async def get_sentiment(symbol: str) -> dict[str, Any]:
    """Get aggregate sentiment score for a symbol."""
    try:
        async with new_client(timeout=5.0) as client:
            resp = await client.get(
                f"{NEWS_SERVICE_URL}/api/news/sentiment/{symbol}"
            )
            if resp.status_code == 200:
                return resp.json()
    except Exception as exc:
        await logger.awarning("tools.get_sentiment_failed", error=str(exc))

    return {"symbol": symbol, "score": 0.0, "label": "neutral", "sources": 0}


@lru_cache(maxsize=1)
def _load_finbert():
    """Build the FinBERT pipeline once per process (blocking, thread-only)."""
    from transformers import pipeline

    return pipeline(
        "sentiment-analysis",
        model="ProsusAI/finbert",
        tokenizer="ProsusAI/finbert",
        device=-1,
    )


def _finbert_infer(text: str) -> dict[str, Any] | None:
    """Synchronous FinBERT scoring — always called from a worker thread."""
    results = _load_finbert()(text[:512])
    if not results:
        return None
    r = results[0]
    label = r.get("label", "neutral").lower()
    score_val = r.get("score", 0.0)
    if label == "negative":
        score_val = -score_val
    elif label == "neutral":
        score_val = 0.0
    return {"text": text[:100], "label": label, "score": score_val}


async def finbert_score(text: str) -> dict[str, Any]:
    """
    Run FinBERT sentiment analysis on a text snippet.

    Calls the news service (``POST /api/news/analyze``, which owns FinBERT);
    falls back to a local transformers pipeline if that is unavailable.

    Two fixes on 2026-12-10: the endpoint used to be ``/api/finbert`` (never
    existed → 404 every call), and the local pipeline was built inline inside
    this coroutine, blocking the whole uvicorn event loop (~83 s ``/health``).
    The pipeline is now cached and executed in a worker thread.
    """
    global _finbert_last_failure_ts
    if (
        _finbert_last_failure_ts
        and (time.monotonic() - _finbert_last_failure_ts) < FINBERT_FAILURE_COOLDOWN_SEC
    ):
        return {"text": text[:100], "label": "neutral", "score": 0.0, "source": "cooldown"}

    try:
        async with new_client(timeout=FINBERT_SERVICE_TIMEOUT_SEC) as client:
            resp = await client.post(
                f"{NEWS_SERVICE_URL}/api/news/analyze",
                json={"text": text},
            )
            if resp.status_code == 200:
                data = resp.json()
                label = "neutral"
                score = float(data.get("finbert_score") or 0.0)
                if score > 0.05:
                    label = "positive"
                elif score < -0.05:
                    label = "negative"
                _finbert_last_failure_ts = 0.0
                return {"text": text[:100], "label": label, "score": score, "source": "nexus-news"}
    except Exception as exc:
        _finbert_last_failure_ts = time.monotonic()
        await logger.awarning("tools.finbert_service_failed", error=str(exc))

    if not FINBERT_FALLBACK_ENABLED:
        return {"text": text[:100], "label": "neutral", "score": 0.0, "source": "disabled"}

    try:
        result = await asyncio.wait_for(
            asyncio.to_thread(_finbert_infer, text), timeout=FINBERT_TIMEOUT_SEC
        )
        if result is not None:
            return result
    except Exception as exc:
        await logger.awarning("tools.finbert_fallback_failed", error=str(exc))

    return {"text": text[:100], "label": "neutral", "score": 0.0}
