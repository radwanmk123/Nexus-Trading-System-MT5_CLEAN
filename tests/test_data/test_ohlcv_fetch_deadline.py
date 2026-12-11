"""The OHLCV fetch deadline that keeps the publisher alive (2026-12-10).

Live evidence that motivated it: ``nexus-data`` restarted 14:44 UTC, published
until 14:56, then produced **no** ``ohlcv.*`` event of any kind for 40+ minutes
while ticks kept flowing and ``/health`` stayed ``healthy``. A single hung
``get_ohlcv`` call parked the whole loop, so every other timeframe stopped being
published too. These tests pin the deadline, the reuse of the stuck task (no
zombie pile-up) and the subprocess-kill path.
"""
import asyncio
from pathlib import Path

import pytest

import services.nexus_data.main as data_main


class _FakeMT5:
    def __init__(self, behaviour):
        self.behaviour = behaviour
        self.calls = 0

    async def get_ohlcv(self, symbol, tf, count):
        self.calls += 1
        return await self.behaviour(symbol, tf, count)


@pytest.fixture(autouse=True)
def _clean_registry():
    data_main._ohlcv_fetch_tasks.clear()
    yield
    for task in list(data_main._ohlcv_fetch_tasks.values()):
        task.cancel()
    data_main._ohlcv_fetch_tasks.clear()


@pytest.mark.asyncio
async def test_hung_fetch_raises_a_deadline_instead_of_blocking(monkeypatch):
    async def never(*_a):
        await asyncio.sleep(3600)

    monkeypatch.setattr(data_main, "mt5", _FakeMT5(never))
    monkeypatch.setattr(data_main, "OHLCV_FETCH_TIMEOUT_SEC", 0.1)

    with pytest.raises(data_main.OHLCVFetchDeadline):
        await data_main._fetch_ohlcv_with_deadline("XAUUSD", "M5", 500)


@pytest.mark.asyncio
async def test_the_stuck_task_is_reused_not_duplicated(monkeypatch):
    async def never(*_a):
        await asyncio.sleep(3600)

    fake = _FakeMT5(never)
    monkeypatch.setattr(data_main, "mt5", fake)
    monkeypatch.setattr(data_main, "OHLCV_FETCH_TIMEOUT_SEC", 0.05)

    for _ in range(3):
        with pytest.raises(data_main.OHLCVFetchDeadline):
            await data_main._fetch_ohlcv_with_deadline("XAUUSD", "M5", 500)

    # Christmas-tree fix would spawn a new hung task every cycle.
    assert fake.calls == 1
    assert len(data_main._ohlcv_fetch_tasks) == 1


@pytest.mark.asyncio
async def test_a_fast_fetch_returns_bars_and_clears_the_registry(monkeypatch):
    async def ok(symbol, tf, count):
        return [{"symbol": symbol, "tf": tf}]

    monkeypatch.setattr(data_main, "mt5", _FakeMT5(ok))
    bars = await data_main._fetch_ohlcv_with_deadline("XAUUSD", "M15", 500)
    assert bars == [{"symbol": "XAUUSD", "tf": "M15"}]
    assert data_main._ohlcv_fetch_tasks == {}


@pytest.mark.asyncio
async def test_fetch_errors_still_propagate_to_the_reconnect_logic(monkeypatch):
    async def boom(*_a):
        raise RuntimeError("MT5 worker timed out")

    monkeypatch.setattr(data_main, "mt5", _FakeMT5(boom))
    with pytest.raises(RuntimeError, match="MT5 worker timed out"):
        await data_main._fetch_ohlcv_with_deadline("XAUUSD", "M5", 500)
    assert data_main._ohlcv_fetch_tasks == {}


def test_publisher_uses_the_deadline_and_logs_timeouts():
    src = (Path("services/nexus_data/main.py")).read_text(encoding="utf-8")
    assert "bars = await _fetch_ohlcv_with_deadline(" in src
    assert "except OHLCVFetchDeadline" in src
    assert "ohlcv.fetch_timeout" in src
    # The publisher's own loop must not call mt5.get_ohlcv directly.
    assert "bars = await mt5.get_ohlcv(symbol, tf, OHLCV_BAR_COUNT)" not in src


def test_worker_kill_never_awaits_forever():
    src = (Path("services/nexus_data/mt5_connector.py")).read_text(encoding="utf-8")
    assert "def _kill_worker_tree(" in src
    assert "taskkill" in src
    assert "await asyncio.wait_for(proc.wait(), timeout=5)" in src
    # The old unbounded wait is what parked the loop inside the handler.
    assert "        await proc.wait()\n        raise TimeoutError" not in src
