"""
A11 — El Director: Session Governor agent.

Determines the current trading session and sets session-specific parameters:
  - Active agents for the session
  - Eligible currency pairs
  - Max trades allowed
  - Volatility mode and size multiplier
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import structlog
import yaml

from shared.redis_client import RedisClient
from shared.sessions import detect_session_now, is_session_tradeable, session_to_key

from ..state import AgentState
from .base_agent import BaseAgent

logger = structlog.get_logger(__name__)

SESSIONS_PATH = Path(__file__).resolve().parents[3] / "config" / "sessions.yaml"


def _load_sessions_config() -> dict[str, Any]:
    if SESSIONS_PATH.exists():
        with open(SESSIONS_PATH) as f:
            return yaml.safe_load(f)
    return {}


_SESSIONS_CONFIG = _load_sessions_config()

SESSION_MAPPING: dict[str, str] = {
    "sydney": "SYDNEY",
    "tokyo": "TOKYO",
    "london": "LONDON",
    "new_york": "NEW_YORK",
    "london_ny_overlap": "OVERLAP",
    "off_hours": "OFF_HOURS",
}


class SessionGovernorAgent(BaseAgent):
    def __init__(self, *, redis_client: RedisClient | None = None) -> None:
        super().__init__("A11", "Session Governor", redis_client=redis_client)

    async def invoke(self, state: AgentState) -> AgentState:
        now = datetime.now(timezone.utc)
        current_hour = now.hour

        active_session = self._determine_session(current_hour, now.weekday())
        # P0-1: shared.sessions is the single source of truth. The governor used
        # to keep its own table and to defer to the canonical detector only when
        # that value was NOT OFF_HOURS — so at 21:00–22:00 UTC it reported
        # SYDNEY while nexus-risk returned OFF_HOURS and rejected every order
        # after the decision had already been taken.
        canonical = detect_session_now()
        if canonical.value != active_session:
            logger.info(
                "session.governor_aligned_to_canonical",
                governor_session=active_session,
                canonical=canonical.value,
                utc_hour=current_hour,
            )
        active_session = canonical.value
        session_config = self._get_session_config(active_session)
        session_tradeable = is_session_tradeable(canonical)

        symbol = state["symbol"]
        eligible_pairs = session_config.get("pairs", [])
        normalized_symbol = symbol.replace("/", "")
        normalized_pairs = [p.replace("/", "") for p in eligible_pairs]

        is_eligible = (
            not eligible_pairs
            or normalized_symbol in normalized_pairs
            or symbol in eligible_pairs
        )

        max_trades = session_config.get("max_trades", 0)
        size_multiplier = session_config.get("size_multiplier", 1.0)
        min_conviction = session_config.get("min_conviction", 70)
        mode = session_config.get("mode", "normal")

        special_rules = _SESSIONS_CONFIG.get("special_rules", {})
        friday_rules = special_rules.get("friday_wind_down", {})
        sunday_rules = special_rules.get("sunday_open", {})

        is_friday_wind_down = False
        if now.weekday() == 4:
            cutoff = friday_rules.get("no_new_positions_after", "18:00")
            cutoff_hour = int(cutoff.split(":")[0])
            if current_hour >= cutoff_hour:
                is_friday_wind_down = True
                max_trades = 0
                mode = "wind_down"

        is_sunday_monitor = False
        if now.weekday() == 6:
            monitor_until = sunday_rules.get("monitor_only_until", "23:00")
            monitor_hour = int(monitor_until.split(":")[0])
            if current_hour < monitor_hour:
                is_sunday_monitor = True
                max_trades = 0
                mode = "monitoring_only"

        if not is_eligible:
            # Do NOT rename the session to OFF_HOURS: the session is a fact about
            # the clock, pair eligibility is a separate condition. Overwriting it
            # here made `session:state.name` and `state["session"]` lie, and the
            # two values were then compared against each other elsewhere.
            max_trades = 0
            mode = "pair_not_eligible"

        # P0-1: a session is tradeable only when the shared gate allows it AND
        # this cycle is allowed to open positions (wind-down / monitor / pair).
        tradeable_reason = "ok"
        if not is_eligible:
            tradeable_reason = "pair_not_eligible"
        elif not session_tradeable:
            tradeable_reason = f"session_not_in_allowed_set:{active_session}"
        elif max_trades <= 0:
            tradeable_reason = f"no_capacity:{mode}"

        if tradeable_reason != "ok":
            session_tradeable = False
            # Publishing `max_trades: 5` next to `tradeable: false` is exactly the
            # contradiction that let the governor and nexus-risk disagree. Never
            # expose capacity that the gate has already withdrawn.
            max_trades = 0
            size_multiplier = 0.0

        state["session"] = active_session
        state["session_tradeable"] = session_tradeable

        context_for_llm = (
            f"Current time (UTC): {now.isoformat()}\n"
            f"Day of week: {now.strftime('%A')}\n"
            f"Active session: {active_session}\n"
            f"Session mode: {mode}\n"
            f"Symbol: {symbol}\n"
            f"Symbol eligible: {is_eligible}\n"
            f"Eligible pairs: {json.dumps(eligible_pairs)}\n"
            f"Max trades: {max_trades}\n"
            f"Size multiplier: {size_multiplier}\n"
            f"Min conviction: {min_conviction}\n"
            f"Friday wind-down: {is_friday_wind_down}\n"
            f"Sunday monitor: {is_sunday_monitor}\n"
            f"Confirm the session parameters and provide any session-specific guidance."
        )

        try:
            llm = self._get_llm(fast=True)
            prompt = self._load_prompt("session_governor")
            chain = prompt | llm
            response = await self._invoke_with_budget(chain, {"input": context_for_llm})
            llm_output = response.content if hasattr(response, "content") else str(response)
        except Exception:
            llm_output = f"Session: {active_session}, Mode: {mode}"

        state["messages"].append({
            "agent_id": self.agent_id,
            "agent_name": self.name,
            "type": "session",
            "content": (
                f"Session: {active_session} | Mode: {mode} | Eligible: {is_eligible} "
                f"| Tradeable: {session_tradeable}"
            ),
            "session": active_session,
            "mode": mode,
            "max_trades": max_trades,
            "eligible": is_eligible,
            "tradeable": session_tradeable,
            "timestamp": now.isoformat(),
        })

        if self.redis:
            # Preserve trading mode (PAPER/LIVE/SHADOW/BACKTEST) — do not clobber
            # session:state.mode used by executor/system. Store governor phase separately.
            trading_modes = {"paper", "live", "shadow", "backtest"}
            existing = await self.redis.cache_get("session:state")
            merged = dict(existing) if isinstance(existing, dict) else {}
            existing_mode = merged.get("mode")
            if isinstance(existing_mode, str) and existing_mode.lower() in trading_modes:
                merged["mode"] = existing_mode.lower()
            else:
                # Unknown/legacy governor phase stored as mode — normalize to paper
                merged["mode"] = "paper"
            merged.update({
                "name": active_session,
                "governor_mode": mode,
                "max_trades": max_trades,
                "size_multiplier": size_multiplier,
                "min_conviction": min_conviction,
                "eligible_pairs": eligible_pairs,
                "tradeable": session_tradeable,
                "tradeable_reason": tradeable_reason,
                "friday_wind_down": is_friday_wind_down,
                "sunday_monitor": is_sunday_monitor,
            })
            await self.redis.cache_set("session:state", merged, ttl_sec=3600)

        await self._publish_message(
            f"Session: {active_session} | Mode: {mode} | Tradeable: {session_tradeable}",
            metadata={
                "session": active_session,
                "mode": mode,
                "max_trades": max_trades,
                "eligible": is_eligible,
                "tradeable": session_tradeable,
                "tradeable_reason": tradeable_reason,
            },
            state=state,
        )
        await self._log_reasoning(llm_output, state=state)

        return state

    def _determine_session(self, hour: int, weekday: int) -> str:
        """Deprecated advisory helper — delegates to the canonical detector.

        This method used to carry a second hour table (``hour >= 21 -> SYDNEY``)
        that disagreed with ``shared.sessions`` at 21:00-22:00 UTC and treated
        Saturday morning as a tradeable session. It is no longer the trade
        decision (``invoke()`` calls ``detect_session_now()``), and keeping a
        second table around is how the governor and nexus-risk drifted apart.
        """
        from shared.sessions import detect_session as _canonical_session

        return _canonical_session(hour, weekday).value

    def _get_session_config(self, session: str) -> dict[str, Any]:
        sessions = _SESSIONS_CONFIG.get("sessions", {})

        config_key_map = {
            "SYDNEY": "sydney",
            "TOKYO": "tokyo",
            "LONDON": "london",
            "NEW_YORK": "new_york",
            "OVERLAP": "london_ny_overlap",
            "OFF_HOURS": "off_hours",
        }
        key = config_key_map.get(session, session_to_key(session))
        return sessions.get(key, {
            "pairs": [],
            "max_trades": 0,
            "size_multiplier": 0.0,
            "min_conviction": 100,
            "mode": "off",
        })
