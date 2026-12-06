"""
Challenger-only retrain of the LightGBM volatility-regime model on a
next-bar volatility target.

Rationale (owner-approved direction): the production ``lgbm_regime`` model
classifies the *current* volatility regime, which carries almost no
information about the *next* bar (measured AUC 0.528-0.534). This script
trains the same ``LightGBMRegimeModel`` class on a binary point-in-time
target instead:

    rng[i]   = o_high[i] - o_low[i]
    trail[i] = median(rng[i-200:i])          # past 200 bars only
    label[i] = 1 if rng[i+1] > trail[i] else 0

The model is saved ONLY under ``models_store/<SYMBOL>/challenger/`` — the
production ``lgbm_regime.txt`` is never read for writing and never replaced.
Consumption by the ensemble is a separate, unauthorized change.

Data source: the same fail-closed Dataset Gate as every other training path
(``require_approved_dataset``); no fallback, no synthetic data.

Usage:
    .venv/Scripts/python.exe scripts/train_regime_challenger.py --dataset-id <APPROVED_ID>
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from sklearn.metrics import accuracy_score, roc_auc_score

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services.nexus_ml.champion_gate import challenger_path_for  # noqa: E402
from services.nexus_ml.dataset_gate import require_approved_dataset  # noqa: E402
from services.nexus_ml.models.lightgbm_regime import (  # noqa: E402
    DEFAULT_PARAMS,
    LightGBMRegimeModel,
)

TRAIL_WINDOW = 200
# ohlcv column order guaranteed by dataset_gate.DatasetBundle:
# [o_open, o_high, o_low, o_close, o_volume]
HIGH_COL, LOW_COL = 1, 2

BINARY_PARAMS = {
    **DEFAULT_PARAMS,
    "objective": "binary",
    "num_class": 1,
    "metric": "binary_logloss",
}


def build_next_bar_vol_target(ohlcv: np.ndarray, split: np.ndarray, window: int):
    """Point-in-time next-bar volatility labels.

    Returns (labels, rng, trail, keep) where ``labels == -1`` marks rows with
    no usable label (warm-up, last row, or next bar in another split).
    """
    rng = ohlcv[:, HIGH_COL] - ohlcv[:, LOW_COL]
    n = len(rng)
    if n <= window + 1:
        raise ValueError(f"Need more than {window + 1} rows, got {n}")

    windows = np.lib.stride_tricks.sliding_window_view(rng, window)
    med = np.median(windows, axis=1)  # med[k] = median(rng[k:k+window])
    trail = np.full(n, np.nan)
    trail[window:] = med[: n - window]  # trail[i] = median(rng[i-window:i])

    labels = np.full(n, -1, dtype=np.int64)
    idx = np.arange(window, n - 1)
    # No cross-split label leakage: the bar that defines the label must sit
    # in the same chronological split as the feature row.
    same_split = split[idx] == split[idx + 1]
    usable = same_split & np.isfinite(trail[idx])
    labels[idx[usable]] = (rng[idx[usable] + 1] > trail[idx[usable]]).astype(np.int64)
    keep = labels >= 0
    return labels, rng, trail, keep


def auc(y: np.ndarray, score: np.ndarray) -> float:
    if len(np.unique(y)) < 2:
        return float("nan")
    return float(roc_auc_score(y, score))


def eval_block(name: str, y: np.ndarray, score: np.ndarray) -> dict:
    pred = (score >= 0.5).astype(np.int64)
    return {
        "split": name,
        "rows": int(len(y)),
        "base_rate": round(float(y.mean()), 4),
        "auc": round(auc(y, score), 4),
        "accuracy@0.5": round(float(accuracy_score(y, pred)), 4),
    }


def thirds(y: np.ndarray, score: np.ndarray) -> list[float]:
    """AUC across three chronological thirds (stability check)."""
    out = []
    for chunk in np.array_split(np.arange(len(y)), 3):
        out.append(round(auc(y[chunk], score[chunk]), 4))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbol", default="XAUUSD")
    ap.add_argument("--timeframe", default="M5")
    ap.add_argument("--dataset-id", required=True, help="معرّف Dataset معتمد صريحاً (gate)")
    ap.add_argument("--window", type=int, default=TRAIL_WINDOW)
    ap.add_argument("--out", default=None, help="مسار المرشّح (افتراضياً challenger/ بجانب الإنتاج)")
    args = ap.parse_args()

    # P0: المصدر الوحيد هو بوابة Dataset المعتمدة؛ بلا احتياطي.
    bundle = require_approved_dataset(args.dataset_id, args.symbol, args.timeframe)
    X = np.asarray(bundle.X, dtype=np.float64)
    split = np.asarray(bundle.split, dtype=object)
    print(
        f"authorized dataset: {bundle.dataset_id} rows={len(X)} "
        f"features={len(bundle.feature_names)}"
    )

    labels, rng, trail, keep = build_next_bar_vol_target(bundle.ohlcv, split, args.window)
    masks = {name: (split == name) & keep for name in ("train", "val", "test")}
    for name, mask in masks.items():
        base = float(labels[mask].mean())
        print(f"{name}: rows={int(mask.sum())} base_rate={base:.4f}")
        if len(np.unique(labels[mask])) < 2:
            raise SystemExit(f"{name} split has a single class — refusing to train")

    # ── Challenger training (train split only) ────────────────────────────
    model = LightGBMRegimeModel(dict(BINARY_PARAMS))
    metrics = model.train(
        X[masks["train"]],
        labels[masks["train"]],
        feature_names=list(bundle.feature_names),
    )
    print("train metrics:", json.dumps({k: round(float(v), 4) for k, v in metrics.items()}))

    results: dict[str, dict] = {}
    for name in ("val", "test"):
        proba = model.model.predict_proba(X[masks[name]])[:, 1]
        results[name] = eval_block(name, labels[masks[name]], proba)
        results[name]["auc_thirds"] = thirds(labels[masks[name]], proba)
        print("challenger:", json.dumps(results[name]))

    # ── Baselines on the same rows ────────────────────────────────────────
    for name in ("val", "test"):
        m = masks[name]
        ratio = rng[m] / np.maximum(trail[m], 1e-12)
        rule = (rng[m] > trail[m]).astype(np.float64)
        print(
            f"baseline[{name}]: naive_ratio_auc={auc(labels[m], ratio):.4f} "
            f"naive_rule_acc={accuracy_score(labels[m], rule):.4f}"
        )

    # ── Production model reference (read-only) ───────────────────────────
    prod_path = ROOT / "models_store" / args.symbol / "lgbm_regime.txt"
    if prod_path.exists():
        import lightgbm as lgb

        booster = lgb.Booster(model_file=str(prod_path))
        for name in ("val", "test"):
            m = masks[name]
            proba = np.asarray(booster.predict(X[m]), dtype=np.float64)
            y = labels[m]
            print(
                f"production[{name}]: "
                f"auc(high+extreme)={auc(y, proba[:, 2] + proba[:, 3]):.4f} "
                f"auc(1-low)={auc(y, 1.0 - proba[:, 0]):.4f} "
                f"auc(expected_regime)={auc(y, proba @ np.arange(proba.shape[1])):.4f}"
            )

    # ── Save challenger only; production stays untouched ─────────────────
    out = Path(args.out) if args.out else challenger_path_for(prod_path)
    model.save(out, mlflow_run=False)
    print(f"saved challenger: {out}")
    print(f"production untouched: {prod_path}")


if __name__ == "__main__":
    main()
