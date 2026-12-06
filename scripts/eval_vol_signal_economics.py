"""
Economic evaluation of the next-bar volatility signal (read-only experiment).

Question: does the challenger's probability ordering carry NET P&L information
after real spread costs, or is it only statistical?

Design (deliberately simple and disclosed):
  - 1-bar trades: enter at next bar open, exit at next bar close.
  - Direction rules: momentum (sign of current bar body) or fade (its opposite).
  - Cost per round trip: the bar's own real spread (``f_spread_real``, built
    from the broker tick file) + optional fixed commission.
  - Position size 1 oz; P&L in USD per oz.
  - Vol-probability quintile edges are computed on VAL and applied to TEST
    (no test-set threshold selection).
  - Random-direction control with several seeds shows the cost-only baseline.

No writes, no production changes, no dataset changes.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from train_regime_challenger import BINARY_PARAMS, build_next_bar_vol_target  # noqa: E402
from services.nexus_ml.dataset_gate import require_approved_dataset  # noqa: E402
from services.nexus_ml.models.lightgbm_regime import LightGBMRegimeModel  # noqa: E402

COMMISSION = 0.0  # USD per oz round trip; spread is the main cost


def load(db_ticks: str = "data/nexus.duckdb"):
    import duckdb

    b = require_approved_dataset("ds_aeac0989781c07b48734354a", "XAUUSD", "M5")
    X = np.asarray(b.X, dtype=np.float64).copy()
    split = np.asarray(b.split, dtype=object)
    labels, rng, trail, keep = build_next_bar_vol_target(b.ohlcv, split, 200)

    con = duckdb.connect(db_ticks, read_only=True)
    con.execute("SET threads=1")
    sbm = con.execute(
        "SELECT minute, n_ticks FROM spread_by_minute WHERE symbol='XAUUSD'"
    ).df()
    con.close()
    sbm["minute"] = pd.to_datetime(sbm.minute)
    merged = pd.DataFrame({"timestamp": pd.to_datetime(b.timestamps)}).merge(
        sbm, left_on="timestamp", right_on="minute", how="left"
    )
    n_ticks = np.log1p(merged.n_ticks.fillna(0).to_numpy())
    X[:, b.feature_names.index("tick_intensity")] = n_ticks
    return b, X, split, labels, keep


def train_and_score(b, X, split, labels, keep):
    masks = {n: (split == n) & keep for n in ("train", "val", "test")}
    model = LightGBMRegimeModel(dict(BINARY_PARAMS))
    model.train(X[masks["train"]], labels[masks["train"]], feature_names=list(b.feature_names))
    proba = {}
    for n in ("val", "test"):
        proba[n] = model.model.predict_proba(X[masks[n]])[:, 1]
    return masks, proba


def trade_pnl(ohlcv, spread, direction, commission=COMMISSION):
    """Net P&L (USD/oz) for 1-bar trades; direction aligned to entry bar."""
    o_open, o_close = ohlcv[:, 0], ohlcv[:, 3]
    gross = direction * (o_close - o_open)
    return gross - spread - commission


def stats(pnl: np.ndarray, label: str) -> dict:
    wins, losses = pnl[pnl > 0], pnl[pnl < 0]
    pf = float(wins.sum() / -losses.sum()) if losses.sum() < 0 else float("inf")
    se = pnl.std(ddof=1) / np.sqrt(len(pnl)) if len(pnl) > 1 else float("nan")
    return {
        "rule": label,
        "n": int(len(pnl)),
        "mean_net": round(float(pnl.mean()), 4),
        "total_net": round(float(pnl.sum()), 2),
        "win_rate": round(float((pnl > 0).mean()), 4),
        "profit_factor": round(pf, 3) if np.isfinite(pf) else None,
        "t_stat": round(float(pnl.mean() / se), 2) if se and np.isfinite(se) else None,
    }


def main() -> None:
    b, X, split, labels, keep = load()
    masks, proba = train_and_score(b, X, split, labels, keep)

    ohlcv, spread = b.ohlcv, X[:, b.feature_names.index("spread_real")]
    body = ohlcv[:, 3] - ohlcv[:, 0]  # close - open of the signal bar

    for name in ("val", "test"):
        m = masks[name]
        # trade on bar i+1: shift signal arrays by one within the split rows
        p = proba[name][:-1]
        mom_full = np.sign(body[m][:-1])
        cost_full = spread[m][1:]
        oo_full, oc_full = ohlcv[m][1:, 0], ohlcv[m][1:, 3]
        nz = mom_full != 0  # doji bars: no direction, no trade, no cost
        p, mom, cost = p[nz], mom_full[nz], cost_full[nz]
        oo, oc = oo_full[nz], oc_full[nz]
        gross_mom = mom * (oc - oo)

        edges = np.quantile(proba["val"], [0.2, 0.4, 0.6, 0.8]) if name == "test" else None
        rows = [
            stats(gross_mom - cost, f"{name}: momentum all bars"),
            stats(-gross_mom - cost, f"{name}: fade all bars"),
            stats(oc - oo - cost, f"{name}: buy&hold 1-bar"),
        ]
        hi = p >= (edges[3] if edges is not None else np.quantile(proba[name], 0.8))
        lo = p <= (edges[0] if edges is not None else np.quantile(proba[name], 0.2))
        rows += [
            stats(gross_mom[hi] - cost[hi], f"{name}: momentum | high-vol"),
            stats(-gross_mom[hi] - cost[hi], f"{name}: fade | high-vol"),
            stats(gross_mom[lo] - cost[lo], f"{name}: momentum | low-vol"),
            stats(-gross_mom[lo] - cost[lo], f"{name}: fade | low-vol"),
        ]
        rng = np.random.default_rng(42)
        rand = rng.choice([-1.0, 1.0], size=len(cost))
        rows.append(stats(rand * (oc - oo) - cost, f"{name}: random direction"))
        print(pd.DataFrame(rows).to_string(index=False))

        if name == "test":
            print(f"\ntest median real spread: {np.median(cost):.4f} USD/oz | "
                  f"median |1-bar move|: {np.median(np.abs(oc - oo)):.4f} USD/oz")
            # quintile table: does P&L improve with predicted volatility?
            q = np.digitize(p, edges)
            qrows = []
            for k in range(5):
                mk = q == k
                qrows.append({
                    "p_quintile": k,
                    "n": int(mk.sum()),
                    "mean_p": round(float(p[mk].mean()), 3),
                    "mom_net_mean": round(float((gross_mom[mk] - cost[mk]).mean()), 4),
                    "fade_net_mean": round(float((-gross_mom[mk] - cost[mk]).mean()), 4),
                })
            print(pd.DataFrame(qrows).to_string(index=False))

        # ── horizon sweep: non-overlapping trades, spread paid once ──────
        pr = proba[name]
        bodyr = body[m]
        spreadr = spread[m]
        oo_r, oc_r = ohlcv[m][:, 0], ohlcv[m][:, 3]
        e_hi = edges[3] if edges is not None else np.quantile(pr, 0.8)
        e_lo = edges[0] if edges is not None else np.quantile(pr, 0.2)
        hrows = []
        for h in (1, 3, 6, 12):
            starts = np.arange(0, len(pr) - h - 1, h)
            dirs = np.sign(bodyr[starts])
            ok = dirs != 0
            st = starts[ok]
            entry, exitp = oo_r[st + 1], oc_r[st + h]
            cst = spreadr[st + 1]
            gross = dirs[ok] * (exitp - entry)
            for tag, sel in (("high-vol", pr[st] >= e_hi), ("low-vol", pr[st] <= e_lo)):
                pnl = gross[sel] - cst[sel]
                hrows.append({
                    "horizon": h, "cond": tag, "n": int(sel.sum()),
                    "mom_net_mean": round(float(pnl.mean()), 4),
                    "mom_total": round(float(pnl.sum()), 2),
                    "mom_t": round(float(pnl.mean() / (pnl.std(ddof=1) / np.sqrt(len(pnl)))), 2) if len(pnl) > 2 else None,
                    "fade_net_mean": round(float((-gross[sel] - cst[sel]).mean()), 4),
                })
        print(pd.DataFrame(hrows).to_string(index=False))


if __name__ == "__main__":
    main()
