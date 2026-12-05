"""Performance metrics computed from trades that were actually opened in MT5.

These numbers are deliberately source-separated from the in-sample backtest
cache stored inside model pickles.  A trading dashboard must never mix
"what the model saw during training" with "what the account really earned".
"""
from __future__ import annotations

from typing import Any, Iterable

DEFAULT_INITIAL_BALANCE = 100000.0

# Only closed trades tagged as auto-ML belong to the `ml` trader.  Magic is
# shared by the whole stack, so the strategy/comment text is the attribution
# key (see data/trades -> strategy, comment).
_ATTRIBUTION = {
    "ml": ("automl", "nexus:ml"),
    "dl": ("nexus:dl", "dl_trader", "model:dl"),
    "rl": ("nexus:rl", "rl_trader", "model:rl"),
}


def _finite(value: Any, default: float = 0.0) -> float:
    try:
        out = float(value if value is not None else default)
    except (TypeError, ValueError):
        return default
    return out if out == out and abs(out) != float("inf") else default


def matches_model(trade: dict[str, Any], model_type: str) -> bool:
    """True when a real trade was opened by the requested model trader."""
    blob = " ".join(
        str(trade.get(key, "") or "") for key in ("strategy", "comment")
    ).lower()
    for token in _ATTRIBUTION.get(model_type, ()):
        if token in blob:
            return True
    return False


def equity_curve(pnls: Iterable[float], initial_balance: float) -> list[float]:
    """Equity after each closed trade, oldest first."""
    curve = [_finite(initial_balance, DEFAULT_INITIAL_BALANCE)]
    for pnl in pnls:
        curve.append(curve[-1] + _finite(pnl))
    return curve


def max_drawdown_fraction(curve: Iterable[float]) -> float:
    """Peak-to-trough drawdown as a positive fraction (0.01 == 1%)."""
    points = [_finite(x) for x in curve]
    if len(points) < 2:
        return 0.0
    peak = points[0]
    worst = 0.0
    for equity in points:
        if equity > peak:
            peak = equity
        elif peak > 0:
            worst = max(worst, (peak - equity) / peak)
    return worst


def per_trade_returns(curve: Iterable[float]) -> list[float]:
    """Simple return of each closed trade, from the equity before that trade."""
    points = list(curve)
    out: list[float] = []
    for previous, current in zip(points, points[1:]):
        out.append((current - previous) / previous if previous else 0.0)
    return out


def sharpe_sortino(curve: Iterable[float]) -> tuple[float, float]:
    """Per-trade (NOT annualised) Sharpe/Sortino from real closed-trade returns."""
    returns = per_trade_returns(curve)
    if len(returns) < 2:
        return 0.0, 0.0
    mean = sum(returns) / len(returns)
    variance = sum((r - mean) ** 2 for r in returns) / len(returns)
    std = variance ** 0.5
    downside = (sum(min(r, 0.0) ** 2 for r in returns) / len(returns)) ** 0.5
    sharpe = mean / std if std > 0 else 0.0
    sortino = mean / downside if downside > 0 else 0.0
    return _finite(sharpe), _finite(sortino)


def _profit_factor(wins: list[float], losses: list[float], n: int) -> float | None:
    """نسبة الربح إلى الخسارة — أو None عندما تكون غير معرَّفة رياضياً.

    None تعني "لا يمكن الحكم" ولا يجوز عرضها كصفر (صفر = أداء كارثي).
    """
    gross_loss = abs(sum(losses))
    if gross_loss > 0:
        return round(sum(wins) / gross_loss, 4)
    if wins:
        return None          # ربح بلا خسارة => غير معرَّف، لا لانهائي ولا صفر
    return 0.0               # لا صفقات، أو كلها خاسرة بلا أي ربح


def _profit_factor_basis(wins: list[float], losses: list[float], n: int) -> str:
    """سبب القيمة — حتى لا يُقرأ None أو 0.0 خطأً في اللوحة."""
    if n == 0:
        return "no_closed_trades"
    if abs(sum(losses)) > 0:
        return "computed"
    if wins:
        return "undefined_no_losses"
    return "undefined_no_pnl"


def compute_live_metrics(
    all_trades: Iterable[dict[str, Any]],
    model_type: str,
    initial_balance: float = DEFAULT_INITIAL_BALANCE,
    error: str | None = None,
    since: str | None = None,
) -> dict[str, Any]:
    """Build one model's metrics from really executed trades only.

    On a data-source failure the result is explicitly marked `unavailable`
    with zero trades — it never silently falls back to cached backtest values.
    `since` restricts attribution to trades closed after this model's last
    training, so old trades from a previous artifact are not credited to it.
    """
    all_trades = list(all_trades)
    trades = sorted(
        (
            t for t in all_trades
            if matches_model(t, model_type)
            and (not since or str(t.get("closed_at") or "") >= str(since))
        ),
        key=lambda t: str(t.get("closed_at") or ""),
    )
    pnls = [_finite(t.get("pnl_usd")) for t in trades]
    curve = equity_curve(pnls, initial_balance)
    sharpe, sortino = sharpe_sortino(curve)
    drawdown = max_drawdown_fraction(curve)

    # F-profit_factor (2026-12-04): ثلاث سلال، لا اثنتان.
    # القسمة على sum(losses) كانت تنفجر (ZeroDivisionError) كلما كان مجموع
    # "الخسائر" صفراً — أي صفقة بـ pnl_usd = 0 أو NULL (و_finite تحوّل NULL
    # إلى 0.0) كانت تُصنَّف خسارةً بمبلغ صفر، فيسقط /comparison كاملاً بـ500.
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p < 0]
    flat = [p for p in pnls if p == 0]
    win_pips = [
        _finite(t.get("pnl_pips"))
        for t, p in zip(trades, pnls)
        if p > 0
    ]
    loss_pips = [
        _finite(t.get("pnl_pips"))
        for t, p in zip(trades, pnls)
        if p <= 0
    ]
    rrs = [_finite(t.get("rr_ratio")) for t in trades]
    total_pnl = sum(pnls)
    n = len(trades)

    return {
        "model_type": model_type,
        "metrics_source": "unavailable" if error else "live_account",
        "attribution": f"executed trades tagged {model_type}",
        "attribution_tokens": list(_ATTRIBUTION.get(model_type, ())),
        "sharpe_basis": "per_trade_not_annualised",
        "return_basis": "realised_pnl_usd_on_closed_mt5_trades",
        "initial_balance": _finite(initial_balance, DEFAULT_INITIAL_BALANCE),
        "account_trades_total": len(all_trades),
        "total_trades": n,
        "win_rate": round(len(wins) / n, 4) if n else 0.0,
        # F-profit_factor (2026-12-04): بلا خسائر، الربح/الخسارة غير معرَّف —
        # لا صفر. المعروض كان 0.0 مع win_rate=1.0 وصفقة رابحة واحدة، فيبدو
        # كأداء كارثي وهو في الحقيقة "لا بيانات كافية". None يُميّز الحالتين.
        "profit_factor": _profit_factor(wins, losses, n),
        "profit_factor_basis": _profit_factor_basis(wins, losses, n),
        # شفافية: صفقات بصفر/بدون pnl لا تدخل النسبة ولا تُخفى من العدّ.
        "flat_trades": len(flat),
        "sharpe_ratio": round(sharpe, 4),
        "sortino_ratio": round(sortino, 4),
        "max_drawdown": -round(drawdown, 6),
        "max_drawdown_pct": -round(drawdown * 100.0, 2),
        "total_return": round(total_pnl / _finite(initial_balance, DEFAULT_INITIAL_BALANCE), 6)
        if _finite(initial_balance, DEFAULT_INITIAL_BALANCE) else 0.0,
        "avg_rr": round(sum(rrs) / n, 2) if n else 0.0,
        "avg_win_pips": round(sum(win_pips) / len(win_pips), 1) if win_pips else 0.0,
        "avg_loss_pips": round(sum(loss_pips) / len(loss_pips), 1) if loss_pips else 0.0,
        "expectancy": round(total_pnl / n, 4) if n else 0.0,
        "equity_curve": [round(x, 2) for x in curve[-200:]],
        "error": error,
    }
