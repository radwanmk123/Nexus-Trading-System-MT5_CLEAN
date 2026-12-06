"""Decisive out-of-sample test of the DEPLOYED direction model (read-only).

Question: the deployed ``models_store/XAUUSD/xgboost_direction.json`` advertises
in-sample win rate 0.699 / PF 3.62 / Sharpe 42.5. Does any of that survive on
data it never saw, after the real broker spread?

Protocol (pre-registered, no test-set tuning):
  - Approved dataset ``ds_aeac0989781c07b48734354a`` (45,420 rows).
  - Model inputs are brought to live parity: ``tick_intensity`` is filled from
    ``spread_by_minute`` (the same source nexus-features publishes), because
    the persisted dataset stores that column as zero while the deployed model
    actually has splits on it.
  - Direction thresholds are chosen on VAL only; TEST is evaluated once.
  - Trades: entry at next bar open, exit at open+horizon bars close,
    non-overlapping starts, one real spread paid per round trip.

No writes to data, models, config or services.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from services.nexus_ml.dataset_gate import require_approved_dataset  # noqa: E402

DS = "ds_aeac0989781c07b48734354a"
MODEL = ROOT / "models_store/XAUUSD/xgboost_direction.json"
NAMES = ROOT / "models_store/XAUUSD/feature_names.json"


def stats(pnl: np.ndarray, tag: str) -> dict:
    pnl = np.asarray(pnl, dtype=float)
    wins, losses = pnl[pnl > 0], pnl[pnl < 0]
    pf = float(wins.sum() / -losses.sum()) if losses.sum() < 0 else float("inf")
    se = pnl.std(ddof=1) / np.sqrt(len(pnl)) if len(pnl) > 1 else float("nan")
    return {
        "segment": tag,
        "n": int(len(pnl)),
        "mean_net": round(float(pnl.mean()), 4),
        "total_net": round(float(pnl.sum()), 2),
        "win_rate": round(float((pnl > 0).mean()), 4),
        "profit_factor": round(pf, 3) if np.isfinite(pf) else None,
        "t_stat": round(float(pnl.mean() / se), 2) if se and np.isfinite(se) else None,
    }


def pnl_by_horizon(ohlcv, spread, signal_dir, mask, h: int) -> np.ndarray:
    """Non-overlapping h-bar trades, direction known at the signal bar."""
    idx = np.flatnonzero(mask)
    idx = idx[idx + h + 1 < len(ohlcv)]
    if len(idx) < h + 2:
        return np.empty(0)
    # keep non-overlapping starts
    starts = idx[::h]
    starts = starts[starts + h + 1 < len(ohlcv)]
    entry = ohlcv[starts + 1, 0]      # next bar open
    exitp = ohlcv[starts + h, 3]      # close after h bars
    cost = spread[starts + 1]
    d = signal_dir[starts]
    ok = d != 0
    return d[ok] * (exitp[ok] - entry[ok]) - cost[ok]


def main() -> None:
    b = require_approved_dataset(DS, "XAUUSD", "M5")
    X = np.asarray(b.X, dtype=np.float64).copy()
    names = list(b.feature_names)
    split = np.asarray(b.split, dtype=object)
    ohlcv = np.asarray(b.ohlcv, dtype=np.float64)

    deployed_names = json.loads(NAMES.read_text())
    print(f"bundle features: {len(names)} | deployed feature_names.json: {len(deployed_names)} "
          f"| identical order: {names == deployed_names}")

    # live parity for tick_intensity
    con = duckdb.connect(str(ROOT / "data/nexus.duckdb"), read_only=True)
    sbm = con.execute(
        "SELECT minute, n_ticks FROM spread_by_minute WHERE symbol='XAUUSD'"
    ).df()
    con.close()
    sbm["minute"] = pd.to_datetime(sbm.minute)
    merged = pd.DataFrame({"timestamp": pd.to_datetime(b.timestamps)}).merge(
        sbm, left_on="timestamp", right_on="minute", how="left"
    )
    ti = b.feature_names.index("tick_intensity")
    X[:, ti] = np.log1p(merged.n_ticks.fillna(0).to_numpy())
    print(f"tick_intensity after live-parity fill: std={X[:, ti].std():.4f} "
          f"nonzero={float((X[:, ti] != 0).mean()):.3f}")

    booster = xgb.Booster()
    booster.load_model(str(MODEL))
    assert booster.num_features() == len(names), (booster.num_features(), len(names))
    p_all = booster.predict(xgb.DMatrix(X, feature_names=names))

    masks = {n: (split == n) for n in ("train", "val", "test")}
    y = np.asarray(b.y).astype(int)
    for n in ("train", "val", "test"):
        m = masks[n]
        try:
            auc = roc_auc_score(y[m], p_all[m])
        except ValueError:
            auc = float("nan")
        print(f"{n}: n={int(m.sum())} rows | AUC(p, y)={auc:.4f} | "
              f"p mean={p_all[m].mean():.4f} | p>=0.5 share={float((p_all[m] >= 0.5).mean()):.3f}")

    spread = X[:, names.index("spread_real")]
    val, test = masks["val"], masks["test"]

    # threshold selected on VAL only, applied to TEST
    grid = np.linspace(0.5, 0.9, 17)
    best = None
    for thr in grid:
        d_val = np.where(p_all[val] >= thr, 1.0, np.where(p_all[val] <= 1 - thr, -1.0, 0.0))
        pnl = pnl_by_horizon(ohlcv, spread, d_val_full(p_all, thr, val), val, h=3)
        if len(pnl) == 0:
            continue
        score = float(pnl.mean())
        if best is None or score > best[1]:
            best = (thr, score)
    thr = best[0] if best else 0.5
    print(f"\nVAL-selected confidence threshold: {thr:.2f} "
          f"(val mean net at h=3: {best[1]:.4f} USD/oz)" if best else "\nusing 0.5")

    rows = []
    for h in (1, 3, 6, 12):
        for tag, m in (("val", val), ("test", test)):
            pnl = pnl_by_horizon(ohlcv, spread, d_val_full(p_all, thr, m), m, h)
            if len(pnl):
                rows.append(stats(pnl, f"{tag} h={h} model-gated"))
        # ungated control on test only
        d_ungated = np.where(p_all >= 0.5, 1.0, -1.0)
        pnl = pnl_by_horizon(ohlcv, spread, d_ungated, test, h)
        if len(pnl):
            rows.append(stats(pnl, f"test h={h} ungated(0.5)"))

    print("\n" + pd.DataFrame(rows).to_string(index=False))

    # random-direction control on test, h=3
    rng = np.random.default_rng(42)
    rand_dir = rng.choice([-1.0, 1.0], size=len(ohlcv))
    print()
    print(pd.DataFrame([stats(pnl_by_horizon(ohlcv, spread, rand_dir, test, 3), "test h=3 random")])
          .to_string(index=False))

    # buy&hold control
    bh = pnl_by_horizon(ohlcv, spread, np.ones(len(ohlcv)), test, 3)
    print(pd.DataFrame([stats(bh, "test h=3 always-long")]).to_string(index=False))
    print(f"\ntest median real spread: {np.median(spread[test]):.4f} USD/oz")


def d_val_full(p_all: np.ndarray, thr: float, mask: np.ndarray) -> np.ndarray:
    d = np.zeros(len(p_all))
    d[p_all >= thr] = 1.0
    d[p_all <= 1 - thr] = -1.0
    return d


if __name__ == "__main__":
    main()
