"""
Nexus Data Service — FastAPI application.

Exposes tick / OHLCV query endpoints and manages the lifecycle of every
data-feed connector, the DuckDB store, and the Redis tick cache.
"""
from __future__ import annotations

import asyncio
import math
import os
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Any

import structlog
from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field

from shared.constants import RedisStream, SERVICE_PORTS, SUPPORTED_TIMEFRAMES
from shared.events import TickEvent, OHLCVEvent
from shared.bar_contract import make_bar_id, race_guard_accept, validate_ohlcv_bar
from shared.models import Tick, OHLCV
from shared.nexus_trades import strategy_from_comment as _strategy_from_comment
from shared.redis_client import RedisClient

from .duckdb_store import DataStore
from .backfill import BackfillRunner
from .redis_cache import TickCache
from .mt5_connector import MT5Connector
from .feed_watchdog import stale_reconnect_due
from . import economic_store
from .ibkr_connector import IBKRConnector
from .ccxt_connector import CCXTConnector

from shared import setup_logger as _setup_logger
_setup_logger("nexus-data")
log = structlog.get_logger("nexus_data")

# ── Configuration from env ───────────────────────────────────────────────────

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
DUCKDB_PATH = os.getenv("DUCKDB_PATH", "./data/nexus.duckdb")
# D-03: baseline for reconcile() — MT5.balance − initial − Σ(trades.pnl).
INITIAL_BALANCE = float(os.getenv("NEXUS_INITIAL_BALANCE", "100000.0"))
RECONCILE_INTERVAL_SEC = int(os.getenv("NEXUS_RECONCILE_INTERVAL_SEC", "3600"))
RECONCILE_AFTER_CLOSE_MIN_SEC = 60
# D-03: MT5 deal journal must be fresh for EVERY traded symbol, not just the
# primary one. XAUUSDs vs XAUUSD produced a false "missing_in_mt5" warning.
JOURNAL_SYNC_TTL_SEC = int(os.getenv("NEXUS_JOURNAL_SYNC_TTL_SEC", "3600"))
JOURNAL_SYNC_DAYS = int(os.getenv("NEXUS_JOURNAL_SYNC_DAYS", "90"))
_journal_last_sync: dict[str, float] = {}
_journal_sync_lock = asyncio.Lock()

MT5_LOGIN = int(os.getenv("MT5_LOGIN", "0"))
MT5_PASSWORD = os.getenv("MT5_PASSWORD", "")
MT5_SERVER = os.getenv("MT5_SERVER", "")
MT5_PATH = os.getenv("MT5_PATH", "")

IBKR_HOST = os.getenv("IBKR_HOST", "127.0.0.1")
IBKR_PORT = int(os.getenv("IBKR_PORT", "7497"))
IBKR_CLIENT_ID = int(os.getenv("IBKR_CLIENT_ID", "1"))

CCXT_EXCHANGE = os.getenv("CCXT_EXCHANGE", "binance")
CCXT_API_KEY = os.getenv("CCXT_API_KEY", "")
CCXT_SECRET = os.getenv("CCXT_SECRET", "")

DEFAULT_BROKER = os.getenv("DEFAULT_BROKER", "mt5")
# Production default: MT5-only real data. Set NEXUS_DATA_SYNTHETIC_FALLBACK=1 only for offline dev.
SYNTHETIC_FALLBACK = os.getenv("NEXUS_DATA_SYNTHETIC_FALLBACK", "0").lower() in (
    "1",
    "true",
    "yes",
)

# Symbols to stream on startup (comma-separated env var); logical names (aliases → broker via MT5_SYMBOL_ALIASES).
STREAM_SYMBOLS = [
    s.strip().upper().replace("/", "")
    for s in os.getenv(
        "STREAM_SYMBOLS", "XAUUSD"
    ).split(",")
    if s.strip()
]

# ── Shared instances ─────────────────────────────────────────────────────────

redis_client = RedisClient(url=REDIS_URL)
data_store = DataStore(db_path=DUCKDB_PATH)
tick_cache = TickCache(redis_client)

mt5 = MT5Connector()
ibkr = IBKRConnector()
ccxt_conn = CCXTConnector()

backfill = BackfillRunner(redis_client=redis_client, data_store=data_store, mt5_connector=mt5)

_streaming_tasks: list[asyncio.Task] = []


def _base_price(symbol: str) -> float:
    s = symbol.upper()
    if s.startswith("XAU"):
        return 2350.0
    if s.startswith("BTC"):
        return 65000.0
    if "JPY" in s:
        return 155.0
    return 1.08


def _logical_symbol(symbol: str) -> str:
    """Map a broker symbol (e.g. XAUUSDs) back to the logical stream symbol.

    Cache/stream keys use the logical name from STREAM_SYMBOLS (alias KEY),
    while API endpoints uppercase URL symbols; an alias VALUE (XAUUSDs)
    uppercased (XAUUSDS) must map back to its KEY (XAUUSD) or cache reads
    always miss.
    """
    try:
        from .mt5_connector import parse_mt5_symbol_aliases
        aliases = parse_mt5_symbol_aliases()
    except Exception:
        return symbol
    if symbol in aliases:
        return symbol
    for k, v in aliases.items():
        if v.upper() == symbol:
            return k
    return symbol


def _synthetic_tick(symbol: str) -> Tick:
    now = datetime.now(timezone.utc)
    seed = sum(ord(c) for c in symbol)
    base = _base_price(symbol)
    wiggle = math.sin(now.timestamp() / 60 + seed) * base * 0.0005
    bid = base + wiggle
    spread = 0.25 if symbol.startswith("XAU") else 0.00015
    return Tick(symbol=symbol, bid=bid, ask=bid + spread, timestamp=now)


def _synthetic_ohlcv(symbol: str, timeframe: str, limit: int) -> list[OHLCV]:
    minutes = {
        "M1": 1,
        "M5": 5,
        "M15": 15,
        "M30": 30,
        "H1": 60,
        "H4": 240,
        "D1": 1440,
    }.get(timeframe, 15)
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    base = _base_price(symbol)
    amp = base * (0.0015 if not symbol.startswith("BTC") else 0.004)
    seed = sum(ord(c) for c in symbol + timeframe)
    out: list[OHLCV] = []
    for i in range(limit - 1, -1, -1):
        ts = now - timedelta(minutes=minutes * i)
        x = (limit - i + seed) / 8.0
        close = base + math.sin(x) * amp + math.sin(x / 3) * amp * 0.5
        open_ = base + math.sin(x - 0.2) * amp + math.sin((x - 0.2) / 3) * amp * 0.5
        high = max(open_, close) + amp * 0.2
        low = min(open_, close) - amp * 0.2
        out.append(OHLCV(
            symbol=symbol,
            timeframe=timeframe,
            open=open_,
            high=high,
            low=low,
            close=close,
            volume=100 + abs(math.sin(x)) * 900,
            timestamp=ts,
        ))
    return out


# ── Tick ingestion callback ──────────────────────────────────────────────────

_TICK_INGEST_N = 0  # diag: ingest counter

async def _on_tick(tick: Tick) -> None:
    """Fan-out every incoming tick to cache, DuckDB, and Redis Stream."""
    global _TICK_INGEST_N
    _TICK_INGEST_N += 1
    if _TICK_INGEST_N == 1 or _TICK_INGEST_N % 100 == 0:
        await log.ainfo("tick.ingest", symbol=tick.symbol, bid=tick.bid, n=_TICK_INGEST_N)
    try:
        await asyncio.gather(
            tick_cache.cache_tick(tick),
            data_store.insert_tick(tick),
            redis_client.publish_event(
                RedisStream.TICK_STREAM,
                TickEvent(
                    source="nexus-data",
                    symbol=tick.symbol,
                    bid=tick.bid,
                    ask=tick.ask,
                    spread=tick.spread,
                ),
            ),
        )
    except Exception:
        await log.aexception("tick_ingest_error", symbol=tick.symbol)


async def _trade_close_consumer() -> None:
    """Consume TradeCloseEvent from Redis Stream and persist to DuckDB.

    Bridges the gap between the executor (publishes close events) and the
    API gateway's trades table so the dashboard history page works.
    """
    import json as _json
    import uuid

    CONSUMER_GROUP = "nexus-data-trades-cg"
    CONSUMER_NAME = f"data-trade-worker-{uuid.uuid4().hex[:6]}"
    STREAM = RedisStream.TRADE_CLOSE

    await asyncio.sleep(5)

    try:
        await redis_client.r.xgroup_create(STREAM, CONSUMER_GROUP, id="0", mkstream=True)
    except Exception as e:
        if "BUSYGROUP" not in str(e):
            await log.aexception("trade_consumer.group_create_failed")

    await log.ainfo("trade_consumer.started", stream=STREAM)
    _last_claim = 0.0

    while True:
        try:
            import time as _time
            now_ts = _time.monotonic()
            if now_ts - _last_claim > 60:
                _last_claim = now_ts
                try:
                    claimed = await redis_client.r.xautoclaim(
                        STREAM, CONSUMER_GROUP, CONSUMER_NAME,
                        min_idle_time=60000, start_id="0-0", count=20,
                    )
                    # redis-py returns (next_start_id, messages, deleted_ids?) depending on version
                    claimed_msgs = claimed[1] if isinstance(claimed, (list, tuple)) and len(claimed) > 1 else []
                    if claimed_msgs:
                        await log.awarning("trade_consumer.claimed_pending", count=len(claimed_msgs))
                        entries = [(STREAM, claimed_msgs)]
                    else:
                        entries = []
                except Exception:
                    entries = []
            else:
                entries = []

            if not entries:
                entries = await redis_client.r.xreadgroup(
                    groupname=CONSUMER_GROUP,
                    consumername=CONSUMER_NAME,
                    streams={STREAM: ">"},
                    count=10,
                    block=3000,
                )
            if not entries:
                continue

            for _stream_name, messages in entries:
                for msg_id, raw in messages:
                    try:
                        trade_id = raw.get("trade_id", raw.get("order_id", msg_id))
                        symbol = raw.get("symbol", "")
                        side = raw.get("side", "BUY")
                        entry_price = float(raw.get("entry_price", 0))
                        exit_price = float(raw.get("exit_price", 0))
                        pnl_pips = float(raw.get("pnl_pips", 0))
                        pnl_usd = float(raw.get("pnl_usd", 0))
                        rr_ratio = float(raw.get("rr_ratio", 0))
                        reason = raw.get("reason", "")
                        # D-01/D-02: real MT5 deal fields (0/empty = unknown).
                        volume = float(raw.get("volume", 0) or 0)
                        commission = float(raw.get("commission", 0) or 0)
                        swap = float(raw.get("swap", 0) or 0)
                        deal_ticket = int(raw.get("deal_ticket", 0) or 0) or None
                        position_id = int(raw.get("position_id", 0) or 0) or None
                        magic = int(raw.get("magic", 0) or 0) or None
                        comment = str(raw.get("comment", "") or "")

                        if not symbol:
                            await redis_client.r.xack(STREAM, CONSUMER_GROUP, msg_id)
                            continue

                        if exit_price == 0 and entry_price > 0 and pnl_pips != 0:
                            from shared.asset_specs import pips_to_price
                            signed = pnl_pips if side.upper() == "BUY" else -pnl_pips
                            exit_price = entry_price + pips_to_price(symbol, signed)
                        if exit_price == 0 and pnl_usd == 0 and pnl_pips == 0:
                            await redis_client.r.xack(STREAM, CONSUMER_GROUP, msg_id)
                            continue

                        now = datetime.now(timezone.utc)

                        # Real open/close times. The event's own opened_at is
                        # trusted first; when it is missing/zero/equal to the
                        # close (the old silent bug that produced fake
                        # duration_s=0 rows) the broker's IN/OUT deal times
                        # from the execution journal are used instead.
                        # `raw["timestamp"]` is the PUBLISH time, not the open
                        # time, so it is only a close-time hint.
                        from .execution_journal import resolve_trade_times

                        journal_times = None
                        try:
                            journal_times = await data_store.get_position_deal_times(
                                position_id=position_id, deal_ticket=deal_ticket,
                            )
                        except Exception:
                            journal_times = None

                        opened_at, closed_at, duration_s, time_source = resolve_trade_times(
                            opened_raw=raw.get("opened_at") or raw.get("data.opened_at"),
                            closed_fallback=raw.get("timestamp") or now,
                            journal_opened=(journal_times or {}).get("opened_at"),
                            journal_closed=(journal_times or {}).get("closed_at"),
                        )
                        if time_source == "unknown":
                            await log.awarning(
                                "trade_consumer.unknown_open_time",
                                trade_id=trade_id,
                                position_id=position_id,
                                deal_ticket=deal_ticket,
                                detail="duration stored as 0 (unknown, not instant)",
                            )

                        strategy = str(
                            raw.get("data.strategy", "")
                            or _strategy_from_comment(str(raw.get("data.source", "")))
                        )

                        await data_store.insert_trade(
                            trade_id=str(trade_id),
                            symbol=symbol,
                            side=side,
                            entry_price=entry_price,
                            exit_price=exit_price,
                            pnl_pips=pnl_pips,
                            pnl_usd=pnl_usd,
                            rr_ratio=rr_ratio,
                            duration_s=duration_s,
                            session=raw.get("session", ""),
                            conviction=float(raw.get("conviction", 0)),
                            opened_at=opened_at,
                            closed_at=closed_at,
                            strategy=strategy,
                            volume=volume,
                            commission=commission,
                            swap=swap,
                            deal_ticket=deal_ticket,
                            position_id=position_id,
                            magic=magic,
                            comment=comment,
                        )
                        await redis_client.r.xack(STREAM, CONSUMER_GROUP, msg_id)
                        await log.ainfo(
                            "trade_consumer.persisted",
                            trade_id=trade_id,
                            symbol=symbol,
                            side=side,
                            pnl_usd=pnl_usd,
                        )
                        # D-03: reconcile shortly after every close (throttled).
                        asyncio.create_task(_reconcile_after_close())
                    except Exception:
                        await log.aexception("trade_consumer.process_error", msg_id=msg_id)
                        # Do not ACK on persistence/processing failure; retry with cap.
                        try:
                            rk = f"nexus:trade_close:retry:{msg_id}"
                            retries = int(await redis_client.r.incr(rk))
                            await redis_client.r.expire(rk, 7 * 24 * 3600)
                            if retries >= 5:
                                await log.aerror("trade_consumer.dead_letter", msg_id=msg_id, retries=retries)
                                await redis_client.r.xack(STREAM, CONSUMER_GROUP, msg_id)
                        except Exception:
                            await log.awarning("trade_consumer.retry_count_failed", msg_id=msg_id)

        except asyncio.CancelledError:
            break
        except Exception:
            await log.aexception("trade_consumer.loop_error")
            await asyncio.sleep(5)


OHLCV_POLL_SEC = int(os.getenv("NEXUS_OHLCV_POLL_SEC", "30"))
# 2026-12-10: مهلة على مستوى الناشر. الملاحظة الحيّة: بعد 14:56 UTC توقف
# `stream:ohlcv` تماماً بلا حدث ولا استثناء، بينما التيكات تعمل و`/health` سليم —
# أي أن الحلقة كانت مُعلّقة داخل استدعاء جلب واحد، فلم تُنشر بقية الإطارات.
# المهلة تضمن أن إطاراً واحداً عالقاً لا يوقف بقية الإطارات إلى الأبد.
OHLCV_FETCH_TIMEOUT_SEC = float(os.getenv("NEXUS_OHLCV_FETCH_TIMEOUT_SEC", "45"))
# مهمة واحدة لكل (رمز، إطار): الجلب العالق لا يُستنسخ كل دورة، فلا تتراكم
# المهام الزومبي في الخلفية.
_ohlcv_fetch_tasks: dict[tuple[str, str], asyncio.Task] = {}


class OHLCVFetchDeadline(RuntimeError):
    """انتهت مهلة جلب الشموع قبل أن يعود الموصل."""


async def _fetch_ohlcv_with_deadline(symbol: str, tf: str, count: int) -> list:
    """اجلب الشموع بمهلة قاطعة، مع إعادة استخدام المهمة العالقة بدل تكرارها."""
    key = (symbol, tf)
    task = _ohlcv_fetch_tasks.get(key)
    if task is None or task.done():
        task = asyncio.create_task(mt5.get_ohlcv(symbol, tf, count))
        _ohlcv_fetch_tasks[key] = task
    try:
        return await asyncio.wait_for(
            asyncio.shield(task), timeout=OHLCV_FETCH_TIMEOUT_SEC,
        )
    except asyncio.TimeoutError as exc:
        raise OHLCVFetchDeadline(
            f"{symbol}/{tf} exceeded {OHLCV_FETCH_TIMEOUT_SEC:.0f}s"
        ) from exc
    finally:
        if task.done():
            _ohlcv_fetch_tasks.pop(key, None)
# Comma-separated list of timeframes to stream. Scalping needs M5 (primary
# decision TF) plus M15/H1 (confirmation TFs). A single value also works.
OHLCV_TIMEFRAMES = [
    tf.strip().upper()
    for tf in os.getenv("NEXUS_OHLCV_TIMEFRAME", "M15").split(",")
    if tf.strip()
] or ["M15"]
OHLCV_BAR_COUNT = int(os.getenv("NEXUS_OHLCV_BAR_COUNT", "300"))

# Frozen-feed watchdog (2026-12-10): a stalled MT5 worker returns the same last
# bar forever without raising, so the reconnect-on-error path never fires and
# stream:ohlcv silently stops. Count stale skips and force one reconnect.
OHLCV_STALE_RECONNECT_AFTER = int(os.getenv("NEXUS_OHLCV_STALE_RECONNECT_AFTER", "10"))
OHLCV_RECONNECT_COOLDOWN_SEC = float(os.getenv("NEXUS_OHLCV_RECONNECT_COOLDOWN_SEC", "180"))
# 2026-12-10: forced disconnects from inside the publisher wedged the OHLCV loop
# twice (10 disconnects 12:38–13:03, then one at 14:00 left stream:ohlcv silent
# from 14:16 on, with no exception). Detection is therefore always on, but the
# destructive recovery is opt-in until a safe connector-level primitive is
# verified. Default off: log a loud warning and let the operator/watchdog act.
OHLCV_AUTO_RECONNECT = os.getenv("NEXUS_OHLCV_AUTO_RECONNECT", "0").strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}
_stale_streak: dict[tuple[str, str], int] = {}
_last_forced_reconnect = 0.0


def _parse_bar_ts(value: str) -> datetime | None:
    """Parse an ISO bar timestamp, or None when it cannot be read."""
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


async def _force_mt5_reconnect(reason: str, **fields: Any) -> bool:
    """Reconnect MT5 once per cooldown window, whatever triggered it.

    Never acts on a connection that is already down: the connector's own
    recovery path owns that case, and disconnecting twice wedged the publisher
    on 2026-12-10.
    """
    global _last_forced_reconnect
    if not getattr(mt5, "connected", False):
        await log.adebug("ohlcv.reconnect_skipped_disconnected", reason=reason, **fields)
        return False
    now = time.monotonic()
    if (now - _last_forced_reconnect) < OHLCV_RECONNECT_COOLDOWN_SEC:
        return False
    _last_forced_reconnect = now
    await log.awarning(
        "ohlcv.reconnecting_mt5", reason=reason, connected=mt5.connected, **fields
    )
    try:
        await mt5.disconnect()
        await asyncio.sleep(2)
        await mt5.connect(
            login=MT5_LOGIN,
            password=MT5_PASSWORD,
            server=MT5_SERVER,
            path=MT5_PATH,
        )
        return True
    except Exception:
        await log.aexception("ohlcv.reconnect_failed")
        return False

import json as _json

# T3: آخر شمعة منشورة لكل (symbol, tf) — حارس السباق في الناشر.
_last_published_bar_ts: dict[tuple[str, str], str] = {}

async def _ohlcv_publisher() -> None:
    """Fetch full OHLCV history from MT5, cache in Redis, publish stream event.

    nexus-features reads the cached bars to compute indicators.
    """
    await asyncio.sleep(3)
    consecutive_failures = 0

    while True:
        for symbol in STREAM_SYMBOLS:
            for tf in OHLCV_TIMEFRAMES:
                try:
                    try:
                        bars = await _fetch_ohlcv_with_deadline(
                            symbol, tf, OHLCV_BAR_COUNT,
                        )
                    except OHLCVFetchDeadline as exc:
                        await log.awarning(
                            "ohlcv.fetch_timeout", symbol=symbol, tf=tf, error=str(exc),
                        )
                        continue
                    if not bars:
                        await log.awarning("ohlcv.no_bars", symbol=symbol, tf=tf)
                        continue

                    bars_json = [
                        {
                            "timestamp": b.timestamp.isoformat(),
                            "open": b.open,
                            "high": b.high,
                            "low": b.low,
                            "close": b.close,
                            "volume": b.volume,
                        }
                        for b in bars
                    ]

                    cache_key = f"nexus:ohlcv:{symbol}:{tf}"
                    await redis_client.r.set(cache_key, _json.dumps(bars_json), ex=3600)

                    last_bar = bars[-1]
                    # T3 عقد البيانات: تحقق صارم قبل النشر + bar_id + حارس سباق.
                    bar_ts_iso = last_bar.timestamp.isoformat()
                    try:
                        validate_ohlcv_bar(
                            {
                                "open": last_bar.open,
                                "high": last_bar.high,
                                "low": last_bar.low,
                                "close": last_bar.close,
                                "volume": last_bar.volume,
                                "timestamp": bar_ts_iso,
                            },
                            context=f"ohlcv_publish {symbol}:{tf}",
                        )
                    except ValueError as _ve:
                        await log.awarning(
                            "ohlcv.invalid_bar_rejected", symbol=symbol, tf=tf,
                            error=str(_ve), bar_ts=bar_ts_iso,
                        )
                        continue
                    bar_id = make_bar_id(symbol, tf, bar_ts_iso)
                    guard_key = (symbol, tf)
                    if not race_guard_accept(bar_ts_iso, _last_published_bar_ts.get(guard_key)):
                        # حدث قديم/متأخر (≤ آخر bar معالج) — تجاهل (ق19.4).
                        _streak = _stale_streak.get(guard_key, 0) + 1
                        _stale_streak[guard_key] = _streak
                        await log.adebug(
                            "ohlcv.stale_bar_skipped", symbol=symbol, tf=tf,
                            bar_ts=bar_ts_iso, last=_last_published_bar_ts.get(guard_key),
                            streak=_streak,
                        )
                        # A frozen feed returns the same bar forever without an
                        # exception; only the stale path can detect it. The test
                        # is timeframe-aware: H4 legitimately repeats a bar for
                        # four hours, so lateness (not the skip count) decides.
                        _bar_dt = _parse_bar_ts(bar_ts_iso)
                        _age = (
                            (datetime.now(timezone.utc) - _bar_dt).total_seconds()
                            if _bar_dt is not None
                            else 0.0
                        )
                        if stale_reconnect_due(
                            _streak, time.monotonic(), _last_forced_reconnect,
                            last_bar_age_sec=_age,
                            timeframe=tf,
                            threshold=OHLCV_STALE_RECONNECT_AFTER,
                            cooldown_s=OHLCV_RECONNECT_COOLDOWN_SEC,
                        ):
                            # Always visible: the original 11:29 outage was
                            # invisible because this path logged at debug level
                            # and raised nothing.
                            await log.awarning(
                                "ohlcv.stale_feed_detected", symbol=symbol, tf=tf,
                                streak=_streak, last_bar=bar_ts_iso,
                                age_sec=round(_age, 1),
                                auto_reconnect=OHLCV_AUTO_RECONNECT,
                            )
                            if OHLCV_AUTO_RECONNECT:
                                _stale_streak[guard_key] = 0
                                await _force_mt5_reconnect(
                                    "stale_feed", symbol=symbol, tf=tf,
                                    streak=_streak, last_bar=bar_ts_iso,
                                )
                        continue
                    _stale_streak[guard_key] = 0
                    _last_published_bar_ts[guard_key] = bar_ts_iso
                    # الشاشة التاريخية تقرأ DuckDB؛ احفظ الشمعة المغلقة أيضاً
                    # (idempotent عبر uq_ohlcv_bar) فتظهر تحديثات اليوم فعلياً.
                    try:
                        await data_store.insert_ohlcv(last_bar)
                    except Exception:
                        await log.awarning("ohlcv.persist_failed", symbol=symbol, tf=tf)
                    await redis_client.publish_event(
                        RedisStream.OHLCV_STREAM,
                        OHLCVEvent(
                            source="nexus-data",
                            symbol=last_bar.symbol,
                            timeframe=last_bar.timeframe,
                            open=last_bar.open,
                            high=last_bar.high,
                            low=last_bar.low,
                            close=last_bar.close,
                            volume=last_bar.volume,
                            bar_id=bar_id,
                            bar_timestamp=bar_ts_iso,
                        ),
                    )
                    consecutive_failures = 0
                    await log.ainfo(
                        "ohlcv.published",
                        symbol=symbol,
                        tf=tf,
                        bars=len(bars),
                        close=round(last_bar.close, 2),
                    )
                except Exception:
                    consecutive_failures += 1
                    await log.aexception(
                        "ohlcv_publisher_error",
                        symbol=symbol,
                        tf=tf,
                        failures=consecutive_failures,
                    )
                    # T15.8: إعادة الاتصال عند الفشل المتكرر — كانت تشترط mt5.connected
                    # (شرط مستحيل عندما يكون الاتصال مقطوعاً أصلاً — بقي MT5 ميتاً للأبد)
                    if consecutive_failures >= 3:
                        await log.awarning(
                            "ohlcv.reconnecting_mt5", connected=mt5.connected,
                            failures=consecutive_failures,
                        )
                        try:
                            await mt5.disconnect()
                            await asyncio.sleep(2)
                            await mt5.connect(
                                login=MT5_LOGIN,
                                password=MT5_PASSWORD,
                                server=MT5_SERVER,
                                path=MT5_PATH,
                            )
                            consecutive_failures = 0
                        except Exception:
                            await log.aexception("ohlcv.reconnect_failed")

        await asyncio.sleep(OHLCV_POLL_SEC)


# ── Lifespan ─────────────────────────────────────────────────────────────────

async def _economic_events_loop() -> None:
    """P16.5: مزامنة economic_events من ملف تقويم MT5 كل 5 دقائق."""
    from datetime import datetime, timezone
    last_sync = ""
    while True:
        try:
            if data_store.is_open:
                stats = economic_store.sync_from_csv(data_store._conn)
                if stats["synced_at"] != last_sync:
                    last_sync = stats["synced_at"]
                    await log.ainfo(
                        "economic_events_synced",
                        csv_rows=stats["csv_rows"],
                        upserted=stats.get("upserted"),
                        new_ids=stats.get("new_ids"),
                        table_rows=stats["table_rows"],
                        last_event=stats["last_event_utc"],
                    )
            await asyncio.sleep(300)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            await log.aexception("economic_events_sync_failed", error=str(exc))
            await asyncio.sleep(300)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await log.ainfo("startup.begin")

    # 1. Redis
    await redis_client.connect()
    await log.ainfo("startup.redis_connected")

    # 2. DuckDB (must finish before yield — run.py gates other services on this)
    try:
        await data_store.init_tables()
    except Exception:
        await log.aexception("startup.duckdb_failed")
        raise
    await log.ainfo("startup.duckdb_ready")

    # P16.5-fix: المزامنة الأولية في الخلفية — كانت تُبطئ الإقلاع (44 ثانية
    # عند 12,613 صف) فتُنبه بوابة صحة run.py. الحلقة الدورية تزامن كل 5 دقائق.
    async def _initial_economic_sync() -> None:
        try:
            eco_stats = economic_store.sync_from_csv(data_store._conn)
            await log.ainfo("startup.economic_events", **eco_stats)
        except Exception:
            await log.aexception("startup.economic_events_failed")
    eco_task = asyncio.create_task(_initial_economic_sync())
    _streaming_tasks.append(eco_task)
    eco_loop_task = asyncio.create_task(_economic_events_loop())
    _streaming_tasks.append(eco_loop_task)

    # 3. Broker feeds in background so /health responds while MT5 connects
    async def _start_broker_feeds() -> None:
        if DEFAULT_BROKER == "mt5" and MT5_LOGIN:
            # FIX (2026-11-23): فشل connect واحد عند الإقلاع كان يترك الناشر
            # والتكتات معطلين مدى حياة العملية (لا إعادة محاولة). الآن: 10 محاولات
            # × 10 ثوان، والناشر يُطلق دائمًا — منطق إعادة الاتصال داخله يعيد
            # بناء الاتصال عند 3 إخفاقات متتالية حتى لو فشل المبدئي.
            connected = False
            for attempt in range(1, 11):
                try:
                    await mt5.connect(
                        login=MT5_LOGIN,
                        password=MT5_PASSWORD,
                        server=MT5_SERVER,
                        path=MT5_PATH,
                    )
                    connected = True
                    break
                except Exception:
                    await log.awarning("startup.mt5_retry", attempt=attempt)
                    await asyncio.sleep(10)
            if connected:
                try:
                    task = asyncio.create_task(
                        mt5.stream_ticks(STREAM_SYMBOLS, _on_tick)
                    )
                    _streaming_tasks.append(task)

                    await log.ainfo("startup.mt5_streaming", symbols=STREAM_SYMBOLS)
                except Exception:
                    await log.aexception("startup.mt5_stream_failed")
            else:
                await log.awarning(
                    "startup.mt5_degraded",
                    hint="publisher starts anyway; it reconnects on its own",
                )
            ohlcv_task = asyncio.create_task(_ohlcv_publisher())
            _streaming_tasks.append(ohlcv_task)

        if IBKR_HOST and os.getenv("ENABLE_IBKR", ""):
            try:
                await ibkr.connect(
                    host=IBKR_HOST,
                    port=IBKR_PORT,
                    client_id=IBKR_CLIENT_ID,
                )
                await log.ainfo("startup.ibkr_connected")
            except Exception:
                await log.aexception("startup.ibkr_failed")

        if CCXT_API_KEY and os.getenv("ENABLE_CCXT", ""):
            try:
                await ccxt_conn.connect(
                    exchange_name=CCXT_EXCHANGE,
                    api_key=CCXT_API_KEY,
                    secret=CCXT_SECRET,
                )
                await log.ainfo("startup.ccxt_connected")
            except Exception:
                await log.aexception("startup.ccxt_failed")

    trade_task = asyncio.create_task(_trade_close_consumer())
    _streaming_tasks.append(trade_task)
    feed_task = asyncio.create_task(_start_broker_feeds())
    _streaming_tasks.append(feed_task)
    reconcile_task = asyncio.create_task(_reconcile_loop())
    _streaming_tasks.append(reconcile_task)
    await log.ainfo("startup.trade_consumer_started")

    # 4. Smart import — incremental OHLCV backfill resumes from the last
    #    registry checkpoint (never re-downloads existing candles).
    backfill_task = asyncio.create_task(backfill.auto_import_on_startup())
    _streaming_tasks.append(backfill_task)

    await log.ainfo("startup.complete")

    yield

    # ── Shutdown ─────────────────────────────────────────────────────────
    await log.ainfo("shutdown.begin")

    for t in _streaming_tasks:
        t.cancel()
    if _streaming_tasks:
        await asyncio.gather(*_streaming_tasks, return_exceptions=True)
    _streaming_tasks.clear()

    # Save the data-import registry so the next start resumes incrementally.
    try:
        await backfill.shutdown()
    except Exception:
        await log.aexception("shutdown.backfill_checkpoint_failed")

    await mt5.disconnect()
    await ibkr.disconnect()
    await ccxt_conn.disconnect()
    data_store.close()
    await redis_client.disconnect()

    await log.ainfo("shutdown.complete")


# ── FastAPI app ──────────────────────────────────────────────────────────────

app = FastAPI(
    title="Nexus Data Service",
    version="1.0.0",
    lifespan=lifespan,
)

from fastapi.middleware.cors import CORSMiddleware

_DASHBOARD_ORIGIN = os.getenv("DASHBOARD_ORIGIN", "http://localhost:3100")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[_DASHBOARD_ORIGIN, "http://localhost:3100", "http://127.0.0.1:3100"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)




# ── P16.5: economic events (تقويم MT5 في القاعدة) ───────────────────────────

@app.get("/api/data/economic/events")
async def economic_events(
    hours_back: int = 720,
    hours_ahead: int = 0,
    limit: int = 200,
) -> list[dict]:
    """الأحداث الاقتصادية المخزّنة: [now − hours_back, now + hours_ahead].

    FIX (2026-11-22): كان يجلب الماضي فقط — eco_min_to_next_high الحية
    تحتاج الأحداث المستقبلية من تقويم MT5 (الـEA يستوردها). hours_ahead=0
    يحافظ على التوافق الخلفي.
    """
    import datetime as _dt
    since = _dt.datetime.now(_dt.timezone.utc) - _dt.timedelta(hours=hours_back)
    until = _dt.datetime.now(_dt.timezone.utc) + _dt.timedelta(hours=hours_ahead)
    # Use the locked async fetch path: direct _conn.execute() races other
    # request threads on the shared DuckDB connection (HTTP 500 / wrong rows).
    rows = await data_store._fetch(
        "SELECT event_id, event_name, currency, importance, time_utc, "
        "actual, forecast, previous, source FROM economic_events "
        "WHERE time_utc >= ? AND time_utc <= ? ORDER BY time_utc DESC LIMIT ?",
        (since, until, limit),
    )
    cols = ["event_id", "event_name", "currency", "importance", "time_utc",
            "actual", "forecast", "previous", "source"]
    return [dict(zip(cols, r)) for r in rows]


@app.get("/api/data/economic/stats")
async def economic_stats() -> dict:
    rows = await data_store._fetch(
        "SELECT COUNT(*) AS n, MIN(time_utc) AS first, MAX(time_utc) AS last "
        "FROM economic_events"
    )
    stats = rows[0] if rows else None
    if stats is None:
        return {"rows": 0, "first": "", "last": ""}
    return {"rows": int(stats[0]), "first": str(stats[1]), "last": str(stats[2])}


# ── Health ───────────────────────────────────────────────────────────────────

@app.get("/health")
async def health_check() -> dict[str, Any]:
    redis_ok = await redis_client.health_check()
    mt5_ok = mt5.connected
    data_mode = "REAL_MT5" if mt5_ok and not SYNTHETIC_FALLBACK else (
        "SYNTHETIC_ALLOWED" if SYNTHETIC_FALLBACK else "REAL_MT5_REQUIRED"
    )
    duckdb_ok = data_store.is_open
    # Startup gate: DuckDB writer must be up; MT5 may still be connecting.
    if redis_ok and duckdb_ok and mt5_ok:
        status = "healthy"
    elif redis_ok and duckdb_ok:
        status = "degraded"
    else:
        status = "unhealthy"
    return {
        "service": "nexus-data",
        "status": status,
        "ready": redis_ok and duckdb_ok,
        "data_mode": data_mode,
        "synthetic_fallback": SYNTHETIC_FALLBACK,
        "redis": redis_ok,
        "duckdb": data_store.is_open,
        "mt5": mt5_ok,
        # T15.8: عدادات الانقطاع للشاشة
        "mt5_disconnects": mt5.disconnect_count,
        "mt5_last_disconnect": mt5.last_disconnect_ts or None,
        "mt5_last_recovered": mt5.last_recovered_ts or None,
        "ibkr": ibkr.connected,
        "ccxt": ccxt_conn.connected,
    }


# ── Tick endpoint ────────────────────────────────────────────────────────────

@app.get("/api/data/ticks/{symbol}", response_model=list[Tick])
async def get_ticks(
    symbol: str,
    count: int = Query(default=50, ge=1, le=1000),
    source: str = Query(default="cache", regex="^(cache|db)$"),
) -> list[Tick]:
    """Return the most recent ticks for *symbol*."""
    symbol = _logical_symbol(symbol.upper().replace("/", ""))
    if source == "cache":
        ticks = await tick_cache.get_tick_history(symbol, count)
        return ticks or []

    rows = await data_store.query_latest_ticks(symbol, count)
    if rows:
        return rows

    if DEFAULT_BROKER == "mt5" and mt5.connected:
        try:
            live = await mt5.get_tick(symbol)
            return [live]
        except Exception:
            await log.aexception("ticks_mt5_fallback_failed", symbol=symbol)

    if SYNTHETIC_FALLBACK:
        await log.awarning("ticks.synthetic_fallback", symbol=symbol)
        return [_synthetic_tick(symbol)]

    raise HTTPException(404, f"No ticks found for {symbol}")


# ── Order flow (derived from M1 bars + latest tick) ──────────────────────────

@app.get("/api/flow/{symbol}")
@app.get("/api/data/flow/{symbol}")
async def get_order_flow(symbol: str, bars: int = Query(default=20, ge=5, le=100)) -> dict[str, Any]:
    """Estimate bid/ask pressure from recent M1 candle direction and volume."""
    symbol = _logical_symbol(symbol.upper().replace("/", ""))
    bars_data = await data_store.query_ohlcv(symbol, "M1", limit=bars)
    if not bars_data:
        try:
            bars_data = await mt5.get_ohlcv(symbol, "M1", bars)
        except Exception:
            bars_data = []

    bid_volume = 0.0
    ask_volume = 0.0
    spreads: list[float] = []

    for bar in bars_data:
        vol = float(getattr(bar, "volume", 0) or (bar.get("volume", 0) if isinstance(bar, dict) else 0))
        o = float(getattr(bar, "open", 0) or (bar.get("open", 0) if isinstance(bar, dict) else 0))
        c = float(getattr(bar, "close", 0) or (bar.get("close", 0) if isinstance(bar, dict) else 0))
        if vol <= 0:
            continue
        if c >= o:
            bid_volume += vol
        else:
            ask_volume += vol

    ticks = await tick_cache.get_tick_history(symbol, 5)
    if not ticks:
        rows = await data_store.query_latest_ticks(symbol, 5)
        ticks = rows or []
    for t in ticks:
        sp = float(getattr(t, "spread", 0) or (t.get("spread", 0) if isinstance(t, dict) else 0))
        if sp > 0:
            spreads.append(sp)

    spread_current = spreads[-1] if spreads else 0.0
    spread_avg = sum(spreads) / len(spreads) if spreads else spread_current or 1.0
    total = bid_volume + ask_volume
    delta = bid_volume - ask_volume
    imbalance = delta / total if total else 0.0

    absorption = "none"
    if total > 0 and abs(imbalance) < 0.1:
        absorption = "balanced"
    elif imbalance > 0.35:
        absorption = "buy_absorption"
    elif imbalance < -0.35:
        absorption = "sell_absorption"

    return {
        "symbol": symbol,
        "bid_volume": round(bid_volume, 2),
        "ask_volume": round(ask_volume, 2),
        "delta": round(delta, 2),
        "absorption": absorption,
        "spread": round(spread_current, 5),
        "spread_avg": round(spread_avg, 5),
        "imbalance": round(imbalance, 4),
        "large_orders": [],
        "iceberg_detected": False,
        "bars_analyzed": len(bars_data),
    }


# ── OHLCV endpoint ───────────────────────────────────────────────────────────

@app.get("/api/data/journal/{symbol}")
async def execution_journal(symbol: str, days: int = Query(default=7, ge=1, le=90)) -> dict:
    """Reconcile broker order/deal history into the execution journal (idempotent)."""
    from .execution_journal import reconcile_history
    symbol = symbol.upper().replace("/", "")
    if DEFAULT_BROKER == "mt5" and not mt5.connected:
        try:
            await mt5.connect(
                login=MT5_LOGIN, password=MT5_PASSWORD,
                server=MT5_SERVER, path=MT5_PATH,
            )
        except Exception:
            await log.aexception("journal.mt5_connect_failed")
            raise HTTPException(503, "MT5 is not connected")
    try:
        raw = await mt5.get_execution_history(symbol, days=days)
    except Exception:
        await log.aexception("journal.fetch_failed", symbol=symbol)
        raise HTTPException(502, f"could not read history for {symbol}")
    journal = reconcile_history(raw["orders"], raw["deals"], symbols={symbol})
    stored = {
        "orders": await data_store.upsert_journal("execution_journal_orders", journal["orders"], "order_ticket"),
        "deals": await data_store.upsert_journal("execution_journal_deals", journal["deals"], "deal_ticket"),
        "slippage": await data_store.upsert_journal("execution_journal_slippage", journal["slippage"], "deal_ticket"),
    }
    return {"symbol": symbol, "days": days, "stored": stored, "journal": journal}


@app.get("/api/data/symbol-spec/{symbol}")
async def symbol_spec(symbol: str) -> dict:
    """Live broker contract specification (refreshed from MT5, cached in Redis)."""
    symbol = symbol.upper().replace("/", "")
    cached = await redis_client.cache_get(f"nexus:symbol:spec:{symbol}", prefix=False)
    if cached:
        return cached
    if DEFAULT_BROKER == "mt5" and not mt5.connected:
        try:
            await mt5.connect(
                login=MT5_LOGIN, password=MT5_PASSWORD,
                server=MT5_SERVER, path=MT5_PATH,
            )
        except Exception:
            # Fall back to the last known real specs from config/broker_specs.json
            import json as _json
            from pathlib import Path as _Path
            path = _Path(__file__).resolve().parents[2] / "config" / "broker_specs.json"
            try:
                saved = _json.loads(path.read_text(encoding="utf-8"))
                return saved[symbol]
            except Exception:
                raise HTTPException(503, "MT5 not connected and no saved broker spec")
    try:
        spec = await mt5.get_symbol_spec(symbol)
    except Exception:
        await log.aexception("symbol_spec_failed", symbol=symbol)
        raise HTTPException(502, f"could not read spec for {symbol}")
    await redis_client.cache_set(
        f"nexus:symbol:spec:{symbol}", spec, ttl_sec=3600, prefix=False,
    )
    return spec


@app.get("/api/data/ohlcv/{symbol}/{timeframe}", response_model=list[OHLCV])
async def get_ohlcv(
    symbol: str,
    timeframe: str,
    limit: int = Query(default=500, ge=1, le=5000),
    start: str | None = Query(default=None),
    end: str | None = Query(default=None),
) -> list[OHLCV]:
    """Return OHLCV bars for *symbol* / *timeframe*."""
    symbol = symbol.upper().replace("/", "")
    if timeframe not in SUPPORTED_TIMEFRAMES:
        raise HTTPException(
            400,
            f"Unsupported timeframe '{timeframe}'. Use one of {SUPPORTED_TIMEFRAMES}",
        )
    rows = await data_store.query_ohlcv(
        symbol=symbol, timeframe=timeframe, start=start, end=end, limit=limit,
    )
    if rows:
        return rows

    # DuckDB ``ohlcv`` is not filled from tick ingest — pull live bars from MT5 when connected.
    if DEFAULT_BROKER == "mt5" and mt5.connected and not start and not end:
        try:
            return await mt5.get_ohlcv(symbol, timeframe, limit)
        except Exception:
            await log.aexception("ohlcv_mt5_fallback_failed", symbol=symbol, tf=timeframe)

    if SYNTHETIC_FALLBACK and not start and not end:
        await log.awarning("ohlcv.synthetic_fallback", symbol=symbol, tf=timeframe)
        return _synthetic_ohlcv(symbol, timeframe, limit)

    raise HTTPException(404, f"No OHLCV data for {symbol}/{timeframe}")


@app.get("/api/data/ohlcv-source/{symbol}/{timeframe}")
async def get_ohlcv_with_source(
    symbol: str,
    timeframe: str,
    limit: int = Query(default=500, ge=1, le=5000),
) -> dict:
    """Audit F-06: OHLCV with an explicit data-source tag.

    The plain /api/data/ohlcv endpoint silently falls back
    duckdb → mt5 → synthetic; this variant reports which source actually
    answered so the dashboard never mixes heterogeneous data quietly.
    """
    symbol = symbol.upper().replace("/", "")
    rows = await data_store.query_ohlcv(
        symbol=symbol, timeframe=timeframe, start=None, end=None, limit=limit,
    )
    if rows:
        return {"source": "duckdb", "synthetic": False, "count": len(rows), "data": rows}
    if DEFAULT_BROKER == "mt5" and mt5.connected:
        try:
            bars = await mt5.get_ohlcv(symbol, timeframe, limit)
            if bars:
                return {"source": "mt5_live", "synthetic": False, "count": len(bars), "data": bars}
        except Exception:
            await log.aexception("ohlcv_source_mt5_failed", symbol=symbol, tf=timeframe)
    if SYNTHETIC_FALLBACK:
        await log.awarning("ohlcv_source_synthetic", symbol=symbol, tf=timeframe)
        return {"source": "synthetic", "synthetic": True, "count": 0,
                "data": _synthetic_ohlcv(symbol, timeframe, limit)}
    return {"source": "none", "synthetic": False, "count": 0, "data": []}


# ── Smart data import (incremental backfill) ────────────────────────────────

class ImportRunRequest(BaseModel):
    symbol: str = Field(default="XAUUSD")
    timeframes: list[str] | None = None
    start_date: str | None = None
    max_bars: int | None = Field(default=None, ge=100, le=20000)


@app.post("/api/data/import/run")
async def import_run(req: ImportRunRequest) -> dict:
    """Start an incremental historical-candle import from the last checkpoint."""
    if DEFAULT_BROKER == "mt5" and not mt5.connected:
        try:
            await mt5.connect(
                login=MT5_LOGIN, password=MT5_PASSWORD,
                server=MT5_SERVER, path=MT5_PATH,
            )
        except Exception:
            await log.aexception("import.mt5_connect_failed")
            raise HTTPException(503, "MT5 is not connected — cannot import historical data")
    return await backfill.start(
        req.symbol,
        timeframes=req.timeframes,
        start_date=req.start_date,
        max_bars=req.max_bars,
    )


@app.get("/api/data/import/progress/{symbol}")
async def import_progress(symbol: str) -> dict:
    """Current import progress + full registry (last update per timeframe)."""
    return await backfill.progress(symbol)


@app.get("/api/data/import/registry/{symbol}")
async def import_registry(symbol: str) -> dict:
    return await backfill.progress(symbol)


# ── Subscribe endpoint ───────────────────────────────────────────────────────

@app.get("/api/data/performance")
async def get_performance() -> dict:
    return await data_store.get_performance_metrics()


@app.get("/api/data/performance/equity-curve")
async def get_equity_curve(limit: int = Query(200, ge=1, le=2000)) -> list:
    return await data_store.get_pnl_curve(limit=limit)


@app.get("/api/data/performance/daily")
async def get_daily_pnl(since: str | None = Query(None)) -> list:
    return await data_store.get_daily_pnl(since=since)


@app.get("/api/data/performance/by-session")
async def get_perf_by_session() -> list:
    return await data_store.get_grouped_performance("session")


@app.get("/api/data/performance/by-symbol")
async def get_perf_by_symbol() -> list:
    return await data_store.get_grouped_performance("symbol")


@app.get("/api/data/trades")
async def get_trades_history(
    symbol: str | None = Query(None),
    session: str | None = Query(None),
    since: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=5000),
) -> dict:
    """Paginated trade history from DuckDB — served by the owner of the write lock."""
    return await data_store.query_trades(
        symbol=symbol,
        session=session,
        since=since,
        page=page,
        page_size=page_size,
    )


@app.post("/api/data/trades/backfill_from_journal")
async def backfill_trades_from_journal() -> dict:
    """D-01: INSERT missing closed trades from the execution journal
    (MT5 deal history = truth). INSERT-only — existing rows are never
    modified or deleted (rule #1). Idempotent: re-running adds nothing.
    Requires /api/data/journal/{symbol} to have been reconciled first.
    """
    return await data_store.backfill_trades_from_journal()


@app.post("/api/data/trades/backfill_fields_from_journal")
async def backfill_trade_fields_from_journal() -> dict:
    """D-02: fill EMPTY MT5 fields on existing trades rows (volume,
    commission, swap, deal_ticket, position_id, magic, comment) from the
    execution journal. UPDATE touches empty fields only — populated values
    are never rewritten (rule #1). Run /api/data/journal/{symbol}?days=N
    first. Idempotent.
    """
    return await data_store.backfill_trade_fields_from_journal()


# ── D-03: reconciliation ──────────────────────────────────────────────────────

_last_reconcile_ts: float = 0.0


async def _ensure_journal_for_traded_symbols() -> None:
    """Keep the MT5 deal journal fresh for every symbol present in trades.

    The reconcile snapshot reads execution_journal_deals with no symbol
    filter, but that journal was only populated on demand for one symbol.
    Trades booked under broker aliases (e.g. ``XAUUSDs``) were therefore
    reported as ``missing_in_mt5`` even though MT5 had both deals. Refresh
    each traded symbol at most once per TTL; never block reconcile on error.
    """
    if DEFAULT_BROKER != "mt5":
        return
    async with _journal_sync_lock:
        try:
            symbols = await data_store.get_traded_symbols()
        except Exception:
            await log.aexception("reconcile.traded_symbols_failed")
            return

        await log.ainfo("reconcile.journal_symbols", symbols=symbols)
        now = time.monotonic()
        for symbol in symbols:
            if now - _journal_last_sync.get(symbol, 0.0) < JOURNAL_SYNC_TTL_SEC:
                continue
            try:
                if not mt5.connected:
                    await mt5.connect(
                        login=MT5_LOGIN, password=MT5_PASSWORD,
                        server=MT5_SERVER, path=MT5_PATH,
                    )
                raw = await mt5.get_execution_history(symbol, days=JOURNAL_SYNC_DAYS)
                from .execution_journal import reconcile_history
                journal = reconcile_history(
                    raw["orders"], raw["deals"], symbols={symbol},
                )
                await data_store.upsert_journal(
                    "execution_journal_orders", journal["orders"], "order_ticket",
                )
                await data_store.upsert_journal(
                    "execution_journal_deals", journal["deals"], "deal_ticket",
                )
                await data_store.upsert_journal(
                    "execution_journal_slippage", journal["slippage"], "deal_ticket",
                )
                _journal_last_sync[symbol] = time.monotonic()
                await log.ainfo("reconcile.journal_synced", symbol=symbol)
            except Exception:
                await log.aexception("reconcile.journal_sync_failed", symbol=symbol)


async def _reconcile_now() -> dict[str, Any]:
    """MT5.balance − initial − Σ(stored pnl) + per-trade mismatches.
    Diff > $0.01 → set nexus:reconcile:auto_paused (banner + AUTO=false).
    Reporting only — stored history is never rewritten (rule #1).
    """
    from shared.reconcile import compute_diff, trade_mismatches

    await _ensure_journal_for_traded_symbols()
    snap = await data_store.get_reconcile_snapshot()
    balance: float | None = None
    try:
        info = await mt5.get_account_info()
        balance = float((info or {}).get("balance", 0) or 0)
    except Exception:
        await log.aexception("reconcile.mt5_balance_unavailable")
    if not balance or balance <= 0:
        return {
            "status": "mt5_balance_unavailable",
            "checked_at": datetime.now(timezone.utc).isoformat(),
        }

    result = compute_diff(balance, INITIAL_BALANCE, snap["stored_sum"])
    mismatches = trade_mismatches(snap["stored_map"], snap["mt5_map"])
    result["mismatches"] = mismatches
    result["checked_at"] = datetime.now(timezone.utc).isoformat()
    result["initial_balance_source"] = "NEXUS_INITIAL_BALANCE"

    try:
        if result["ok"]:
            await redis_client.r.delete("nexus:reconcile:auto_paused")
        else:
            await redis_client.r.set(
                "nexus:reconcile:auto_paused",
                f"diff={result['diff']}",
            )
    except Exception:
        await log.aexception("reconcile.flag_write_failed")

    await log.ainfo(
        "reconcile.result",
        diff=result["diff"], ok=result["ok"],
        mismatches=len(mismatches),
    )
    return result


async def _reconcile_after_close() -> None:
    """Throttled reconcile shortly after every persisted trade close."""
    global _last_reconcile_ts
    now = time.monotonic()
    if now - _last_reconcile_ts < RECONCILE_AFTER_CLOSE_MIN_SEC:
        return
    _last_reconcile_ts = now
    try:
        await _reconcile_now()
    except Exception:
        await log.aexception("reconcile.after_close_failed")


async def _reconcile_loop() -> None:
    """Hourly reconcile (D-03 directive)."""
    await asyncio.sleep(30)
    while True:
        try:
            await _reconcile_now()
        except Exception:
            await log.aexception("reconcile.loop_failed")
        await asyncio.sleep(RECONCILE_INTERVAL_SEC)


@app.get("/api/data/reconcile")
async def reconcile_endpoint() -> dict:
    """D-03: run reconcile() on demand and return the full report."""
    return await _reconcile_now()


class SubscribeRequest(BaseModel):
    symbols: list[str] = Field(..., min_length=1)
    broker: str = Field(default="mt5", pattern="^(mt5|ibkr|ccxt)$")


@app.post("/api/data/subscribe")
async def subscribe(req: SubscribeRequest) -> dict[str, Any]:
    """Start streaming ticks for additional symbols at runtime."""
    broker_map = {"mt5": mt5, "ibkr": ibkr, "ccxt": ccxt_conn}
    connector = broker_map.get(req.broker)
    if connector is None or not connector.connected:
        raise HTTPException(
            503, f"Broker '{req.broker}' is not connected",
        )

    task = asyncio.create_task(
        connector.stream_ticks(req.symbols, _on_tick),
    )
    _streaming_tasks.append(task)

    await log.ainfo(
        "subscribe.started", broker=req.broker, symbols=req.symbols,
    )
    return {"status": "subscribed", "symbols": req.symbols, "broker": req.broker}
