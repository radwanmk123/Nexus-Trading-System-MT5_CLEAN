"""Shared regime guard — one place that decides whether an HMM may override the
rule-based regime, and one place that normalises ``bb_bandwidth``.

Why this module exists
----------------------
The deployed HMM returns an exactly one-hot posterior on every input
(`RANGING = 1.0`, everything else `0.0`). Two independent publishers used a bare
confidence threshold and therefore replaced a correct rule-based regime with
`RANGING` forever:

  * ``services/nexus_agents/agents/regime_analyst.py`` — agent-internal regime
    (used by the arbitrator, the mean-reversion policy and the debaters);
  * ``services/nexus_ml/traders_api._publish_regime`` — the writer of
    ``nexus:regime:current``, which the dashboard, the executor and the ML
    quality gate read.

Keeping the rule in two places is what produced the divergence, so the rule
lives here and both import it.
"""
from __future__ import annotations

import os
from typing import Any

# A confidence below this is simply not evidence.
MIN_CONFIDENCE = float(os.getenv("NEXUS_HMM_OVERRIDE_CONF", "0.7"))
# A saturated posterior carries no information: a model that always answers
# 1.0 cannot distinguish "confident" from "degenerate".
MAX_CONFIDENCE = float(os.getenv("NEXUS_HMM_MAX_CONFIDENCE", "0.999"))
# The top-1 must beat the runner-up by this much.
MIN_MARGIN = float(os.getenv("NEXUS_HMM_MIN_MARGIN", "0.25"))
# ...and the same label must be returned this many consecutive times.
CONFIRM_UPDATES = max(1, int(os.getenv("NEXUS_HMM_CONFIRM_UPDATES", "2")))

_LABEL_STATE: dict[str, dict[str, Any]] = {}


def hmm_override_allowed(
    regime: str,
    confidence: float,
    probs: dict[str, float] | None,
    *,
    min_confidence: float = MIN_CONFIDENCE,
    max_confidence: float = MAX_CONFIDENCE,
    min_margin: float = MIN_MARGIN,
) -> tuple[bool, str]:
    """Return ``(allowed, reason)`` for letting the HMM replace the rule regime."""
    label = str(regime or "").strip().upper()
    if not label or label == "UNKNOWN":
        return False, "no_label"
    c = float(confidence or 0.0)
    if c < min_confidence:
        return False, f"low_confidence:{c:.3f}"
    if c >= max_confidence:
        return False, f"saturated_posterior:{c:.3f}"
    values = sorted((float(v) for v in (probs or {}).values()), reverse=True)
    if len(values) < 2:
        return False, "insufficient_posterior"
    margin = values[0] - values[1]
    if margin < min_margin:
        return False, f"ambiguous_posterior:margin={margin:.3f}"
    return True, "ok"


def note_hmm_label(
    symbol: str,
    label: str,
    *,
    required: int = CONFIRM_UPDATES,
) -> tuple[bool, int]:
    """Track consecutive identical HMM labels; an override needs ``required``."""
    state = _LABEL_STATE.get(symbol) or {"label": None, "count": 0}
    if state["label"] == label:
        state["count"] += 1
    else:
        state = {"label": label, "count": 1}
    _LABEL_STATE[symbol] = state
    return state["count"] >= required, int(state["count"])


def combine_regime(
    rule_regime: str,
    hmm_regime: str,
    confidence: float,
    probs: dict[str, float] | None,
    *,
    mapped: str | None = None,
    confirmed: bool = True,
) -> dict[str, Any]:
    """Resolve the effective regime.

    Returns ``{regime, source, hmm_override}``. ``source`` is ``"hmm"`` only when
    the posterior passed every guard **and** the label was confirmed; otherwise
    the rule result is kept with the blocking reason attached for audit.
    """
    rule = str(rule_regime or "UNKNOWN")
    label = str(hmm_regime or "").strip().upper()
    allowed, reason = hmm_override_allowed(label, confidence, probs)
    target = (mapped or label or rule).upper()
    info: dict[str, Any] = {
        "allowed": allowed,
        "reason": reason,
        "confirmed": bool(confirmed),
        "rule_regime": rule,
        "applied": False,
    }
    if allowed and confirmed and target and target != rule.upper():
        info["applied"] = True
        return {"regime": target, "source": "hmm", "hmm_override": info}
    return {"regime": rule, "source": "rule_based", "hmm_override": info}


def normalise_bb_bandwidth(features: dict[str, Any], raw: float) -> float:
    """Return ``bb_bandwidth`` as a ratio ``(upper-lower)/mid``.

    The features pipeline emits a percentage (3.22 = 3.22 %), while the regime
    thresholds are ratios (0.015 / 0.04). Recompute from the bands when they are
    present (unit-independent), otherwise fall back to a magnitude heuristic.
    """
    try:
        upper = float(features.get("bb_upper", 0) or 0)
        lower = float(features.get("bb_lower", 0) or 0)
        mid = float(features.get("bb_mid", features.get("bb_middle", 0)) or 0)
    except (TypeError, ValueError):
        upper = lower = mid = 0.0
    if upper > 0 and lower > 0 and mid > 0 and upper > lower:
        return (upper - lower) / mid
    value = float(raw or 0.0)
    if value > 1.0:          # a ratio above 100 % is impossible for M5 gold
        return value / 100.0
    return value
