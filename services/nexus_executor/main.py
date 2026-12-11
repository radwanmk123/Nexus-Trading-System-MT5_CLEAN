"""
Nexus Executor — FastAPI service (port 9007, per shared/constants.py SERVICE_PORTS).

Provides REST endpoints for order execution, position management, and
a background Redis Stream consumer that processes approved risk decisions.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import structlog
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from shared.config_loader import ConfigLoader
from shared.constants import RedisStream, ServiceName
from shared.events import (
    OrderEvent,
    PositionUpdateEvent,
    TradeCloseEvent,
    parse_event,
)
from shared.asset_specs import price_to_pips
from shared.metrics import check_min_rr
from shared.nexus_trades import (
    is_nexus_comment,
    normalize_nexus_comment,
    partition_positions,
    strategy_from_comment,
)
from shared.redis_client import RedisClient
from shared.kill_switch import read_kill_switch
from shared.stream_retry import StreamRetryPolicy, handle_stream_message_failure

from .broker_adapter import (
    AccountInfo,
    BrokerAdapter,
    OrderRequest,
    OrderResponse,
    OrderSide,
    OrderStatus,
    OrderType,
)
from .ccxt_executor import CCXTExecutor
from .ibkr_executor import IBKRExecutor
from .mt5_executor import MT5Executor
from .smart_routing import SmartRouter

from shared import setup_logger as _setup_logger
_setup_logger("nexus-executor")
log = structlog.get_logger(__name__)

# ── Globals ───────────────────────────────────────────────────────────────────

redis = RedisClient()
config = ConfigLoader()
smart_router = SmartRouter()

SERVICE_NAME = os.getenv("NEXUS_SERVICE_NAME", ServiceName.EXECUTOR)
SERVICE_PORT = int(os.getenv("NEXUS_SERVICE_PORT", "8007"))
DEFAULT_BROKER = os.getenv("NEXUS_DEFAULT_BROKER", os.getenv("DEFAULT_BROKER", "mt5"))
CONSUMER_GROUP = "nexus-executor-group"
STREAM_RETRY_POLICY = StreamRetryPolicy.from_env()
CONSUMER_NAME = "nexus-executor-1"
DEDUP_TTL_SEC = int(os.getenv("NEXUS_ORDER_DEDUP_TTL_SEC", "60"))
TRADE_CLOSE_OUTBOX_DIR = Path(
    os.getenv(
        "NEXUS_EXECUTOR_OUTBOX_DIR",
        str(Path(__file__).resolve().parents[2] / "data" / "executor_outbox" / "trade_close"),
    )
)
TRADE_CLOSE_OUTBOX_DRAIN_SEC = float(os.getenv("NEXUS_EXECUTOR_OUTBOX_DRAIN_SEC", "15"))
TRADE_CLOSE_OUTBOX_MAX_ATTEMPTS = int(os.getenv("NEXUS_EXECUTOR_OUTBOX_MAX_ATTEMPTS", "50"))
TRADE_CLOSE_OUTBOX_QUARANTINE_DIR = Path(
    os.getenv(
        "NEXUS_EXECUTOR_OUTBOX_QUARANTINE_DIR",
        str(TRADE_CLOSE_OUTBOX_DIR.parent / "trade_close_quarantine"),
    )
)
TRADE_CLOSE_PUBLISHED_TTL_SEC = int(os.getenv("NEXUS_EXECUTOR_TRADE_CLOSE_PUBLISHED_TTL_SEC", str(7 * 24 * 3600)))
_RECENT_TRADE_CLOSE_EMITS: dict[str, float] = {}
_TRADE_CLOSE_PUBLISH_LOCKS: dict[str, asyncio.Lock] = {}
_RECENT_TRADE_CLOSE_EMIT_TTL_SEC = int(os.getenv("NEXUS_TRADE_CLOSE_EMIT_TTL_SEC", "3600"))
_TRADE_CLOSE_OUTBOX_LOCK = asyncio.Lock()


def _normalize_close_field(value: Any) -> str:
    if value is None:
        return ""
    s = str(value).strip()
    if not s or s in {"0", "0.0"}:
        return ""
    return s


def _canonical_trade_close_id(event: TradeCloseEvent) -> str:
    explicit = _normalize_close_field(getattr(event, "close_id", ""))
    if explicit:
        return explicit

    deal_ticket = int(getattr(event, "deal_ticket", 0) or 0)
    if deal_ticket > 0:
        return f"deal:{deal_ticket}"

    position_id = int(getattr(event, "position_id", 0) or 0)
    trade_id = _normalize_close_field(getattr(event, "trade_id", ""))
    symbol = _normalize_close_field(getattr(event, "symbol", "")).upper()
    side = _normalize_close_field(getattr(event, "side", "")).upper()
    opened_at = _normalize_close_field(getattr(event, "opened_at", ""))
    closed_at = _normalize_close_field(getattr(event, "timestamp", ""))
    exit_price = float(getattr(event, "exit_price", 0) or 0)
    pnl_usd = float(getattr(event, "pnl_usd", 0) or 0)
    size = float(getattr(event, "size", 0) or 0)
    reason = _normalize_close_field(getattr(event, "reason", ""))

    if position_id > 0 or trade_id:
        base = (
            f"pos:{position_id}|trade:{trade_id}|sym:{symbol}|side:{side}|"
            f"opened:{opened_at}|exit:{exit_price:.5f}|pnl:{pnl_usd:.2f}|size:{size:.4f}|reason:{reason}"
        )
    else:
        base = (
            f"fallback|sym:{symbol}|side:{side}|opened:{opened_at}|closed:{closed_at}|"
            f"exit:{exit_price:.5f}|pnl:{pnl_usd:.2f}|size:{size:.4f}|reason:{reason}"
        )
    digest = hashlib.sha256(base.encode("utf-8")).hexdigest()[:24]
    return f"close:{digest}"


def _trade_close_outbox_path(close_id: str) -> Path:
    safe = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in close_id).strip("._")
    if not safe:
        safe = hashlib.sha256(close_id.encode("utf-8", "ignore")).hexdigest()[:24]
    return TRADE_CLOSE_OUTBOX_DIR / f"{safe}.json"


def _remember_trade_close_emit(close_id: str) -> None:
    if not close_id:
        return
    now = time.time()
    _RECENT_TRADE_CLOSE_EMITS[close_id] = now
    # opportunistic prune
    if len(_RECENT_TRADE_CLOSE_EMITS) > 5000:
        cutoff = now - _RECENT_TRADE_CLOSE_EMIT_TTL_SEC
        stale = [k for k, ts in _RECENT_TRADE_CLOSE_EMITS.items() if ts < cutoff]
        for k in stale:
            _RECENT_TRADE_CLOSE_EMITS.pop(k, None)


def _seen_recent_trade_close_emit(close_id: str) -> bool:
    if not close_id:
        return False
    ts = _RECENT_TRADE_CLOSE_EMITS.get(close_id)
    if ts is None:
        return False
    if time.time() - ts > _RECENT_TRADE_CLOSE_EMIT_TTL_SEC:
        _RECENT_TRADE_CLOSE_EMITS.pop(close_id, None)
        return False
    return True


def _trade_close_publish_lock(close_id: str) -> asyncio.Lock:
    lock = _TRADE_CLOSE_PUBLISH_LOCKS.get(close_id)
    if lock is None:
        lock = asyncio.Lock()
        _TRADE_CLOSE_PUBLISH_LOCKS[close_id] = lock
    return lock


async def _trade_close_published_marker_seen(close_id: str) -> bool:
    """Durable cross-restart dedup marker (best-effort). Redis errors fail open."""
    if not close_id:
        return False
    try:
        client = getattr(redis, "_redis", None) or getattr(redis, "client", None)
        if client is None:
            # Fallback: RedisClient.r property (may raise if not connected)
            try:
                client = redis.r
            except Exception:
                client = None
        if client is None:
            return False
        val = await client.get(f"nexus:trade_close:published:{close_id}")
        return bool(val)
    except Exception:
        return False


async def _mark_trade_close_published(close_id: str) -> None:
    """Best-effort durable publish marker. Never raises."""
    if not close_id:
        return
    try:
        client = getattr(redis, "_redis", None) or getattr(redis, "client", None)
        if client is None:
            # Fallback: RedisClient.r property (may raise if not connected)
            try:
                client = redis.r
            except Exception:
                client = None
        if client is None:
            return
        await client.set(
            f"nexus:trade_close:published:{close_id}",
            "1",
            ex=TRADE_CLOSE_PUBLISHED_TTL_SEC,
        )
    except Exception:
        pass


async def _enqueue_trade_close_outbox(event: TradeCloseEvent, close_id: str, error: str = "") -> Path:
    TRADE_CLOSE_OUTBOX_DIR.mkdir(parents=True, exist_ok=True)
    path = _trade_close_outbox_path(close_id)
    payload = event.model_dump(mode="json")
    payload["close_id"] = close_id
    envelope = {
        "schema": 1,
        "close_id": close_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "attempts": 0,
        "last_error": str(error)[:1000],
        "event": payload,
    }
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{time.time_ns()}.tmp")
    data = json.dumps(envelope, ensure_ascii=False, separators=(",", ":"))

    async with _TRADE_CLOSE_OUTBOX_LOCK:
        if path.exists():
            return path
        # Prevent infinite re-enqueue loops for closes already quarantined.
        try:
            if TRADE_CLOSE_OUTBOX_QUARANTINE_DIR.exists() and any(TRADE_CLOSE_OUTBOX_QUARANTINE_DIR.glob(f"{path.stem}.*.json")):
                log.error(
                    "executor.trade_close.outbox_reenqueue_blocked_quarantined",
                    close_id=close_id,
                    trade_id=getattr(event, "trade_id", ""),
                    symbol=getattr(event, "symbol", ""),
                )
                return path
        except Exception:
            pass
        def _write() -> None:
            with tmp.open("w", encoding="utf-8") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, path)

        await asyncio.to_thread(_write)
    log.warning(
        "executor.trade_close.outbox_enqueued",
        close_id=close_id,
        trade_id=getattr(event, "trade_id", ""),
        symbol=getattr(event, "symbol", ""),
        path=str(path),
        error=str(error)[:300],
    )
    return path


async def _ensure_trade_close_intent(event: TradeCloseEvent, close_id: str, source_path: str = "") -> Path:
    """Durable intent before publish. Idempotent if file exists."""
    TRADE_CLOSE_OUTBOX_DIR.mkdir(parents=True, exist_ok=True)
    path = _trade_close_outbox_path(close_id)
    payload = event.model_dump(mode="json")
    payload["close_id"] = close_id
    envelope = {
        "schema": 1,
        "close_id": close_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "attempts": 0,
        "last_error": "",
        "intent": "trade_close",
        "status": "pending_publish",
        "source_path": source_path,
        "event": payload,
    }
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{time.time_ns()}.tmp")
    data = json.dumps(envelope, ensure_ascii=False, separators=(",", ":"))

    async with _TRADE_CLOSE_OUTBOX_LOCK:
        if path.exists():
            return path
        def _write() -> None:
            with tmp.open("w", encoding="utf-8") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, path)
        await asyncio.to_thread(_write)
    log.info(
        "executor.trade_close.intent_persisted",
        close_id=close_id,
        trade_id=getattr(event, "trade_id", ""),
        symbol=getattr(event, "symbol", ""),
        source=source_path,
        path=str(path),
    )
    return path


async def _publish_trade_close_event(
    event: TradeCloseEvent,
    *,
    source_path: str,
) -> dict[str, Any]:
    close_id = _canonical_trade_close_id(event)
    try:
        event.close_id = close_id
    except Exception:
        pass

    lock = _trade_close_publish_lock(close_id or "__missing__")
    async with lock:
        if _seen_recent_trade_close_emit(close_id):
            log.info(
                "executor.trade_close.duplicate_publish_skipped",
                close_id=close_id,
                trade_id=getattr(event, "trade_id", ""),
                symbol=getattr(event, "symbol", ""),
                source=source_path,
            )
            return {"published": True, "pending": False, "close_id": close_id, "duplicate": True}

        if await _trade_close_published_marker_seen(close_id):
            _remember_trade_close_emit(close_id)
            path = _trade_close_outbox_path(close_id)
            try:
                if path.exists():
                    path.unlink()
            except Exception:
                pass
            log.info(
                "executor.trade_close.duplicate_publish_skipped_durable",
                close_id=close_id,
                trade_id=getattr(event, "trade_id", ""),
                symbol=getattr(event, "symbol", ""),
                source=source_path,
            )
            return {"published": True, "pending": False, "close_id": close_id, "duplicate": True}

        # Durable intent BEFORE publish (crash window hardening).
        try:
            intent_path = await _ensure_trade_close_intent(event, close_id, source_path=source_path)
        except Exception as intent_exc:
            log.error(
                "executor.trade_close.intent_write_failed",
                close_id=close_id,
                trade_id=getattr(event, "trade_id", ""),
                symbol=getattr(event, "symbol", ""),
                source=source_path,
                error=str(intent_exc),
            )
            return {
                "published": False,
                "pending": False,
                "durable_outbox": False,
                "close_id": close_id,
                "duplicate": False,
                "error": str(intent_exc),
                "outbox_path": "",
                "outbox_error": str(intent_exc),
            }

        try:
            await redis.publish_event(RedisStream.TRADE_CLOSE, event)
            _remember_trade_close_emit(close_id)
            await _mark_trade_close_published(close_id)
            # best effort remove outbox file if present
            path = _trade_close_outbox_path(close_id)
            try:
                if path.exists():
                    path.unlink()
            except Exception:
                pass
            return {"published": True, "pending": False, "close_id": close_id, "duplicate": False}
        except Exception as exc:
            # Intent file already exists (durable). Optionally refresh last_error.
            outbox_error = None
            try:
                outbox_path = await _enqueue_trade_close_outbox(event, close_id, error=str(exc))
            except Exception as outbox_exc:
                outbox_path = intent_path
                outbox_error = str(outbox_exc)
            durable_outbox = outbox_path is not None
            log.warning(
                "executor.trade_close.publish_deferred",
                close_id=close_id,
                trade_id=getattr(event, "trade_id", ""),
                symbol=getattr(event, "symbol", ""),
                source=source_path,
                outbox=str(outbox_path) if outbox_path else "",
                error=str(exc),
                outbox_error=outbox_error,
                durable_outbox=durable_outbox,
            )
            return {
                "published": False,
                "pending": durable_outbox,
                "durable_outbox": durable_outbox,
                "close_id": close_id,
                "duplicate": False,
                "error": str(exc),
                "outbox_path": str(outbox_path) if outbox_path else "",
                "outbox_error": outbox_error,
            }


async def _quarantine_trade_close_outbox(path: Path, envelope: dict[str, Any], reason: str) -> Path:
    TRADE_CLOSE_OUTBOX_QUARANTINE_DIR.mkdir(parents=True, exist_ok=True)
    envelope = dict(envelope)
    envelope["quarantined_at"] = datetime.now(timezone.utc).isoformat()
    envelope["quarantine_reason"] = str(reason)[:500]
    data = json.dumps(envelope, ensure_ascii=False, separators=(",", ":"))
    safe_reason = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in str(reason)[:40])
    dest = TRADE_CLOSE_OUTBOX_QUARANTINE_DIR / f"{path.stem}.{int(time.time())}.{safe_reason}.json"
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{time.time_ns()}.tmp")

    def _move() -> Path:
        with tmp.open("w", encoding="utf-8") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
        os.replace(path, dest)
        return dest

    async with _TRADE_CLOSE_OUTBOX_LOCK:
        return await asyncio.to_thread(_move)


async def _drain_trade_close_outbox_once(limit: int = 20) -> dict[str, int]:
    stats = {"scanned": 0, "published": 0, "pending": 0, "failed": 0, "quarantined": 0}
    if not TRADE_CLOSE_OUTBOX_DIR.exists():
        return stats
    files = sorted(TRADE_CLOSE_OUTBOX_DIR.glob("*.json"))[:limit]
    for path in files:
        stats["scanned"] += 1
        try:
            envelope = json.loads(await asyncio.to_thread(path.read_text, encoding="utf-8"))
            event_payload = envelope.get("event") if isinstance(envelope, dict) else None
            if not isinstance(event_payload, dict):
                stats["failed"] += 1
                if isinstance(envelope, dict):
                    try:
                        dest = await _quarantine_trade_close_outbox(path, envelope, "malformed_envelope")
                        stats["quarantined"] += 1
                        log.error("executor.trade_close.outbox_quarantined", path=str(path), dest=str(dest), reason="malformed_envelope")
                    except Exception:
                        pass
                continue
            attempts = int(envelope.get("attempts", 0) or 0) if isinstance(envelope, dict) else 0
            if attempts >= TRADE_CLOSE_OUTBOX_MAX_ATTEMPTS:
                stats["failed"] += 1
                try:
                    dest = await _quarantine_trade_close_outbox(path, envelope, f"max_attempts:{attempts}")
                    stats["quarantined"] += 1
                    log.error("executor.trade_close.outbox_quarantined", path=str(path), dest=str(dest), attempts=attempts)
                except Exception:
                    pass
                continue
            event_payload.setdefault("event_type", "trade_close")
            event = TradeCloseEvent.model_validate(event_payload)
            close_id = _canonical_trade_close_id(event)
            event.close_id = close_id
            lock = _trade_close_publish_lock(close_id or "__missing__")
            async with lock:
                if _seen_recent_trade_close_emit(close_id) or await _trade_close_published_marker_seen(close_id):
                    _remember_trade_close_emit(close_id)
                    try:
                        path.unlink()
                    except Exception:
                        pass
                    stats["published"] += 1
                    continue
                await redis.publish_event(RedisStream.TRADE_CLOSE, event)
                _remember_trade_close_emit(close_id)
                await _mark_trade_close_published(close_id)
                try:
                    path.unlink()
                except Exception:
                    pass
                stats["published"] += 1
        except Exception as exc:
            stats["failed"] += 1
            try:
                envelope = json.loads(await asyncio.to_thread(path.read_text, encoding="utf-8"))
                if isinstance(envelope, dict):
                    attempts = int(envelope.get("attempts", 0) or 0) + 1
                    envelope["attempts"] = attempts
                    envelope["last_error"] = str(exc)[:1000]
                    envelope["last_attempt_at"] = datetime.now(timezone.utc).isoformat()
                    if attempts >= TRADE_CLOSE_OUTBOX_MAX_ATTEMPTS:
                        try:
                            dest = await _quarantine_trade_close_outbox(path, envelope, f"max_attempts:{attempts}")
                            stats["quarantined"] += 1
                            log.error(
                                "executor.trade_close.outbox_quarantined",
                                path=str(path), dest=str(dest), attempts=attempts, error=str(exc)[:300],
                            )
                            continue
                        except Exception:
                            pass
                    tmp = path.with_name(f".{path.name}.{os.getpid()}.{time.time_ns()}.tmp")
                    data = json.dumps(envelope, ensure_ascii=False, separators=(",", ":"))

                    def _rewrite() -> None:
                        with tmp.open("w", encoding="utf-8") as f:
                            f.write(data)
                            f.flush()
                            os.fsync(f.fileno())
                        os.replace(tmp, path)

                    await asyncio.to_thread(_rewrite)
            except Exception:
                pass
            log.warning("executor.trade_close.outbox_publish_retry_failed", path=str(path), error=str(exc))
    stats["pending"] = len(list(TRADE_CLOSE_OUTBOX_DIR.glob("*.json"))) if TRADE_CLOSE_OUTBOX_DIR.exists() else 0
    return stats


async def _trade_close_outbox_drain_loop() -> None:
    await asyncio.sleep(3)
    while True:
        try:
            stats = await _drain_trade_close_outbox_once()
            if stats.get("published") or stats.get("failed"):
                log.info("executor.trade_close.outbox_drain", **stats)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.warning("executor.trade_close.outbox_drain_loop_error", exc_info=True)
        await asyncio.sleep(TRADE_CLOSE_OUTBOX_DRAIN_SEC)


# ── Order Deduplication ───────────────────────────────────────────────────────

async def _mark_order_executed(symbol: str, side: str) -> None:
    """Record that an order was just placed so the other execution path skips it."""
    key = f"nexus:recent_orders:{symbol.upper()}:{side.upper()}"
    await redis.r.set(key, "1", ex=DEDUP_TTL_SEC)


async def _fetch_last_price(symbol: str, side: str) -> float:
    """Best-effort last price when a position vanishes without a fill quote."""
    import httpx

    from shared.service_urls import data_service_url
    data_url = data_service_url()
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(
                f"{data_url}/api/data/ticks/{symbol}",
                params={"count": 1, "source": "cache"},
            )
            if resp.status_code == 200:
                ticks = resp.json()
                if ticks:
                    t = ticks[0]
                    return float(t.get("bid" if side == "BUY" else "ask", 0) or t.get("last", 0))
    except Exception:
        pass
    return 0.0


async def _is_duplicate_order(symbol: str, side: str) -> bool:
    """Return True if this symbol+direction was already executed recently."""
    key = f"nexus:recent_orders:{symbol.upper()}:{side.upper()}"
    return await redis.r.exists(key) > 0


async def _auto_trade_enabled() -> bool:
    """Central auto-trade gate. Default True only when key is absent."""
    try:
        val = await redis.cache_get("system:auto_trade")
        if val is None:
            return True
        if isinstance(val, bool):
            return val
        if isinstance(val, (int, float)):
            return bool(val)
        if isinstance(val, str):
            return val.strip().lower() in ("1", "true", "yes", "on")
        if isinstance(val, dict):
            for k in ("enabled", "auto_trade", "value"):
                if k in val:
                    return bool(val[k])
        return bool(val)
    except Exception:
        log.warning("executor.auto_trade_check_failed", exc_info=True)
        return False


async def _risk_approve_order(req: "SendOrderRequest") -> tuple[bool, str, float | None]:
    """Defense-in-depth: REST orders must pass nexus-risk before execution."""
    import httpx

    risk_url = os.getenv("NEXUS_RISK_URL", f"http://127.0.0.1:{os.getenv('NEXUS_RISK_PORT', '9006')}").rstrip("/")
    side_u = req.side.upper().strip()
    entry = float(req.price or 0)
    if entry <= 0:
        entry = float(req.ask or 0) if side_u == "BUY" else float(req.bid or 0)
    proposal = {
        "symbol": req.symbol,
        "direction": side_u,
        "entry": entry,
        "sl": float(req.sl or 0),
        "tp1": float(req.tp or 0),
        "conviction": float(req.conviction or 0.5),
        "size": float(req.size or 0.01),
    }
    try:
        headers = {}
        internal_token = os.getenv("NEXUS_INTERNAL_TOKEN", "").strip()
        if internal_token:
            headers["X-Nexus-Internal-Token"] = internal_token
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.post(
                f"{risk_url}/api/risk/evaluate",
                json={"proposal": proposal, "state": {}, "precheck": True},
                headers=headers,
            )
            if resp.status_code != 200:
                return False, f"Risk service rejected precheck: HTTP {resp.status_code}", None
            data = resp.json()
    except Exception as exc:
        log.warning("executor.risk_precheck.failed", error=str(exc), symbol=req.symbol)
        return False, f"Risk precheck unavailable: {exc}", None

    decision = str(data.get("decision", "")).upper()
    if decision == "APPROVE":
        approved_size = data.get("approved_size")
        try:
            approved_size = float(approved_size) if approved_size is not None else None
        except Exception:
            approved_size = None
        return True, "", approved_size
    reason = data.get("reason") or "; ".join(
        v.get("message", "") for v in data.get("violations", []) if isinstance(v, dict)
    )
    return False, reason or f"Risk decision={decision}", None


# ── Anti-stacking: one signal = one open position per symbol+direction ───────
# The 60s dedup above only stops bursts; without this check the system can
# re-add to the same bet every TTL window (June 9-11: clusters of 6-7
# identical positions). Capped at the broker level so EVERY execution path
# (REST, stream consumer, agents) is covered.

MAX_PER_DIRECTION = int(os.getenv("NEXUS_MAX_PER_DIRECTION", "1"))
TRADE_META_TTL_SEC = int(os.getenv("NEXUS_TRADE_META_TTL_SEC", str(7 * 24 * 3600)))


def _symbol_names(symbol: str) -> set[str]:
    """All spellings of a symbol: logical + broker alias (MT5_SYMBOL_ALIASES)."""
    logical = symbol.upper().replace("/", "")
    names = {logical}
    for part in os.getenv("MT5_SYMBOL_ALIASES", "").split(";"):
        if "=" not in part:
            continue
        key, value = part.split("=", 1)
        k = key.strip().upper().replace("/", "")
        v = value.strip().upper()
        if logical in (k, v):
            names.update({k, v})
    return names


async def _open_same_direction_count(symbol: str, side: str) -> int:
    """Count open Nexus positions on this symbol+direction (alias-aware)."""
    names = _symbol_names(symbol)
    broker = await _get_broker()
    positions = await broker.get_positions()
    nexus_pos, _ = partition_positions(positions)
    return sum(
        1
        for p in nexus_pos
        if str(p.get("symbol", "")).upper() in names
        and str(p.get("side", "")).upper() == side.upper()
    )


async def _stacking_blocked(symbol: str, side: str) -> bool:
    """True when MAX_PER_DIRECTION Nexus positions already exist same-direction.

    Fails open (False) if the broker is unreachable so a positions glitch
    cannot freeze trading entirely — the Redis dedup still applies then.
    """
    try:
        return await _open_same_direction_count(symbol, side) >= MAX_PER_DIRECTION
    except Exception:
        log.exception("executor.stacking_check_failed", symbol=symbol, side=side)
        return False


# ── Last-line lot cap at the broker gateway ──────────────────────────────────
# The risk service sizes its own proposals, but manual/dashboard orders and any
# future path land here with an arbitrary ``size`` (a 1.0-lot order slipped
# through on June 10 and lost $410 in one trade). Clamp against the same
# risk_rules.yaml capital caps so no order can exceed them.

def _lot_caps() -> tuple[float, float]:
    """(hard_ceiling_lots, equity_divisor) from risk_rules.yaml → capital."""
    try:
        capital = config._load_yaml("risk_rules.yaml").get("capital", {})
        return (
            float(capital.get("lot_cap_hard_ceiling", 0.50)),
            float(capital.get("lot_cap_equity_divisor", 40_000)),
        )
    except Exception:
        return 0.50, 40_000.0


def _fixed_lots_map() -> dict[str, float]:
    """Per-symbol fixed lot overrides from NEXUS_FIXED_LOTS.

    Format: ``SYMBOL=lots;SYMBOL=lots`` (e.g. ``BTCUSD=0.02``). The
    equity-derived cap is calibrated for gold-sized instruments; a symbol whose
    per-lot risk is much smaller (BTC's M5 ATR is ~$31, so 0.02 lots risks
    <1% of a small account) would otherwise be clamped below its intended size.
    """
    out: dict[str, float] = {}
    for part in os.getenv("NEXUS_FIXED_LOTS", "").split(";"):
        if "=" not in part:
            continue
        key, value = part.split("=", 1)
        try:
            out[key.strip().upper().replace("/", "")] = float(value)
        except ValueError:
            continue
    return out


async def _clamp_lot_size(size: float, symbol: str = "") -> float:
    hard_ceiling, divisor = _lot_caps()

    # A per-symbol fixed lot wins over the equity heuristic, but is still
    # bounded by the absolute hard ceiling from risk_rules.yaml.
    fixed = _fixed_lots_map().get(symbol.strip().upper().replace("/", "")) if symbol else None
    if fixed is not None:
        lots = max(0.01, min(fixed, hard_ceiling))
        if abs(lots - size) > 1e-9:
            log.info("executor.lot_size_fixed", symbol=symbol, requested=size, fixed=lots)
        return lots

    cap = hard_ceiling
    try:
        broker = await _get_broker()
        account = await broker.get_account_info()
        if account.equity > 0:
            cap = min(cap, max(0.01, round(account.equity / divisor, 2)))
    except Exception:
        pass
    if size > cap:
        log.warning("executor.lot_size_clamped", requested=size, cap=cap)
        return cap
    return size


# ── Trade metadata (strategy/conviction/session) for close-time telemetry ────

_strategy_from_comment = strategy_from_comment


async def _current_regime() -> str:
    """Read the live regime from the regime publisher (nexus_ml) as fallback."""
    try:
        raw = await redis.r.get("nexus:regime:current")
        if raw:
            if isinstance(raw, bytes):
                raw = raw.decode()
            return str(json.loads(raw).get("regime", "") or "")
    except Exception:
        pass
    return ""


async def _is_nexus_owned_position(position_id: str) -> bool:
    """Allow only Nexus-tagged positions to be modified/closed through Nexus."""
    try:
        broker = await _get_broker()
        positions = await broker.get_positions()
        nexus_pos, _ = partition_positions(positions)
        pid = str(position_id)
        return any(str(p.get("id")) == pid for p in nexus_pos)
    except Exception:
        log.exception("executor.ownership_check_failed", position_id=position_id)
        return False


async def _is_risk_reducing_modify(position_id: str, req: ModifyPositionRequest) -> bool:
    """Allow kill-switch modifications only when they reduce risk.

    Conservative rules:
    - SL tightening is allowed.
    - SL removal/loosening is blocked.
    - TP changes are blocked during kill-switch (ambiguous risk profile).
    - If current position cannot be determined, fail closed.
    """
    try:
        broker = await _get_broker()
        positions = await broker.get_positions()
        nexus_pos, _ = partition_positions(positions)
        pid = str(position_id)
        pos = next((p for p in nexus_pos if str(p.get("id")) == pid), None)
        if not pos:
            return False

        side = str(pos.get("side", "")).upper()
        cur_sl = float(pos.get("sl", 0) or 0)
        cur_tp = float(pos.get("tp", 0) or 0)
        new_sl = req.sl
        new_tp = req.tp

        # Any TP change is blocked during kill-switch for safety.
        if new_tp is not None and float(new_tp) != cur_tp:
            return False

        # No SL change -> not risk-reducing.
        if new_sl is None or float(new_sl) == cur_sl:
            return False

        sl = float(new_sl)
        if side == "BUY":
            # Tighten SL upward only; never remove or loosen.
            return sl > cur_sl > 0
        if side == "SELL":
            # Tighten SL downward only; never remove or loosen.
            return 0 < sl < cur_sl if cur_sl > 0 else False
        return False
    except Exception:
        log.exception("executor.kill_switch.modify_risk_check_failed", position_id=position_id)
        return False


async def _store_trade_meta(order_id: str, meta: dict[str, Any]) -> None:
    """Persist signal context at order time so close events can be enriched."""
    if not order_id:
        return
    try:
        # Regime at entry is what matters for learning — fall back to the
        # live regime publisher when the order didn't carry one.
        if not meta.get("regime"):
            meta["regime"] = await _current_regime()
        await redis.r.set(
            f"nexus:trade_meta:{order_id}",
            json.dumps(meta, default=str),
            ex=TRADE_META_TTL_SEC,
        )
    except Exception:
        log.exception("executor.trade_meta_store_failed", order_id=order_id)


async def _save_entry_ctx(
    order_id: str,
    symbol: str,
    side: str,
    fill_price: float,
    sl: float | None,
    tp: float | None,
) -> None:
    """Snapshot the live M5 feature vector at order time for outcome-labelled training."""
    if not order_id:
        return
    try:
        feat_raw = await redis.r.get(f"nexus:features:{symbol.upper()}:M5")
        if not feat_raw:
            return
        feat_data = json.loads(feat_raw) if isinstance(feat_raw, (str, bytes)) else {}
        features = feat_data.get("features", feat_data) if isinstance(feat_data, dict) else {}
        ctx = {
            "features": features,
            "symbol": symbol,
            "side": side,
            "entry": fill_price,
            "sl": sl,
            "tp": tp,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        await redis.r.set(
            f"nexus:trade:entry_ctx:{order_id}",
            json.dumps(ctx, default=str),
            ex=48 * 3600,
        )
    except Exception:
        log.debug("executor.entry_ctx_save_failed", order_id=order_id)


async def _enforce_signal_protection(
    broker: BrokerAdapter,
    result: OrderResponse,
    symbol: str,
    side: str,
    sl: float | None,
    tp: float | None,
) -> None:
    """I-023: verify the broker actually carries the signal SL/TP after fill.

    MT5 accepts an order without protective levels in some modes. If the
    position is missing a stop, or has a WORSE one than the approved signal,
    restore the signal levels immediately. Never widens a good stop.
    """
    if not result.is_success() or (not sl and not tp):
        return
    try:
        position_id = str((result.raw_response or {}).get("deal") or result.order_id)
        positions = await broker.get_positions()
        pos = next(
            (p for p in positions
             if str(p.get("id")) == position_id
             or (p.get("symbol") == symbol and p.get("side") == side
                 and str(p.get("id")) == str(result.order_id))),
            None,
        )
        if pos is None:
            log.warning("executor.sl_enforce.position_not_found",
                        symbol=symbol, side=side, position_id=position_id)
            return
        buy = side.upper() == "BUY"
        changes: dict[str, float] = {}
        current_sl = float(pos.get("sl") or 0)
        if sl and sl > 0:
            if current_sl <= 0 or (buy and current_sl < sl) or (not buy and current_sl > sl):
                changes["sl"] = sl
        current_tp = float(pos.get("tp") or 0)
        if tp and tp > 0:
            if current_tp <= 0 or (buy and current_tp < tp) or (not buy and current_tp > tp):
                changes["tp"] = tp
        if not changes:
            return
        modified = await broker.modify_order(str(pos["id"]), **changes)
        if modified.is_success():
            log.warning("executor.sl_enforce.restored",
                        symbol=symbol, side=side, position_id=pos["id"],
                        old_sl=current_sl, old_tp=current_tp, changes=changes)
        else:
            log.error("executor.sl_enforce.failed",
                      symbol=symbol, side=side, position_id=pos["id"],
                      error=modified.error)
    except Exception:
        log.exception("executor.sl_enforce.error", symbol=symbol, side=side)


async def _load_trade_meta(order_id: str) -> dict[str, Any]:
    try:
        raw = await redis.r.get(f"nexus:trade_meta:{order_id}")
        if not raw:
            return {}
        if isinstance(raw, bytes):
            raw = raw.decode()
        return json.loads(raw)
    except Exception:
        return {}


def _planned_rr(entry: float, sl: float, tp: float) -> float:
    """Reward:risk planned at entry; 0 when SL/TP were not set."""
    risk = abs(entry - sl)
    if entry <= 0 or sl <= 0 or tp <= 0 or risk <= 0:
        return 0.0
    return round(abs(tp - entry) / risk, 2)


_broker: BrokerAdapter | None = None
_broker_connected = False


# ── Broker Factory ────────────────────────────────────────────────────────────

def _create_broker(broker_type: str) -> BrokerAdapter:
    if broker_type == "mt5":
        return MT5Executor()
    elif broker_type == "ibkr":
        return IBKRExecutor()
    elif broker_type in ("ccxt", "binance", "bybit", "okx"):
        exchange_id = broker_type if broker_type != "ccxt" else "binance"
        return CCXTExecutor(exchange_id=exchange_id)
    else:
        log.warning("executor.unknown_broker", broker=broker_type, fallback="mt5")
        return MT5Executor()


async def _get_broker() -> BrokerAdapter:
    global _broker, _broker_connected
    if _broker is None:
        _broker = _create_broker(DEFAULT_BROKER)
    if not _broker_connected:
        try:
            _broker_connected = await _broker.connect()
            log.info("executor.broker_connected", broker=DEFAULT_BROKER)
        except Exception as exc:
            log.error("executor.broker_connect_failed", error=str(exc))
    return _broker


# ── Request / Response Models ─────────────────────────────────────────────────

class SendOrderRequest(BaseModel):
    symbol: str
    side: str
    order_type: str = "MARKET"
    size: float = 0.01
    price: float = 0.0
    sl: float = 0.0
    tp: float = 0.0
    slippage: int = 10
    comment: str = "nexus:manual"
    use_smart_routing: bool = True
    bid: float = 0.0
    ask: float = 0.0
    current_spread: float = 0.0
    # Signal context — persisted at order time so close telemetry is complete.
    strategy: str = ""
    conviction: float = 0.0
    session: str = ""
    atr: float = 0.0
    regime: str = ""


class ModifyPositionRequest(BaseModel):
    sl: float | None = None
    tp: float | None = None


class OrderResponseModel(BaseModel):
    order_id: str = ""
    symbol: str = ""
    side: str = ""
    order_type: str = ""
    requested_price: float = 0.0
    fill_price: float = 0.0
    size: float = 0.0
    sl: float = 0.0
    tp: float = 0.0
    status: str = "PENDING"
    error: str = ""
    broker: str = ""
    routing: dict[str, Any] = Field(default_factory=dict)


# ── Background Stream Consumer ────────────────────────────────────────────────

async def _execution_stream_consumer() -> None:
    """Consume approved risk decisions and execute orders."""
    await redis.connect()
    log.info("executor.stream_consumer.started")

    async for msg in redis.consume_stream(
        RedisStream.RISK_DECISION,
        CONSUMER_GROUP,
        CONSUMER_NAME,
    ):
        event = msg.event
        try:
            decision = getattr(event, "decision", "")
            if decision != "APPROVE":
                log.debug("executor.skipping_rejected", decision=decision)
                continue

            event_data = event.data if isinstance(event.data, dict) else {}
            if event_data.get("skip_execution") or event_data.get("already_executed"):
                log.info(
                    "executor.stream_consumer.skip_already_executed",
                    symbol=event_data.get("symbol", getattr(event, "symbol", "")),
                    order_id=event_data.get("order_id", ""),
                )
                continue
            symbol = event_data.get("symbol", getattr(event, "symbol", ""))
            side = str(event_data.get("side", event_data.get("direction", "BUY")) or "BUY").upper().strip()
            if side not in ("BUY", "SELL"):
                log.warning("executor.stream_consumer.invalid_side", symbol=event_data.get("symbol", ""), side=side)
                continue
            size = float(getattr(event, "approved_size", 0.01))
            entry = float(event_data.get("entry", event_data.get("price", 0)) or 0)
            sl = float(event_data.get("sl", 0) or 0)
            tp = float(event_data.get("tp", event_data.get("tp1", 0)) or 0)

            if not symbol or size <= 0:
                log.warning(
                    "executor.skipping_incomplete_decision",
                    symbol=symbol,
                    size=size,
                    has_data=bool(event_data),
                )
                continue

            # ── Dedup: skip if this symbol+direction was already executed ─
            if await _is_duplicate_order(symbol, side):
                log.info(
                    "executor.stream_consumer.dedup_skip",
                    symbol=symbol,
                    side=side,
                    reason="order already executed recently via REST or other path",
                )
                continue

            # ── Anti-stacking: never pile onto an already-open direction ──
            if await _stacking_blocked(symbol, side):
                log.info(
                    "executor.stream_consumer.stacking_block",
                    symbol=symbol,
                    side=side,
                    max_per_direction=MAX_PER_DIRECTION,
                )
                continue

            # ── Kill switch / auto-trade gate ──────────────────────────
            kill_switch, _raw_kill = await read_kill_switch(redis)
            if kill_switch:
                log.warning(
                    "executor.kill_switch_active",
                    symbol=symbol,
                    side=side,
                    size=size,
                )
                continue
            if not await _auto_trade_enabled():
                log.info(
                    "executor.auto_trade_disabled",
                    symbol=symbol,
                    side=side,
                    size=size,
                )
                continue

            # ── T10: Shadow-only mode — لا تنفيذ، تسجيل shadow_trades فقط ──
            try:
                session_state = await redis.cache_get("session:state")
                _mode = (session_state or {}).get("mode", "paper") if isinstance(session_state, dict) else "paper"
                if _mode == "shadow":
                    from services.nexus_agents.shadow_trades import record_shadow_trade
                    price = float(event_data.get("price", 0) or 0)
                    if price > 0:
                        await record_shadow_trade(
                            redis,
                            symbol=symbol,
                            side=side,
                            entry_price=price,
                            conviction=int(float(event_data.get("conviction", 0) or 0)),
                            reason=f"shadow_only:{str(event_data.get('strategy', 'nexus'))}",
                            session=str(event_data.get("session", "")),
                            verdict="SHADOW",
                        )
                    log.info(
                        "executor.shadow_only_recorded",
                        symbol=symbol, side=side, price=price,
                    )
                    continue
            except Exception:
                log.warning("executor.shadow_gate_failed — falling through", exc_info=True)

            # Demo interlock: paper/live allowed only on a demo server; a real-money server is always refused.
            allowed, reason = _paper_demo_order_allowed()
            if not allowed:
                log.warning("executor.mode_blocked", symbol=symbol, side=side, reason=reason)
                continue

            strategy = str(event_data.get("strategy", event_data.get("source", "risk")))
            comment = normalize_nexus_comment(
                str(event_data.get("comment", "")),
                strategy=strategy,
            )
            size = await _clamp_lot_size(size, symbol)
            order_req = OrderRequest(
                symbol=symbol,
                side=OrderSide.BUY if side.upper() == "BUY" else OrderSide.SELL,
                order_type=OrderType.MARKET,
                size=size,
                price=entry,
                sl=sl,
                tp=tp,
                comment=comment,
            )

            broker = await _get_broker()
            result = await broker.send_order(order_req)

            if result.is_success():
                await _mark_order_executed(symbol, side)
                await _store_trade_meta(result.order_id, {
                    "strategy": _strategy_from_comment(comment) or strategy,
                    "conviction": float(event_data.get("conviction", 0) or 0),
                    "session": str(event_data.get("session", "") or ""),
                    "atr": float(event_data.get("atr", 0) or 0),
                    "regime": str(event_data.get("regime", "") or ""),
                    "entry": result.fill_price,
                    "sl": sl,
                    "tp": tp,
                    "size": result.size,
                    "rr_planned": _planned_rr(result.fill_price, sl, tp),
                    "comment": comment,
                })
                await _save_entry_ctx(result.order_id, symbol, side, result.fill_price, sl, tp)
                await _enforce_signal_protection(broker, result, symbol, side, sl, tp)

            order_event = OrderEvent(
                source=SERVICE_NAME,
                correlation_id=event.correlation_id,
                order_id=result.order_id,
                symbol=result.symbol,
                side=result.side,
                order_type=result.order_type,
                price=result.fill_price,
                size=result.size,
                status=result.status.value,
            )
            await redis.publish_event(RedisStream.ORDER_STREAM, order_event)

            if result.is_success():
                pos_event = PositionUpdateEvent(
                    source=SERVICE_NAME,
                    correlation_id=event.correlation_id,
                    position_id=result.order_id,
                    symbol=result.symbol,
                    current_price=result.fill_price,
                    status="open",
                )
                await redis.publish_event(RedisStream.POSITION_UPDATE, pos_event)

        except Exception:
            log.exception("executor.stream_consumer.error")
        finally:
            # P0-B: explicit ack (preserve legacy at-most-once until PEL reclaim/DLQ).
            try:
                await msg.ack()
            except Exception:
                log.warning("executor.stream_consumer.ack_failed", msg_id=getattr(msg, "msg_id", ""))


# ── Position Monitor (detect SL/TP closes by broker) ─────────────────────────

_tracked_positions: dict[str, dict[str, Any]] = {}

POSITION_POLL_SEC = int(os.getenv("NEXUS_POSITION_POLL_SEC", "5"))


async def _real_close_data(position_id: str) -> dict[str, Any] | None:
    """D-01: fetch the REAL close numbers from MT5 deal history.

    Returns None when the broker cannot provide deal history (caller must
    fall back to the polling snapshot and log a warning — never invent).
    net pnl = Σ(profit + commission + swap) over every deal of the position.
    """
    try:
        broker = await _get_broker()
        fn = getattr(broker, "get_position_deals", None)
        if fn is None:
            return None
        deals = await fn(position_id)
        if not deals:
            return None
        deals.sort(key=lambda d: int(d.get("time_msc", 0) or 0))
        in_deals = [d for d in deals if int(d.get("entry", 0) or 0) == 0]
        out_deals = [d for d in deals if int(d.get("entry", 0) or 0) == 1]
        if not out_deals:
            return None
        first = in_deals[0] if in_deals else deals[0]
        last_out = out_deals[-1]
        vol_out = sum(float(d.get("volume", 0) or 0) for d in out_deals)
        if vol_out > 0:
            exit_price = sum(
                float(d.get("price", 0) or 0) * float(d.get("volume", 0) or 0)
                for d in out_deals
            ) / vol_out
        else:
            exit_price = float(last_out.get("price", 0) or 0)
        opened_at = datetime.fromtimestamp(
            int(first.get("time_msc", 0) or 0) / 1000, tz=timezone.utc,
        )
        closed_at = datetime.fromtimestamp(
            int(last_out.get("time_msc", 0) or 0) / 1000, tz=timezone.utc,
        )
        return {
            "pnl_usd": sum(
                float(d.get("profit", 0) or 0)
                + float(d.get("commission", 0) or 0)
                + float(d.get("swap", 0) or 0)
                for d in deals
            ),
            "commission": sum(float(d.get("commission", 0) or 0) for d in deals),
            "swap": sum(float(d.get("swap", 0) or 0) for d in deals),
            "volume": vol_out,
            "exit_price": exit_price,
            "entry_price": float(first.get("price", 0) or 0),
            "deal_ticket": int(last_out.get("ticket", 0) or 0),
            "position_id": int(last_out.get("position_id", 0) or 0),
            "magic": int(last_out.get("magic", 0) or 0),
            "comment": str(first.get("comment", "") or ""),
            "opened_at": opened_at.isoformat(),
            "closed_at": closed_at.isoformat(),
        }
    except Exception:
        log.exception("executor.real_close_data.failed", position_id=position_id)
        return None


async def _position_monitor() -> None:
    """Poll broker positions and detect when a position disappears (SL/TP hit).

    MT5 (and most brokers) close positions server-side when SL/TP is reached.
    The position simply vanishes from ``get_positions()``.  This monitor
    detects the removal and publishes a ``TradeCloseEvent`` so the data
    pipeline can persist the trade to history and the dashboard shows it.
    """
    await asyncio.sleep(8)
    log.info("executor.position_monitor.started", poll_sec=POSITION_POLL_SEC)

    while True:
        try:
            broker = await _get_broker()
            live_positions = await broker.get_positions()
            live_ids = {str(p["id"]) for p in live_positions}

            for pid, tracked in list(_tracked_positions.items()):
                if pid not in live_ids:
                    log.info(
                        "executor.position_monitor.closed_detected",
                        position_id=pid,
                        symbol=tracked.get("symbol", ""),
                    )
                    entry_price = float(tracked.get("entry_price", 0))
                    side = tracked.get("side", "BUY")
                    symbol = tracked.get("symbol", "")

                    # D-01: real MT5 deal numbers first; the polling snapshot is
                    # only a fallback, and any mismatch is logged, not hidden.
                    real = await _real_close_data(str(pid))
                    snapshot_pnl = float(tracked.get("pnl_usd", 0) or 0)
                    if real:
                        pnl_usd = float(real["pnl_usd"])
                        if abs(snapshot_pnl - pnl_usd) > 0.01:
                            log.warning(
                                "executor.position_monitor.pnl_snapshot_mismatch",
                                position_id=pid,
                                snapshot=snapshot_pnl,
                                mt5_deal=round(pnl_usd, 2),
                            )
                        commission = float(real["commission"])
                        swap = float(real["swap"])
                        volume = float(real["volume"])
                        deal_ticket = int(real["deal_ticket"])
                        position_id_int = int(real["position_id"])
                        magic = int(real["magic"])
                        deal_comment = str(real["comment"])
                        opened_at = str(real["opened_at"])
                        entry_price = float(real["entry_price"]) or entry_price
                    else:
                        log.warning(
                            "executor.position_monitor.no_deal_history",
                            position_id=pid,
                            detail="persisted pnl is a polling snapshot, not the broker deal",
                        )
                        pnl_usd = snapshot_pnl
                        commission = 0.0
                        swap = 0.0
                        volume = float(tracked.get("size", 0) or 0)
                        deal_ticket = 0
                        position_id_int = int(str(pid)) if str(pid).isdigit() else 0
                        magic = 0
                        deal_comment = str(tracked.get("comment", ""))
                        opened_at = str(tracked.get("opened_at", ""))

                    if real and float(real["exit_price"]) > 0:
                        exit_price = float(real["exit_price"])
                    else:
                        exit_price = float(tracked.get("current_price", 0) or tracked.get("exit_price", 0))
                        if exit_price <= 0:
                            exit_price = await _fetch_last_price(symbol, side)

                    pnl_pips = 0.0
                    if entry_price > 0 and exit_price > 0:
                        diff = exit_price - entry_price
                        if side == "SELL":
                            diff = -diff
                        pnl_pips = round(price_to_pips(symbol, diff), 1)

                    meta = await _load_trade_meta(pid)
                    comment = normalize_nexus_comment(deal_comment)
                    close_event = TradeCloseEvent(
                        source=SERVICE_NAME,
                        trade_id=pid,
                        symbol=symbol,
                        side=side,
                        entry_price=entry_price,
                        exit_price=exit_price,
                        pnl_pips=pnl_pips,
                        pnl_usd=pnl_usd,
                        rr_ratio=float(meta.get("rr_planned", 0) or 0),
                        reason="sl_tp_hit",
                        opened_at=opened_at,
                        session=str(meta.get("session") or tracked.get("session", "")),
                        conviction=float(
                            meta.get("conviction") or tracked.get("conviction", 0) or 0
                        ),
                        size=volume,
                        atr=float(meta.get("atr", 0) or 0),
                        regime=str(meta.get("regime", "") or ""),
                        volume=volume,
                        commission=commission,
                        swap=swap,
                        deal_ticket=deal_ticket,
                        position_id=position_id_int,
                        magic=magic,
                        comment=deal_comment,
                        data={
                            "source": comment,
                            "strategy": str(
                                meta.get("strategy") or _strategy_from_comment(comment)
                            ),
                        },
                    )
                    publish_result = await _publish_trade_close_event(
                        close_event, source_path="position_monitor"
                    )
                    if publish_result.get("pending"):
                        log.warning(
                            "executor.position_monitor.trade_close_pending",
                            position_id=pid,
                            close_id=publish_result.get("close_id"),
                        )
                        del _tracked_positions[pid]
                    elif publish_result.get("published") or publish_result.get("duplicate"):
                        del _tracked_positions[pid]
                    else:
                        log.error(
                            "executor.position_monitor.trade_close_not_durable",
                            position_id=pid,
                            close_id=publish_result.get("close_id"),
                            error=publish_result.get("error"),
                            outbox_error=publish_result.get("outbox_error"),
                        )
                        # Keep tracked position so monitor can retry on next loop.

            for p in live_positions:
                _tracked_positions[str(p["id"])] = p

            nexus_positions, _ = partition_positions(live_positions)

            # --- Trailing SL (Nexus-owned positions only) ---
            # Move SL to breakeven once profit >= 1.5x SL distance.
            # Trail further once profit >= 2.5x SL distance.
            for p in nexus_positions:
                if not is_nexus_comment(p.get("comment")):
                    continue
                try:
                    pid = str(p["id"])
                    side = str(p.get("side", "BUY"))
                    entry_price = float(p.get("entry_price", 0) or 0)
                    current_price = float(p.get("current_price", 0) or 0)
                    current_sl = float(p.get("sl", 0) or 0)

                    if entry_price <= 0 or current_price <= 0 or current_sl <= 0:
                        continue

                    sl_dist = abs(entry_price - current_sl)
                    if sl_dist < 1e-6:
                        continue

                    new_sl: float | None = None

                    if side == "BUY":
                        profit_dist = current_price - entry_price
                        if profit_dist >= sl_dist * 2.5:
                            # Trail: keep SL at current_price minus half the original SL distance
                            trail = current_price - sl_dist * 0.5
                            if trail > current_sl + 1e-6:
                                new_sl = round(trail, 5)
                        elif profit_dist >= sl_dist * 1.5:
                            # Breakeven: move SL just above entry
                            be = entry_price + sl_dist * 0.1
                            if be > current_sl + 1e-6:
                                new_sl = round(be, 5)
                    else:  # SELL
                        profit_dist = entry_price - current_price
                        if profit_dist >= sl_dist * 2.5:
                            trail = current_price + sl_dist * 0.5
                            if trail < current_sl - 1e-6:
                                new_sl = round(trail, 5)
                        elif profit_dist >= sl_dist * 1.5:
                            be = entry_price - sl_dist * 0.1
                            if be < current_sl - 1e-6:
                                new_sl = round(be, 5)

                    if new_sl is not None:
                        allowed, reason = _paper_demo_order_allowed()
                        ks_active, _raw_kill = await read_kill_switch(redis)
                        if not allowed or ks_active:
                            log.warning("executor.trailing_sl.blocked", pid=pid, reason=reason)
                            continue
                        result = await broker.modify_order(pid, sl=new_sl)
                        if result.is_success():
                            log.info(
                                "executor.trailing_sl.updated",
                                pid=pid, side=side,
                                old_sl=current_sl, new_sl=new_sl,
                                profit_dist=round(profit_dist, 5),
                            )
                            _tracked_positions[pid]["sl"] = new_sl
                except Exception:
                    log.debug("executor.trailing_sl.error", exc_info=True)

        except asyncio.CancelledError:
            break
        except Exception:
            log.exception("executor.position_monitor.error")

        await asyncio.sleep(POSITION_POLL_SEC)


# ── RL Lifecycle Action Executor ─────────────────────────────────────────────
# Reads RL recommendations from Redis and executes them on the broker.
# Only acts on non-HOLD actions to avoid excessive broker calls.

LIFECYCLE_POLL_SEC = int(os.getenv("NEXUS_LIFECYCLE_POLL_SEC", "30"))
_executed_lifecycle: dict[str, str] = {}  # ticket → last executed action


async def _lifecycle_action_executor() -> None:
    """Poll Redis for RL lifecycle recommendations and execute on broker."""
    await asyncio.sleep(15)  # let position monitor start first
    log.info("executor.lifecycle.started", poll_sec=LIFECYCLE_POLL_SEC)

    while True:
        try:
            # Only run if kill switch is off and PAPER/demo interlock allows it.
            kill_switch, _raw_kill = await read_kill_switch(redis)
            allowed, reason = _paper_demo_order_allowed()
            if kill_switch or not allowed:
                log.warning("executor.lifecycle.blocked", reason=reason)
                await asyncio.sleep(LIFECYCLE_POLL_SEC)
                continue

            raw = await redis.r.get("nexus:rl:lifecycle:all")
            if not raw:
                await asyncio.sleep(LIFECYCLE_POLL_SEC)
                continue

            import json as _json
            actions = _json.loads(raw)
            broker = await _get_broker()
            try:
                live_positions = await broker.get_positions()
            except Exception:
                log.debug("executor.lifecycle.positions_fetch_error", exc_info=True)
                await asyncio.sleep(LIFECYCLE_POLL_SEC)
                continue
            nexus_positions, _ = partition_positions(live_positions)
            owned_tickets = {str(p.get("id")) for p in nexus_positions if isinstance(p, dict)}

            for action_data in actions:
                try:
                    ticket = str(action_data.get("ticket", "")).strip()
                    action = str(action_data.get("action", "HOLD"))
                    confidence = float(action_data.get("confidence", 0.0))

                    # Skip HOLD or low-confidence
                    if action == "HOLD" or confidence < 0.55:
                        continue

                    # Only act on Nexus-owned positions (fail-closed)
                    if ticket not in owned_tickets:
                        log.warning("executor.lifecycle.ownership_blocked", ticket=ticket, action=action)
                        continue

                    # Skip if we already acted on this ticket with this action
                    prev = _executed_lifecycle.get(ticket)
                    if prev == action:
                        continue

                    symbol = str(action_data.get("symbol", ""))
                    side = str(action_data.get("side", "BUY"))
                    entry_price = float(action_data.get("entry_price", 0.0))
                    current_price = float(action_data.get("current_price", entry_price))
                    lot_size = float(action_data.get("lot_size", 0.01))

                    if action == "CLOSE_NOW":
                        result = await broker.close_position(ticket)
                        if result.is_success():
                            log.info("executor.lifecycle.close_now",
                                     ticket=ticket, symbol=symbol, confidence=confidence)
                            _executed_lifecycle[ticket] = action
                        else:
                            log.warning("executor.lifecycle.close_now_failed",
                                        ticket=ticket, error=result.error)

                    elif action == "MOVE_SL_BREAKEVEN":
                        # Set SL just at entry price (+10% of SL distance on favorable side)
                        pip_value = 0.01 if "XAU" in symbol else 0.0001
                        sl_buffer = 5 * pip_value  # 5 pip buffer past entry
                        new_sl = (entry_price + sl_buffer) if side == "BUY" else (entry_price - sl_buffer)
                        result = await broker.modify_order(ticket, sl=round(new_sl, 5))
                        if result.is_success():
                            log.info("executor.lifecycle.breakeven",
                                     ticket=ticket, new_sl=new_sl, confidence=confidence)
                            _executed_lifecycle[ticket] = action

                    elif action == "TAKE_PARTIAL_50PCT":
                        partial_size = round(lot_size * 0.5, 2)
                        if partial_size >= 0.01:
                            result = await broker.close_position(ticket, size=partial_size)
                            if result.is_success():
                                log.info("executor.lifecycle.partial_50",
                                         ticket=ticket, partial_lots=partial_size, confidence=confidence)
                                _executed_lifecycle[ticket] = action

                    elif action == "TRAIL_SL_1ATR":
                        # Get ATR from Redis features
                        try:
                            feat_raw = await redis.r.get(f"nexus:features:{symbol}:M5")
                            atr = 5.0
                            if feat_raw:
                                feat_data = _json.loads(feat_raw)
                                feats = feat_data.get("features", feat_data)
                                atr = float(feats.get("atr_14", feats.get("atr", 5.0)))
                            # Trail 1 ATR from current price
                            pip_value = 0.01 if "XAU" in symbol else 0.0001
                            trail_sl = (current_price - atr) if side == "BUY" else (current_price + atr)
                            result = await broker.modify_order(ticket, sl=round(trail_sl, 5))
                            if result.is_success():
                                log.info("executor.lifecycle.trail_1atr",
                                         ticket=ticket, trail_sl=trail_sl, atr=atr, confidence=confidence)
                                _executed_lifecycle[ticket] = action
                        except Exception:
                            log.debug("executor.lifecycle.trail_atr_error", ticket=ticket, exc_info=True)

                except Exception:
                    log.debug("executor.lifecycle.action_error", exc_info=True)

        except asyncio.CancelledError:
            break
        except Exception:
            log.exception("executor.lifecycle.error")

        await asyncio.sleep(LIFECYCLE_POLL_SEC)


# ── Lifespan ──────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    await redis.connect()
    log.info("executor.service.started", port=SERVICE_PORT, broker=DEFAULT_BROKER)
    try:
        drain_stats = await _drain_trade_close_outbox_once(limit=100)
        if drain_stats.get("scanned"):
            log.info("executor.trade_close.outbox_startup_drain", **drain_stats)
    except Exception:
        log.warning("executor.trade_close.outbox_startup_drain_failed", exc_info=True)
    consumer_task = asyncio.create_task(_execution_stream_consumer())
    monitor_task = asyncio.create_task(_position_monitor())
    lifecycle_task = asyncio.create_task(_lifecycle_action_executor())
    outbox_drain_task = asyncio.create_task(_trade_close_outbox_drain_loop())
    try:
        yield
    finally:
        outbox_drain_task.cancel()
        lifecycle_task.cancel()
        monitor_task.cancel()
        consumer_task.cancel()
        for t in (outbox_drain_task, lifecycle_task, monitor_task, consumer_task):
            try:
                await t
            except asyncio.CancelledError:
                pass
        if _broker:
            await _broker.disconnect()
        await redis.disconnect()
        log.info("executor.service.stopped")


# ── FastAPI App ───────────────────────────────────────────────────────────────

app = FastAPI(
    title="Nexus Executor",
    version="2.0.0",
    lifespan=lifespan,
)


@app.get("/health")
async def health():
    redis_ok = await redis.health_check()
    paper_ok, paper_reason = _paper_demo_order_allowed()
    try:
        auto_trade = await _auto_trade_enabled()
    except Exception:
        auto_trade = False
    try:
        kill_switch, _raw_kill = await read_kill_switch(redis)
    except Exception:
        kill_switch = False
    return {
        "service": SERVICE_NAME,
        "status": "healthy" if redis_ok else "degraded",
        "redis": redis_ok,
        "broker": DEFAULT_BROKER,
        "broker_connected": _broker_connected,
        "trading_mode_env": os.getenv("NEXUS_TRADING_MODE", "paper"),
        "paper_demo_allowed": paper_ok,
        "paper_demo_reason": paper_reason,
        "auto_trade_enabled": auto_trade,
        "kill_switch": kill_switch,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


def _verify_internal_request(x_nexus_internal_token: str | None = Header(default=None)) -> None:
    """Optional service-to-service guard. Enforced only when token is configured."""
    expected = os.getenv("NEXUS_INTERNAL_TOKEN", "").strip()
    if not expected:
        return
    if not x_nexus_internal_token or x_nexus_internal_token.strip() != expected:
        raise HTTPException(status_code=401, detail="Unauthorized internal request")


def _paper_demo_order_allowed() -> tuple[bool, str]:
    """Demo-only order gate (name kept for call-site compatibility).

    Both ``paper`` and ``live`` modes may trade, but only when ``MT5_SERVER``
    is a demo server. A non-demo (real-money) server is refused
    unconditionally in every mode, so setting ``NEXUS_TRADING_MODE=live``
    can never reach real money while the terminal is logged into a demo
    account. Unknown modes fail closed.
    """
    mode = os.getenv("NEXUS_TRADING_MODE", "paper").strip().lower()
    if mode not in ("paper", "live"):
        return False, f"Unknown trading mode blocked: NEXUS_TRADING_MODE={mode!r} (expected paper or live)"
    server = os.getenv("MT5_SERVER", "")
    if "demo" not in server.lower():
        return False, f"NON_DEMO broker blocked: MT5_SERVER={server!r} (demo server required in every mode)"
    return True, ""


@app.post("/api/executor/order", response_model=OrderResponseModel)
async def send_order(req: SendOrderRequest, _: None = Depends(_verify_internal_request)):
    try:
        # Demo interlock: paper/live allowed ONLY on a demo account; a
        # real-money server is refused in every mode. Shadow session still wins.
        allowed, reason = _paper_demo_order_allowed()
        if not allowed:
            log.warning("executor.rest.mode_blocked", symbol=req.symbol, side=req.side, reason=reason)
            return OrderResponseModel(
                symbol=req.symbol,
                side=req.side.upper(),
                status="MODE_BLOCKED",
                error=reason,
            )
        try:
            session_state = await redis.cache_get("session:state")
            if isinstance(session_state, dict) and session_state.get("mode") == "shadow":
                return OrderResponseModel(
                    symbol=req.symbol, side=req.side.upper(),
                    status="SHADOW_ONLY", error="Session is shadow-only",
                )
        except Exception:
            pass
        ks_active, _raw_kill = await read_kill_switch(redis)
        if ks_active:
            log.warning("executor.rest.kill_switch_blocked", symbol=req.symbol, side=req.side)
            return OrderResponseModel(
                symbol=req.symbol,
                side=req.side.upper(),
                status="KILL_SWITCH_BLOCKED",
                error="Kill switch is active",
            )
        if not await _auto_trade_enabled():
            log.info("executor.rest.auto_trade_disabled", symbol=req.symbol, side=req.side)
            return OrderResponseModel(
                symbol=req.symbol,
                side=req.side.upper(),
                status="AUTO_TRADE_DISABLED",
                error="Auto-trade is disabled",
            )
        if await _is_duplicate_order(req.symbol, req.side):
            log.info(
                "executor.rest.dedup_skip",
                symbol=req.symbol,
                side=req.side,
            )
            return OrderResponseModel(
                symbol=req.symbol,
                side=req.side.upper(),
                status="DEDUP_SKIPPED",
                error="Duplicate order: same symbol+direction executed recently",
            )

        if await _stacking_blocked(req.symbol, req.side):
            log.info(
                "executor.rest.stacking_block",
                symbol=req.symbol,
                side=req.side,
                max_per_direction=MAX_PER_DIRECTION,
            )
            return OrderResponseModel(
                symbol=req.symbol,
                side=req.side.upper(),
                status="STACKING_BLOCKED",
                error=(
                    f"Open Nexus position already exists for {req.symbol} {req.side.upper()} "
                    f"(max {MAX_PER_DIRECTION} per direction)"
                ),
            )

        if not req.symbol or not str(req.symbol).strip():
            return OrderResponseModel(symbol=req.symbol, side=req.side.upper(), status="INVALID_SYMBOL", error="Missing symbol")
        if float(req.size or 0) <= 0:
            return OrderResponseModel(symbol=req.symbol, side=req.side.upper(), status="INVALID_SIZE", error="Size must be > 0")
        side_u = req.side.upper().strip()
        if side_u not in ("BUY", "SELL"):
            return OrderResponseModel(
                symbol=req.symbol,
                side=req.side.upper(),
                status="INVALID_SIDE",
                error=f"Invalid side: {req.side!r}",
            )
        order_side = OrderSide.BUY if side_u == "BUY" else OrderSide.SELL
        try:
            order_type = OrderType(req.order_type.upper()) if req.order_type else OrderType.MARKET
        except Exception:
            return OrderResponseModel(symbol=req.symbol, side=req.side.upper(), status="INVALID_ORDER_TYPE", error=f"Invalid order_type: {req.order_type!r}")

        # R-02: min R:R gate — INSIDE the executor, before MT5 send.
        # Historical bug: trades executed at R:R 1.2 and 0.0 despite 1.5 setting.
        _entry_for_rr = req.price or (
            req.ask if order_side == OrderSide.BUY and req.ask > 0 else
            (req.bid if req.bid > 0 else 0.0)
        )
        _rr = check_min_rr(_entry_for_rr, req.sl, req.tp, req.side,
                           min_rr=float(os.getenv("NEXUS_MIN_RR", "1.5")))
        if not _rr["ok"]:
            log.warning(
                "executor.min_rr_rejected",
                symbol=req.symbol, side=req.side,
                entry=_entry_for_rr, sl=req.sl, tp=req.tp,
                rr=_rr["rr"], reason=_rr["reason"],
            )
            return OrderResponseModel(
                symbol=req.symbol,
                side=req.side.upper(),
                status="MIN_RR_REJECTED",
                error=_rr["reason"],
            )

        risk_ok, risk_reason, risk_approved_size = await _risk_approve_order(req)
        if not risk_ok:
            log.warning("executor.rest.risk_rejected", symbol=req.symbol, side=req.side, reason=risk_reason)
            return OrderResponseModel(
                symbol=req.symbol,
                side=req.side.upper(),
                status="RISK_REJECTED",
                error=risk_reason,
            )

        effective_size = float(req.size)
        if risk_approved_size is not None and risk_approved_size > 0:
            effective_size = min(effective_size, float(risk_approved_size))

        order = OrderRequest(
            symbol=req.symbol,
            side=order_side,
            order_type=order_type,
            size=await _clamp_lot_size(effective_size, req.symbol),
            price=req.price,
            sl=req.sl,
            tp=req.tp,
            slippage=req.slippage,
            comment=normalize_nexus_comment(req.comment, strategy="executor"),
        )

        routing_info: dict[str, Any] = {}
        if req.use_smart_routing and req.bid > 0 and req.ask > 0:
            decision = smart_router.route_order(
                order,
                bid=req.bid,
                ask=req.ask,
                current_spread=req.current_spread,
            )
            order.order_type = decision.order_type
            if decision.adjusted:
                order.price = decision.price
            routing_info = {
                "order_type": decision.order_type.value,
                "price": decision.price,
                "reason": decision.reason,
                "liquidity_ok": decision.liquidity_ok,
                "adjusted": decision.adjusted,
            }

        broker = await _get_broker()
        result = await broker.send_order(order)

        if result.is_success():
            await _mark_order_executed(req.symbol, req.side)
            await _store_trade_meta(result.order_id, {
                "strategy": req.strategy or _strategy_from_comment(order.comment),
                "conviction": req.conviction,
                "session": req.session,
                "atr": req.atr,
                "regime": req.regime,
                "entry": result.fill_price,
                "sl": req.sl,
                "tp": req.tp,
                "size": result.size,
                "rr_planned": _planned_rr(result.fill_price, req.sl, req.tp),
                "comment": order.comment,
            })
            await _save_entry_ctx(result.order_id, req.symbol, req.side, result.fill_price, req.sl, req.tp)
            await _enforce_signal_protection(broker, result, req.symbol, req.side, req.sl, req.tp)
            order_event = OrderEvent(
                source=SERVICE_NAME,
                order_id=result.order_id,
                symbol=result.symbol,
                side=result.side,
                order_type=result.order_type,
                price=result.fill_price,
                size=result.size,
                status=result.status.value,
            )
            await redis.publish_event(RedisStream.ORDER_STREAM, order_event)

        return OrderResponseModel(
            order_id=result.order_id,
            symbol=result.symbol,
            side=result.side,
            order_type=result.order_type,
            requested_price=result.requested_price,
            fill_price=result.fill_price,
            size=result.size,
            sl=result.sl,
            tp=result.tp,
            status=result.status.value,
            error=result.error,
            broker=result.broker,
            routing=routing_info,
        )
    except Exception as exc:
        log.exception("executor.send_order.error")
        raise HTTPException(status_code=500, detail=str(exc))


@app.delete("/api/executor/position/{position_id}")
async def close_position(position_id: str, size: float | None = None, _: None = Depends(_verify_internal_request)):
    try:
        allowed, reason = _paper_demo_order_allowed()
        if not allowed:
            log.warning("executor.rest.close_blocked", position_id=position_id, reason=reason)
            raise HTTPException(status_code=403, detail=reason)
        kill_switch, _raw_kill = await read_kill_switch(redis)
        if kill_switch:
            # Emergency halt blocks risk-increasing actions, but closing a
            # Nexus-owned position is risk-reducing and must remain possible.
            log.warning("executor.rest.close_during_kill_switch", position_id=position_id)
        if not await _is_nexus_owned_position(position_id):
            log.warning("executor.rest.close_ownership_blocked", position_id=position_id)
            raise HTTPException(status_code=403, detail="Position is not Nexus-owned")
        broker = await _get_broker()
        result = await broker.close_position(position_id, size=size)

        if result.is_success():
            raw = result.raw_response or {}
            entry_price = float(raw.get("entry_price", result.requested_price) or 0)
            pnl_usd = float(raw.get("pnl_usd", 0) or 0)
            position_side = raw.get("position_side", result.side)
            opened_at = raw.get("opened_at", "")
            # D-01: prefer the broker's real deal numbers over the snapshot.
            real = await _real_close_data(str(raw.get("ticket", position_id)))
            commission = swap = 0.0
            volume = float(result.size or 0)
            deal_ticket = position_id_int = 0
            magic = 0
            deal_comment = "nexus_close"
            if real:
                if abs(pnl_usd - float(real["pnl_usd"])) > 0.01:
                    log.warning(
                        "executor.close_position.pnl_snapshot_mismatch",
                        position_id=position_id,
                        snapshot=round(pnl_usd, 2),
                        mt5_deal=round(float(real["pnl_usd"]), 2),
                    )
                pnl_usd = float(real["pnl_usd"])
                commission = float(real["commission"])
                swap = float(real["swap"])
                volume = float(real["volume"]) or volume
                deal_ticket = int(real["deal_ticket"])
                position_id_int = int(real["position_id"])
                magic = int(real["magic"])
                deal_comment = str(real["comment"]) or deal_comment
                opened_at = str(real["opened_at"]) or opened_at
                entry_price = float(real["entry_price"]) or entry_price
                if float(real["exit_price"]) > 0:
                    result.fill_price = float(real["exit_price"])
            else:
                log.warning(
                    "executor.close_position.no_deal_history",
                    position_id=position_id,
                    detail="persisted pnl is the pre-close position snapshot",
                )

            sym_upper = result.symbol.upper()
            # D-04: ONE pip definition system-wide — shared.asset_specs
            # (config/assets.yaml: XAUUSD pip_size=0.01). The old local
            # pip_mult dict (XAU→10) was a SECOND definition and produced
            # pips 10× larger than every other view.
            pnl_pips = 0.0
            if entry_price > 0 and result.fill_price > 0:
                diff = result.fill_price - entry_price
                if position_side == "SELL":
                    diff = -diff
                pnl_pips = round(price_to_pips(result.symbol, diff), 1)

            meta = await _load_trade_meta(str(raw.get("ticket", position_id)))
            close_event = TradeCloseEvent(
                source=SERVICE_NAME,
                trade_id=result.order_id,
                symbol=result.symbol,
                side=position_side,
                entry_price=entry_price,
                exit_price=result.fill_price,
                pnl_pips=pnl_pips,
                pnl_usd=pnl_usd,
                rr_ratio=float(meta.get("rr_planned", 0) or 0),
                reason="manual_close",
                opened_at=opened_at,
                session=str(meta.get("session", "") or ""),
                conviction=float(meta.get("conviction", 0) or 0),
                size=result.size,
                atr=float(meta.get("atr", 0) or 0),
                regime=str(meta.get("regime", "") or ""),
                volume=volume,
                commission=commission,
                swap=swap,
                deal_ticket=deal_ticket,
                position_id=position_id_int,
                magic=magic,
                comment=deal_comment,
                data={
                    "source": str(meta.get("comment", "") or ""),
                    "strategy": str(meta.get("strategy", "") or ""),
                },
            )
            publish_result = await _publish_trade_close_event(
                close_event, source_path="rest_close_position"
            )
            # Suppress monitor duplicate only after a real publish. On pending
            # outbox, keeping the id "unseen" lets drain retry instead of
            # treating the file as an already-emitted duplicate and deleting it.
            if publish_result.get("published") and not publish_result.get("pending"):
                _remember_trade_close_emit(publish_result.get("close_id", ""))
            tracked_key = str(raw.get("ticket", position_id))
            _tracked_positions.pop(tracked_key, None)
            _tracked_positions.pop(str(position_id), None)

            response = {
                "order_id": result.order_id,
                "status": result.status.value,
                "fill_price": result.fill_price,
                "error": result.error,
                "close_id": publish_result.get("close_id", ""),
                "trade_close_published": bool(publish_result.get("published")),
                "trade_close_publish_pending": bool(publish_result.get("pending")),
            }
            if publish_result.get("pending"):
                response["warning"] = "broker_close_committed_but_trade_close_publish_pending"
            return response

        return {
            "order_id": result.order_id,
            "status": result.status.value,
            "fill_price": result.fill_price,
            "error": result.error,
            "trade_close_published": False,
            "trade_close_publish_pending": False,
        }
    except Exception as exc:
        log.exception("executor.close_position.error")
        raise HTTPException(status_code=500, detail=str(exc))


@app.put("/api/executor/position/{position_id}")
async def modify_position(position_id: str, req: ModifyPositionRequest, _: None = Depends(_verify_internal_request)):
    try:
        allowed, reason = _paper_demo_order_allowed()
        if not allowed:
            log.warning("executor.rest.modify_blocked", position_id=position_id, reason=reason)
            raise HTTPException(status_code=403, detail=reason)
        kill_switch, _raw_kill = await read_kill_switch(redis)
        if kill_switch:
            if not await _is_risk_reducing_modify(position_id, req):
                log.warning("executor.rest.modify_blocked_kill_switch_non_risk_reducing", position_id=position_id)
                raise HTTPException(status_code=403, detail="Kill switch active: only risk-reducing SL tightening is allowed")
            log.warning("executor.rest.modify_during_kill_switch_risk_reducing", position_id=position_id)
        if not await _is_nexus_owned_position(position_id):
            log.warning("executor.rest.modify_ownership_blocked", position_id=position_id)
            raise HTTPException(status_code=403, detail="Position is not Nexus-owned")
        broker = await _get_broker()
        result = await broker.modify_order(position_id, sl=req.sl, tp=req.tp)
        return {
            "order_id": result.order_id,
            "status": result.status.value,
            "sl": result.sl,
            "tp": result.tp,
            "error": result.error,
        }
    except Exception as exc:
        log.exception("executor.modify_position.error")
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/executor/positions")
async def get_positions(nexus_only: bool = False):
    try:
        broker = await _get_broker()
        positions = await broker.get_positions()
        nexus_pos, external_pos = partition_positions(positions)
        account = await broker.get_account_info()
        visible = nexus_pos if nexus_only else positions
        return {
            "positions": visible,
            "nexus_positions": nexus_pos,
            "external_positions": external_pos,
            "count": len(visible),
            "nexus_count": len(nexus_pos),
            "external_count": len(external_pos),
            "total_count": len(positions),
            "account": {
                "balance": account.balance,
                "equity": account.equity,
                "margin": account.margin,
                "free_margin": account.free_margin,
                "currency": account.currency,
                "broker": account.broker,
            },
        }
    except Exception as exc:
        log.exception("executor.get_positions.error")
        raise HTTPException(status_code=500, detail=str(exc))
