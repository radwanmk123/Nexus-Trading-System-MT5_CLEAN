"""Shared kill-switch schema helpers (P0-C).

Canonical Redis key (via RedisClient prefix): system:kill_switch
Supported stored values (backward-compatible):
- True / False
- dict payloads, e.g. {"active": true, "reason": "..."}
- missing/None => inactive
"""

from __future__ import annotations

from typing import Any

KILL_SWITCH_KEY = "system:kill_switch"


def is_kill_switch_active(value: Any) -> bool:
    """Return whether kill-switch is active for bool/dict/other payloads."""
    if isinstance(value, dict):
        # Preserve existing API-reader semantics: missing "active" defaults to True.
        return bool(value.get("active", True))
    return bool(value)


def kill_switch_reason(value: Any, default: str = "active") -> str:
    """Extract reason from dict payloads; fallback for bool/unknown."""
    if isinstance(value, dict):
        reason = value.get("reason")
        if isinstance(reason, str) and reason.strip():
            return reason
    return default


async def read_kill_switch(redis_client: Any) -> tuple[bool, Any]:
    """Read and normalize kill-switch state. Returns (is_active, raw_value)."""
    raw = await redis_client.cache_get(KILL_SWITCH_KEY)
    return is_kill_switch_active(raw), raw


async def set_kill_switch(redis_client: Any, *, reason: str | None = None, ttl_sec: int = 86400, source: str = "manual") -> dict[str, Any]:
    """Set active kill-switch with canonical dict payload (backward-compatible readers)."""
    payload: dict[str, Any] = {"active": True, "source": source}
    if reason:
        payload["reason"] = reason
    await redis_client.cache_set(KILL_SWITCH_KEY, payload, ttl_sec=ttl_sec)
    return payload


async def clear_kill_switch(redis_client: Any) -> None:
    await redis_client.cache_delete(KILL_SWITCH_KEY)
