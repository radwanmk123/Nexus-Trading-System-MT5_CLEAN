"""
Pilot experiment (research only): ML4T-style feature selection on Nexus XAUUSD.

Applies the methodology inspected in
``08_financial_features/05_feature_selection.py``:

  1. Spearman IC per block, Newey-West t-statistic on the IC series.
  2. Benjamini-Hochberg FDR over all 42 features.
  3. Correlation filtering (|r| > 0.9) keeping the higher-|IC| member.
  4. Hierarchical clustering (complete linkage, 1-|r| distance) and one
     representative per cluster.
  5. Bootstrap sign-consistency stability.

Leakage guard: ONLY the development window (train + val) is read. The test
split is excluded by mask and never touched.

Read-only: no production files, databases or models are modified.
"""
from __future__ import annotations

import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from scipy import stats
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.spatial.distance import squareform

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from train_regime_challenger import build_next_bar_vol_target  # noqa: E402
from services.nexus_ml.dataset_gate import require_approved_dataset  # noqa: E402

FDR_ALPHA = 0.05
CORR_THRESHOLD = 0.9
N_CLUSTERS = 10
BLOCK_BARS = 288          # ~1 trading day of M5 bars
NW_LAGS = 12
N_BOOTSTRAP = 50
BOOTSTRAP_FRAC = 0.8
MIN_BLOCK_ROWS = 30


def nw_tstat(series: np.ndarray, lags: int) -> tuple[float, float]:
    """Mean and Newey-West t-statistic of a serially correlated series."""
    n = len(series)
    mean = float(series.mean())
    dev = series - mean
    var = float(dev @ dev) / n
    for lag in range(1, min(lags, n - 1) + 1):
        cov = float(dev[lag:] @ dev[:-lag]) / n
        var += 2.0 * (1.0 - lag / (lags + 1.0)) * cov
    se = np.sqrt(max(var, 0.0) / n)
    return mean, (mean / se if se > 0 else float("nan"))


def block_ic(x: np.ndarray, y: np.ndarray, block: int) -> np.ndarray:
    out = []
    for start in range(0, len(x), block):
        xs, ys = x[start:start + block], y[start:start + block]
        if len(xs) < MIN_BLOCK_ROWS or np.std(xs) == 0 or np.std(ys) == 0:
            continue
        out.append(float(stats.spearmanr(xs, ys).statistic))
    return np.asarray(out)


def bh_fdr(pvals: np.ndarray, alpha: float) -> np.ndarray:
    m = len(pvals)
    order = np.argsort(pvals)
    ranked = pvals[order]
    passed = ranked <= alpha * np.arange(1, m + 1) / m
    rejected = np.zeros(m, dtype=bool)
    if passed.any():
        k_max = int(np.max(np.where(passed)[0]))
        rejected[order[: k_max + 1]] = True
    return rejected


def main() -> None:
    b = require_approved_dataset("ds_aeac0989781c07b48734354a", "XAUUSD", "M5")
    X = np.asarray(b.X, dtype=np.float64).copy()
    split = np.asarray(b.split, dtype=object)
    names = list(b.feature_names)

    # Use the corrected tick intensity (real n_ticks from the 90M-tick file);
    # this is the candidate feature set from the earlier experiment.
    con = duckdb.connect("data/nexus.duckdb", read_only=True)
    sbm = con.execute("SELECT minute, n_ticks FROM spread_by_minute WHERE symbol='XAUUSD'").df()
    con.close()
    sbm["minute"] = pd.to_datetime(sbm.minute)
    merged = pd.DataFrame({"timestamp": pd.to_datetime(b.timestamps)}).merge(
        sbm, left_on="timestamp", right_on="minute", how="left"
    )
    X[:, names.index("tick_intensity")] = np.log1p(merged.n_ticks.fillna(0).to_numpy())

    labels_vol, _, _, keep = build_next_bar_vol_target(b.ohlcv, split, 200)

    dev = np.isin(split, ["train", "val"])  # development window only
    targets = {
        "direction (dataset y)": (b.y, np.flatnonzero(dev)),
        "next-bar volatility": (labels_vol, np.flatnonzero(dev & keep)),
    }

    summary = {}
    for tname, (target, idx) in targets.items():
        rows = []
        for j, name in enumerate(names):
            ics = block_ic(X[idx, j], target[idx], BLOCK_BARS)
            if len(ics) < 10:
                rows.append((name, np.nan, np.nan, 1.0))
                continue
            mean_ic, t_stat = nw_tstat(ics, NW_LAGS)
            p_val = float(2 * stats.t.sf(abs(t_stat), df=len(ics) - 1)) if np.isfinite(t_stat) else 1.0
            rows.append((name, mean_ic, t_stat, p_val))
        df = pd.DataFrame(rows, columns=["feature", "ic", "t_nw", "p_value"])
        df["abs_ic"] = df.ic.abs()
        df = df.sort_values("abs_ic", ascending=False).reset_index(drop=True)
        rejected = bh_fdr(df.p_value.to_numpy(), FDR_ALPHA)
        df["fdr_pass"] = rejected

        print(f"\n=== target: {tname} | development rows: {len(idx)} ===")
        print(f"features passing BH-FDR (alpha={FDR_ALPHA}): {int(rejected.sum())} / {len(df)}")
        print(df.head(15)[["feature", "ic", "t_nw", "p_value", "fdr_pass"]].to_string(index=False))
        tick_row = df[df.feature == "tick_intensity"].iloc[0]
        print(f"tick_intensity: ic={tick_row.ic:.4f} t={tick_row.t_nw:.2f} p={tick_row.p_value:.4g} "
              f"fdr_pass={bool(tick_row.fdr_pass)}")
        summary[tname] = {
            "n_dev_rows": int(len(idx)),
            "n_fdr_pass": int(rejected.sum()),
            "top10": df.head(10)[["feature", "ic", "t_nw", "p_value", "fdr_pass"]].to_dict("records"),
        }

        # ── correlation filter + clustering on the development window ──
        corr = np.corrcoef(X[idx].T)
        ic_map = dict(zip(df.feature, df.abs_ic.fillna(0.0)))
        removed: set[int] = set()
        for i in range(len(names)):
            if i in removed:
                continue
            for j in range(i + 1, len(names)):
                if j in removed:
                    continue
                if abs(corr[i, j]) > CORR_THRESHOLD:
                    removed.add(j if ic_map[names[i]] >= ic_map[names[j]] else i)
        kept = [i for i in range(len(names)) if i not in removed]
        dist = 1.0 - np.abs(np.nan_to_num(corr[np.ix_(kept, kept)], nan=0.0))
        np.fill_diagonal(dist, 0.0)
        dist = np.clip((dist + dist.T) / 2.0, 0.0, 2.0)
        link = linkage(squareform(dist, checks=False), method="complete")
        clusters = fcluster(link, N_CLUSTERS, criterion="maxclust")
        reps = []
        for c in range(1, N_CLUSTERS + 1):
            members = [kept[k] for k in range(len(kept)) if clusters[k] == c]
            if not members:
                continue
            best = max(members, key=lambda m: ic_map[names[m]])
            reps.append(best)
            print(f"cluster {c}: {[names[m] for m in members]} -> representative: {names[best]}")
        print(f"features kept after |r|>{CORR_THRESHOLD} filter: {len(kept)} | representatives: {len(reps)}")

        # ── bootstrap sign consistency on representatives ──
        rng = np.random.default_rng(42)
        stab = []
        for r in reps:
            ics = []
            for _ in range(N_BOOTSTRAP):
                sel = rng.choice(len(idx), size=int(len(idx) * BOOTSTRAP_FRAC), replace=True)
                xs, ys = X[idx[sel], r], target[idx[sel]]
                if np.std(xs) == 0 or np.std(ys) == 0:
                    continue
                ics.append(float(stats.spearmanr(xs, ys).statistic))
            ics = np.asarray(ics)
            pos, neg = float((ics > 0).mean()), float((ics < 0).mean())
            stab.append({
                "feature": names[r],
                "ic_mean_boot": round(float(ics.mean()), 4),
                "sign_consistency_pct": round(100 * max(pos, neg), 1),
                "reference_sign": "positive" if pos >= neg else "negative",
            })
        print(pd.DataFrame(stab).sort_values("sign_consistency_pct", ascending=False).to_string(index=False))

    out = ROOT / "reports" / "agent-audits" / "2026-12-06_ml4t_pilot_feature_selection.json"
    import json
    out.write_text(json.dumps(summary, indent=1, default=str), encoding="utf-8")
    print(f"\nsaved summary: {out}")


if __name__ == "__main__":
    main()
