from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from typing import Any, Literal

from shared.redis_client import RedisClient, StreamMessage

FailureOutcome = Literal["disabled", "retry_pending", "acked_dlq"]


@dataclass(frozen=True)
class StreamRetryPolicy:
    enabled: bool = False
    max_attempts: int = 5
    retry_ttl_sec: int = 7 * 24 * 3600
    dlq_maxlen: int = 10_000
    dlq_stream_suffix: str = ":dlq"

    @classmethod
    def from_env(cls, prefix: str = "NEXUS_STREAM_DLQ") -> "StreamRetryPolicy":
        def _b(name: str, default: str) -> bool:
            return os.getenv(name, default).lower() == "true"
        return cls(
            enabled=_b(f"{prefix}_ENABLED", "false"),
            max_attempts=max(1, int(os.getenv(f"{prefix}_MAX_ATTEMPTS", "5"))),
            retry_ttl_sec=max(60, int(os.getenv(f"{prefix}_RETRY_TTL_SEC", str(7 * 24 * 3600)))),
            dlq_maxlen=max(100, int(os.getenv(f"{prefix}_MAXLEN", "10000"))),
            dlq_stream_suffix=os.getenv(f"{prefix}_STREAM_SUFFIX", ":dlq"),
        )

    def dlq_stream(self, stream: str) -> str:
        return f"{stream}{self.dlq_stream_suffix}"

    def retry_key(self, group: str, msg_id: str) -> str:
        return f"nexus:stream_retry:{group}:{msg_id}"


async def handle_stream_message_failure(
    redis: RedisClient,
    *,
    msg: StreamMessage,
    policy: StreamRetryPolicy,
    error: BaseException,
    service: str,
    logger: Any = None,
) -> FailureOutcome:
    """Opt-in DLQ/retry. Disabled => no side effects; caller keeps legacy ack."""
    if not policy.enabled:
        return "disabled"

    log = logger
    retry_key = policy.retry_key(msg.group, msg.msg_id)
    try:
        attempts = int(await redis.r.incr(retry_key))
        await redis.r.expire(retry_key, policy.retry_ttl_sec)
    except Exception:
        if log:
            log.warning("stream_retry.counter_failed", service=service, stream=msg.stream, group=msg.group, msg_id=msg.msg_id)
        return "disabled"

    if attempts < policy.max_attempts:
        if log:
            log.warning(
                "stream_retry.retry_pending", service=service, stream=msg.stream, group=msg.group,
                msg_id=msg.msg_id, attempts=attempts, max_attempts=policy.max_attempts, error=str(error),
            )
        return "retry_pending"  # no ack -> stays in PEL for reclaim

    dlq_stream = policy.dlq_stream(msg.stream)
    payload = {
        "original_stream": msg.stream,
        "group": msg.group,
        "consumer": msg.consumer,
        "msg_id": msg.msg_id,
        "attempts": str(attempts),
        "max_attempts": str(policy.max_attempts),
        "service": service,
        "error_type": type(error).__name__,
        "error": str(error)[:1000],
        "failed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "fields_json": json.dumps(getattr(msg, "fields", {}), default=str, ensure_ascii=False),
    }
    try:
        await redis.r.xadd(dlq_stream, payload, maxlen=policy.dlq_maxlen, approximate=True)
    except Exception:
        if log:
            log.error("stream_retry.dlq_publish_failed", service=service, stream=msg.stream, msg_id=msg.msg_id, exc_info=True)
        return "disabled"  # do NOT ack: DLQ not persisted

    try:
        await msg.ack()
    except Exception:
        if log:
            log.warning("stream_retry.dlq_ack_failed", service=service, stream=msg.stream, msg_id=msg.msg_id)
    try:
        await redis.r.delete(retry_key)
    except Exception:
        pass
    if log:
        log.error(
            "stream_retry.dead_lettered", service=service, stream=msg.stream, dlq_stream=dlq_stream,
            group=msg.group, msg_id=msg.msg_id, attempts=attempts, error=str(error),
        )
    return "acked_dlq"
