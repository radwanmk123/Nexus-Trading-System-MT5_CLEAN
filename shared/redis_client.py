"""
Nexus Trader — async Redis client.

Thin wrapper around ``redis.asyncio`` providing:
  * connection pooling
  * Redis-Stream publish / consume helpers
  * cache get / set with TTL
  * health-check
  * structured logging via structlog
"""
from __future__ import annotations

import asyncio
import json
import os
import time
from dataclasses import dataclass, field
from typing import Any, AsyncIterator

import redis.asyncio as aioredis
import structlog

from .constants import REDIS_KEY_PREFIX, STREAM_MAX_LEN, RedisStream
from .events import Event, parse_event

logger = structlog.get_logger(__name__)


@dataclass
class StreamMessage:
    event: Event
    msg_id: str
    stream: str
    group: str
    consumer: str
    fields: dict[str, Any] = field(default_factory=dict)
    _acked: bool = False
    _redis: Any = None

    async def ack(self) -> None:
        if self._acked or self._redis is None:
            return
        await self._redis.xack(self.stream, self.group, self.msg_id)
        self._acked = True


class RedisClient:
    """Async Redis client with stream and cache helpers."""

    def __init__(
        self,
        url: str | None = None,
        *,
        max_connections: int = 20,
        decode_responses: bool = True,
    ) -> None:
        # Use 127.0.0.1 (not "localhost") by default: on Windows "localhost"
        # resolves to IPv6 ::1 first, and if Redis only listens on IPv4 each new
        # connection eats a ~2s timeout before falling back. Forcing IPv4 avoids
        # that penalty entirely.
        self._url = url or os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
        self._max_connections = max_connections
        self._decode_responses = decode_responses
        self._pool: aioredis.ConnectionPool | None = None
        self._redis: aioredis.Redis | None = None

    # ── Lifecycle ────────────────────────────────────────────────────────

    async def connect(self) -> None:
        if self._redis is not None:
            return
        self._pool = aioredis.ConnectionPool.from_url(
            self._url,
            max_connections=self._max_connections,
            decode_responses=self._decode_responses,
            # I-022: بدون هذه المهل، أي تعليق في Redis (مثلًا عند إيقاف الخدمة
            # أو نصف اتصال ميت) يجمد await الأب للأبد — التعليق ليس استثناءً،
            # فلا يلتقطه except وتظل الحلقة (مثل ناشر OHLCV) عالقة صامتة.
            socket_connect_timeout=5.0,
            socket_timeout=30.0,  # fixed-patch-2026-11-24
            health_check_interval=30,
        )
        self._redis = aioredis.Redis(connection_pool=self._pool)
        await logger.ainfo("redis.connected", url=self._url)

    async def disconnect(self) -> None:
        if self._redis is not None:
            await self._redis.aclose()
            self._redis = None
        if self._pool is not None:
            await self._pool.disconnect()
            self._pool = None
        await logger.ainfo("redis.disconnected")

    @property
    def r(self) -> aioredis.Redis:
        if self._redis is None:
            raise RuntimeError("RedisClient is not connected — call connect() first")
        return self._redis

    # ── Health ───────────────────────────────────────────────────────────

    async def health_check(self) -> bool:
        try:
            return await self.r.ping()
        except Exception:
            await logger.awarning("redis.health_check_failed")
            return False

    # ── Stream Publish ───────────────────────────────────────────────────

    async def publish_event(
        self,
        stream: str | RedisStream,
        event: Event,
        *,
        maxlen: int = STREAM_MAX_LEN,
    ) -> str:
        """Publish an event to a Redis Stream. Returns the stream entry ID."""
        payload = event.to_stream_dict()
        entry_id: str = await self.r.xadd(
            str(stream),
            payload,
            maxlen=maxlen,
            approximate=True,
        )
        await logger.adebug(
            "redis.stream.published",
            stream=str(stream),
            event_type=event.event_type,
            entry_id=entry_id,
        )
        return entry_id

    # ── Stream Consume ───────────────────────────────────────────────────

    async def ensure_consumer_group(
        self,
        stream: str | RedisStream,
        group: str,
    ) -> None:
        try:
            await self.r.xgroup_create(
                str(stream), group, id="0", mkstream=True,
            )
        except aioredis.ResponseError as exc:
            if "BUSYGROUP" not in str(exc):
                raise

    async def subscribe_stream(
        self,
        stream: str | RedisStream,
        group: str,
        consumer: str,
        *,
        count: int = 10,
        block_ms: int = 2000,
        reclaim_min_idle_ms: int = 0,
        reclaim_interval_sec: float = 30.0,
    ) -> AsyncIterator[Event]:
        """Yield parsed Events from a consumer-group read loop (legacy auto-ack).

        ``reclaim_min_idle_ms`` يُفعّل ``XAUTOCLAIM`` لرسائل قرأها مستهلك مات
        قبل أن يُقرّها. الافتراضي ``0`` = معطّل (السلوك القديم حرفياً)؛ الخدمات
        التي تختار تفعيله يجب أن تكون إعادة معالجة الرسالة عندها آمنة.

        2026-12-10: ``nexus-agents`` كان يستخدم الاسم العشوائي
        ``agent-worker-<6 hex>`` في كل إعادة تشغيل ولا يستعيد أبداً، فتراكم
        **124 مستهلكاً و120 رسالة معلقة** في ``nexus-agents-cg`` — أي أن
        إشارات وصلت أثناء إعادة التشغيل ضاعت بصمت.
        """
        async for msg in self.consume_stream(
            stream,
            group,
            consumer,
            count=count,
            block_ms=block_ms,
            auto_ack=True,
            ack_on_parse_error=True,
            reclaim_min_idle_ms=reclaim_min_idle_ms,
            reclaim_interval_sec=reclaim_interval_sec,
        ):
            yield msg.event

    async def consume_stream(
        self,
        stream: str | RedisStream,
        group: str,
        consumer: str,
        *,
        count: int = 10,
        block_ms: int = 2000,
        auto_ack: bool = False,
        ack_on_parse_error: bool = True,
        reclaim_min_idle_ms: int = 0,
        reclaim_interval_sec: float = 30.0,
        reclaim_count: int | None = None,
    ) -> AsyncIterator[StreamMessage]:
        """Yield StreamMessage from a consumer-group read loop.

        Backward-compatible companion to subscribe_stream():
        - subscribe_stream() keeps legacy auto-ack behavior.
        - consume_stream() allows explicit msg.ack() for at-least-once handling.
        """
        stream_key = str(stream)
        await self.ensure_consumer_group(stream_key, group)

        reclaim_enabled = int(reclaim_min_idle_ms) > 0
        next_reclaim_at = 0.0  # monotonic; first eligible pass reclaims immediately
        effective_reclaim_count = count if reclaim_count is None else max(1, int(reclaim_count))
        reclaim_interval = max(0.0, float(reclaim_interval_sec))

        while True:
            try:
                entries = []
                if reclaim_enabled:
                    now = time.monotonic()
                    if now >= next_reclaim_at:
                        next_reclaim_at = now + reclaim_interval
                        try:
                            claimed = await self.r.xautoclaim(
                                stream_key,
                                group,
                                consumer,
                                min_idle_time=int(reclaim_min_idle_ms),
                                start_id="0-0",
                                count=effective_reclaim_count,
                            )
                            claimed_msgs = claimed[1] if isinstance(claimed, (list, tuple)) and len(claimed) > 1 else []
                            if claimed_msgs:
                                entries = [(stream_key, claimed_msgs)]
                        except asyncio.CancelledError:
                            raise
                        except Exception:
                            await logger.awarning(
                                "redis.stream.reclaim_error",
                                stream=stream_key,
                                group=group,
                                consumer=consumer,
                            )

                if not entries:
                    entries = await self.r.xreadgroup(
                        groupname=group,
                        consumername=consumer,
                        streams={stream_key: ">"},
                        count=count,
                        block=block_ms,
                    )
                    if not entries:
                        continue
                for _stream_name, messages in entries:
                    for msg_id, fields in messages:
                        message: StreamMessage | None = None
                        try:
                            event = parse_event(fields)
                            message = StreamMessage(
                                event=event,
                                msg_id=msg_id,
                                stream=stream_key,
                                group=group,
                                consumer=consumer,
                                fields=fields,
                                _redis=self.r,
                            )
                            yield message
                            if auto_ack:
                                await message.ack()
                        except asyncio.CancelledError:
                            raise
                        except Exception as exc:
                            is_parse_error = message is None
                            await logger.awarning(
                                "redis.stream.parse_error" if is_parse_error else "redis.stream.handler_error",
                                stream=stream_key,
                                msg_id=msg_id,
                                error=str(exc),
                            )
                            if is_parse_error and ack_on_parse_error:
                                try:
                                    await self.r.xack(stream_key, group, msg_id)
                                except Exception:
                                    await logger.awarning(
                                        "redis.stream.ack_failed",
                                        stream=stream_key,
                                        msg_id=msg_id,
                                    )
                            elif (not is_parse_error) and auto_ack:
                                # Preserve legacy subscribe_stream behavior: avoid crashing loop
                                # and ack to prevent poison-message infinite redelivery.
                                try:
                                    await self.r.xack(stream_key, group, msg_id)
                                except Exception:
                                    await logger.awarning(
                                        "redis.stream.ack_failed",
                                        stream=stream_key,
                                        msg_id=msg_id,
                                    )
                            # Manual mode + handler error: no ack (at-least-once). Continue loop.
                        finally:
                            # No implicit ack for manual mode; caller controls ack.
                            pass
            except asyncio.CancelledError:
                raise
            except Exception:
                await logger.aexception("redis.stream.read_error", stream=stream_key)
                await asyncio.sleep(1)

    # ── Cache ────────────────────────────────────────────────────────────

    async def cache_set(
        self,
        key: str,
        value: Any,
        *,
        ttl_sec: int = 60,
        prefix: bool = True,
    ) -> None:
        full_key = f"{REDIS_KEY_PREFIX}{key}" if prefix else key
        serialised = json.dumps(value, default=str)
        await self.r.set(full_key, serialised, ex=ttl_sec)

    async def cache_get(
        self,
        key: str,
        *,
        prefix: bool = True,
    ) -> Any | None:
        full_key = f"{REDIS_KEY_PREFIX}{key}" if prefix else key
        raw = await self.r.get(full_key)
        if raw is None:
            return None
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return raw

    async def cache_delete(self, key: str, *, prefix: bool = True) -> None:
        full_key = f"{REDIS_KEY_PREFIX}{key}" if prefix else key
        await self.r.delete(full_key)

    # ── Pub/Sub (simple channel-based) ───────────────────────────────────

    async def publish_channel(self, channel: str, data: dict[str, Any]) -> None:
        await self.r.publish(channel, json.dumps(data, default=str))

    async def subscribe_channel(
        self, *channels: str
    ) -> AsyncIterator[dict[str, Any]]:
        pubsub = self.r.pubsub()
        await pubsub.subscribe(*channels)
        try:
            async for msg in pubsub.listen():
                if msg["type"] == "message":
                    try:
                        yield json.loads(msg["data"])
                    except json.JSONDecodeError:
                        yield {"raw": msg["data"]}
        finally:
            await pubsub.unsubscribe(*channels)
            await pubsub.aclose()
