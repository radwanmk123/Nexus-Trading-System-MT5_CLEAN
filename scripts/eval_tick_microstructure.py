"""
Isolated experiment: quote-based microstructure features from the 90M-tick
broker file, evaluated for next-bar DIRECTION and net P&L.

- Reads the temp minute table ``tick_micro.duckdb`` (built from the tick CSV;
  never touches a production database).
- Base features come from the approved Dataset Gate bundle.
- Direction target: sign of the NEXT bar body (close - open), same-split only.
- Economic test: 1-bar trades at next open/close, real per-bar spread cost,
  plus non-overlapping horizon sweep (1/3/6/12 bars).

Read-only with respect to production data and models.
"""
from __future__ import annotations

import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from train_regime_challenger import BINARY_PARAMS, build_next_bar_vol_target  # noqa: E402
from services.nexus_ml.dataset_gate import require_approved_dataset  # noqa: E402
from services.nexus_ml.models.lightgbm_regime import LightGBMRegimeModel  # noqa: E402

TMP_DB = r"C:/Users/rd66/AppData/Local/Temp/opencode/tick_micro.duckdb"
MICRO_COLS = [
    "ticks", "spread_mean", "spread_max", "spread_std", "mid_vol", "mid_range",
    "quote_imb", "mid_drift", "drift_norm", "spread_rel",
]


def load_micro_bars() -> pd.DataFrame:
    con = duckdb.connect(TMP_DB, read_only=True)
    df = con.execute("SELECT * FROM micro_minute ORDER BY minute").df()
    con.close()
    df["minute"] = pd.to_datetime(df.minute)
    df["bar"] = df.minute.dt.floor("5min")
    g = df.groupby("bar")
    out = pd.DataFrame({
        "ticks": g.n_ticks.sum(),
        "spread_mean": g.spread_mean.mean(),
        "spread_max": g.spread_max.max(),
        "spread_std": g.spread_std.mean(),
        "mid_vol": np.sqrt(g.mid_std.apply(lambda s: float(np.nansum(s.to_numpy() ** 2)))),
        "mid_range": g.mid_range.max(),
        "bid_upd": g.bid_upd.sum(),
        "ask_upd": g.ask_upd.sum(),
        "mid_open": g.mid_open.first(),
        "mid_close": g.mid_close.last(),
    }).reset_index()
    out["quote_imb"] = (out.bid_upd - out.ask_upd) / out.ticks
    out["mid_drift"] = out.mid_close - out.mid_open
    out["drift_norm"] = out.mid_drift / out.mid_vol.replace(0, np.nan)
    out["spread_rel"] = out.spread_mean / out.mid_vol.replace(0, np.nan)
    return out[["bar", *MICRO_COLS]]


def stats(pnl: np.ndarray, label: str) -> dict:
    wins, losses = pnl[pnl > 0], pnl[pnl < 0]
    pf = float(wins.sum() / -losses.sum()) if losses.sum() < 0 else float("inf")
    se = pnl.std(ddof=1) / np.sqrt(len(pnl)) if len(pnl) > 1 else float("nan")
    return {
        "rule": label, "n": int(len(pnl)),
        "mean_net": round(float(pnl.mean()), 4),
        "win_rate": round(float((pnl > 0).mean()), 4),
        "profit_factor": round(pf, 3) if np.isfinite(pf) else None,
        "t_stat": round(float(pnl.mean() / se), 2) if se and np.isfinite(se) else None,
    }


def main() -> None:
    b = require_approved_dataset("ds_aeac0989781c07b48734354a", "XAUUSD", "M5")
    X = np.asarray(b.X, dtype=np.float64)
    split = np.asarray(b.split, dtype=object)
    ohlcv = b.ohlcv
    spread = X[:, b.feature_names.index("spread_real")]
    n = len(X)

    micro = load_micro_bars()
    df = pd.DataFrame({"timestamp": pd.to_datetime(b.timestamps)}).merge(
        micro, left_on="timestamp", right_on="bar", how="left"
    )
    print(f"micro bars matched: {df[MICRO_COLS[0]].notna().sum()}/{n}")
    M = df[MICRO_COLS].to_numpy(dtype=np.float64)
    M[np.isnan(M)] = 0.0

    # next-bar direction target (same split only)
    body_next = np.full(n, np.nan)
    body_next[:-1] = ohlcv[1:, 3] - ohlcv[1:, 0]
    same = split[:-1] == split[1:]
    dir_ok = np.zeros(n, dtype=bool)
    dir_ok[:-1] = same & (body_next[:-1] != 0)
    y_dir = (body_next > 0).astype(np.int64)

    labels_vol, rng, trail, keep = build_next_bar_vol_target(ohlcv, split, 200)

    print("\nunivariate AUC on test (direction | volatility):")
    for j, c in enumerate(MICRO_COLS):
        m = (split == "test") & dir_ok
        a_dir = roc_auc_score(y_dir[m], M[m, j])
        mv = (split == "test") & keep
        a_vol = roc_auc_score(labels_vol[mv], M[mv, j])
        print(f"  {c:12s} dir={a_dir:.4f}  vol={a_vol:.4f}")

    masks = {s: (split == s) for s in ("train", "val", "test")}
    tr = masks["train"] & dir_ok

    def run_dir(Xf: np.ndarray, tag: str) -> dict:
        model = LightGBMRegimeModel(dict(BINARY_PARAMS))
        model.train(Xf[tr], y_dir[tr], feature_names=[f"c{i}" for i in range(Xf.shape[1])])
        out = {}
        for s in ("val", "test"):
            m = masks[s] & dir_ok
            p = model.model.predict_proba(Xf[m])[:, 1]
            out[s] = (roc_auc_score(y_dir[m], p), p, m)
            print(f"{tag} {s}: direction AUC={out[s][0]:.4f}")
        return out

    run_dir(X, "base42")
    Xc = np.column_stack([X, M])
    combined = run_dir(Xc, "base42+micro")

    # economic test with the combined direction model on test
    _, p_test, m_test = combined["test"]
    idx = np.flatnonzero(m_test)
    idx_t = idx[:-1]  # last row has no next bar to trade
    p, cst = p_test[:-1], spread[idx_t + 1]
    oo, oc = ohlcv[idx_t + 1, 0], ohlcv[idx_t + 1, 3]
    gross = (oc - oo)
    rows = []
    for lo, hi, tag in ((0.5, 1.0, "long p>=0.5"), (0.6, 1.0, "long p>=0.6"), (0.0, 0.4, "short p<=0.4")):
        sel = (p >= lo) & (p <= hi) if lo >= 0.5 else (p <= hi)
        d = 1.0 if lo >= 0.5 else -1.0
        rows.append(stats(d * gross[sel] - cst[sel], f"test: {tag}"))
    rows.append(stats(np.sign(p - 0.5) * gross - cst, "test: sign(p) all"))
    print(pd.DataFrame(rows).to_string(index=False))

    hrows = []
    for h in (1, 3, 6, 12):
        starts = np.arange(0, len(p) - h, h)
        d = np.sign(p[starts] - 0.5)
        ok = (d != 0) & (idx_t[starts] + h < n)
        st = starts[ok]
        pnl = d[ok] * (ohlcv[idx_t[st] + h, 3] - ohlcv[idx_t[st] + 1, 0]) - spread[idx_t[st] + 1]
        hrows.append({"horizon": h, "n": int(len(pnl)),
                      "mean_net": round(float(pnl.mean()), 4),
                      "t": round(float(pnl.mean() / (pnl.std(ddof=1) / np.sqrt(len(pnl)))), 2),
                      "pf": round(float(pnl[pnl > 0].sum() / -pnl[pnl < 0].sum()), 3) if (pnl < 0).any() else None})
    print(pd.DataFrame(hrows).to_string(index=False))


if __name__ == "__main__":
    main()
