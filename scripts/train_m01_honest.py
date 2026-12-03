"""M-01 — honest retraining on the B-01 closed-candle M5 snapshot.

Design (per Remediation Directive M-01 + B-02 direction):
- data     : data/backtest/m5_xauusd.parquet (84,984 CLOSED M5 bars, 14.3 months)
- features : production calculate_all computed ONCE over full history
             (causal indicators — the established production training
             convention, same as train_baseline.py / T6/T7)
- labels   : production triple_barrier_labels (services.nexus_ml.labels),
             horizon=12 bars (60 min), tp=1.5×ATR, sl=1.0×ATR,
             cost = 0.25 price units (directive fixed spread)
- protocol : walk-forward — train 6 months / test 1 month, rolling;
             early stopping (50 rounds) on a temporal validation slice
             (last 20% of each train window)
- honesty  : strict temporal splits (val.min() > train.max());
             model dir is an EXPERIMENT (not production) — nothing live loads it
- eval     : each fold's OOS month replayed through the B-01 engine
             (same decide() gates + costs + fills) with the fold's model
             as signal_fn → OOS PF / Sharpe / DD after costs
- report   : feature importance (flag any feature > 40%)
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import logging

logging.getLogger("services.nexus_ml.rule_based_signal").setLevel(logging.WARNING)
logging.getLogger("lightgbm").setLevel(logging.CRITICAL)

from shared.logger import get_logger  # noqa: E402

logger = get_logger("ml.m01")

SNAPSHOT = ROOT / "data" / "backtest" / "m5_xauusd.parquet"
OUT_DIR = ROOT / "models_store" / "XAUUSD" / "m01_experiment"
REPORT = ROOT / "data" / "backtest" / "reports" / "m01_report.json"

TRAIN_MONTHS = 6
VAL_FRACTION = 0.2
EARLY_STOPPING_ROUNDS = 50
HORIZON_BARS = 12          # 60 min on M5
TP_ATR, SL_ATR = 1.5, 1.0
COST = 0.25                # directive fixed spread, price units
CONF_THRESHOLD = 0.60      # decide()'s conviction gate


def build_features_and_labels(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    from services.nexus_features.indicators import calculate_all
    from services.nexus_features.session_tagger import tag_dataframe
    from services.nexus_features.trend_analyzer import detect_trend, calculate_trend_score
    from services.nexus_features.volatility import calculate_atr_normalized, detect_regime
    from services.nexus_ml.labels import triple_barrier_labels
    from services.nexus_features.main import _compute_tick_imbalance

    ind = calculate_all(df.copy())
    ind = tag_dataframe(ind)

    feat_cols = [c for c in ind.columns if c not in
                 ("open", "high", "low", "close", "volume", "timestamp",
                  "symbol", "timeframe", "session")]
    X = ind[feat_cols].astype(float).copy()

    # extra production features (per-bar extras, all causal)
    X["atr_normalized"] = calculate_atr_normalized(ind)
    X["vol_regime_code"] = (detect_regime(ind).map(
        {"LOW": 0, "MEDIUM": 1, "HIGH": 2, "EXTREME": 3}).astype(float))
    X["session_overlap"] = ind["session_overlap"].astype(float) if "session_overlap" in ind else 0.0
    # trend_score/trend_direction: consumed only by the rule-based confidence
    # boost (a string/last-row value) — NOT by the ML model — so they are
    # deliberately excluded from the training vector (no all-NaN columns).
    # tick imbalance (causal rolling)
    X["tick_imbalance_20"] = _compute_tick_imbalance_frame(ind, 20)
    X["tick_imbalance_5"] = _compute_tick_imbalance_frame(ind, 5)

    y = triple_barrier_labels(ind, horizon=HORIZON_BARS, tp_atr=TP_ATR,
                              sl_atr=SL_ATR, cost=COST)
    valid = y >= 0
    Xv = X[valid].reset_index(drop=True)
    yv = y[valid].reset_index(drop=True)
    tsv = df.loc[valid, "timestamp"].reset_index(drop=True)
    return Xv, yv, tsv


def _compute_tick_imbalance_frame(ind: pd.DataFrame, window: int) -> pd.Series:
    """Vectorised rolling tick-imbalance identical to production's definition."""
    tail = ind["volume"] * (ind["close"] >= ind["open"]).astype(float)
    buy = tail.rolling(window).sum()
    tot = ind["volume"].rolling(window).sum()
    out = (buy / tot.replace(0, np.nan)).fillna(0.5)
    return out.round(4)


def month_bounds(ts: pd.Series) -> list[pd.Timestamp]:
    months = sorted(set(ts.dt.strftime("%Y-%m")))
    return [pd.Timestamp(m + "-01", tz="UTC") for m in months]


def main() -> None:
    # P0: مسار M-01 القديم على Parquet — مُعطَّل قبل أي fit().
    from services.nexus_ml.dataset_gate import disabled_path

    disabled_path("scripts.train_m01_honest")
    import xgboost as xgb
    from sklearn.metrics import roc_auc_score, accuracy_score

    df = pd.read_parquet(SNAPSHOT)
    logger.info("M-01 start: bars=%d", len(df))
    X, y, ts = build_features_and_labels(df)
    df = df[df["timestamp"].isin(set(ts))].reset_index(drop=True)
    logger.info("features=%d rows=%d label_balance up=%.3f",
                X.shape[1], len(X), float(y.mean()))

    months = month_bounds(ts)
    fold_results = []
    importances = None
    model_path = None

    for i in range(len(months)):
        test_start = months[i]
        test_end = months[i + 1] if i + 1 < len(months) else ts.iloc[-1] + pd.Timedelta(days=1)
        train_end = test_start - pd.Timedelta(days=1)
        train_start = train_end - pd.DateOffset(months=TRAIN_MONTHS)
        tr_idx = (ts >= train_start) & (ts < train_end)
        te_idx = (ts >= test_start) & (ts < test_end)
        if tr_idx.sum() < 5000 or te_idx.sum() < 1000:
            continue
        Xtr, ytr = X[tr_idx], y[tr_idx]
        if ytr.nunique() < 2:
            continue
        cut = int(len(Xtr) * (1 - VAL_FRACTION))
        Xtr_fit, ytr_fit = Xtr.iloc[:cut], ytr.iloc[:cut]
        Xval, yval = Xtr.iloc[cut:], ytr.iloc[cut:]
        if yval.nunique() < 2:
            Xval, yval = None, None

        model = xgb.XGBClassifier(
            n_estimators=600, max_depth=5, learning_rate=0.05,
            subsample=0.8, colsample_bytree=0.8,
            eval_metric="logloss", early_stopping_rounds=EARLY_STOPPING_ROUNDS,
            random_state=42, n_jobs=4, verbosity=0,
        )
        model.fit(Xtr_fit, ytr_fit, eval_set=[(Xval, yval)] if Xval is not None else None,
                  verbose=False)
        p_te = model.predict_proba(X[te_idx])[:, 1]
        auc = roc_auc_score(y[te_idx], p_te) if y[te_idx].nunique() > 1 else float("nan")
        acc = accuracy_score(y[te_idx], (p_te > 0.5).astype(int))
        fold_results.append({
            "oos_month": test_start.strftime("%Y-%m"),
            "train_rows": int(tr_idx.sum()), "test_rows": int(te_idx.sum()),
            "auc": round(float(auc), 4), "acc": round(float(acc), 4),
            "best_iteration": int(getattr(model, "best_iteration", 0) or 0),
        })
        importances = model.feature_importances_
        model_path = OUT_DIR / f"m01_fold_{test_start.strftime('%Y%m')}.json"
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        model.save_model(model_path)
        (OUT_DIR / "feature_names.json").write_text(json.dumps(list(X.columns)))
        logger.info("fold %s auc=%.4f acc=%.4f", fold_results[-1]["oos_month"], auc, acc)

    # ── OOS trading evaluation through the B-01 engine ──
    # EVERY fold's model is evaluated on ITS OWN OOS month (each starting at
    # fixed 100k), plus an honest CONTROL: a constant "SELL, prob=0.62"
    # signal (the model's de-facto majority-class behaviour) over the same
    # months, same costs. If model ≈ control, the model adds nothing.
    engine_eval = None
    if model_path is not None:
        import xgboost as xgb
        from services.nexus_backtest.engine import BacktestEngine
        from shared.metrics import max_drawdown

        pos = {t: i for i, t in enumerate(df["timestamp"])}

        def month_frame(m_yyyy_mm: str) -> pd.DataFrame:
            start_ts = pd.Timestamp(m_yyyy_mm + "-01", tz="UTC")
            end_ts = start_ts + pd.DateOffset(months=1)
            te = (ts >= start_ts) & (ts < end_ts)
            Xf = pd.DataFrame(np.nan, index=range(len(df)), columns=X.columns)
            for ridx, t in enumerate(ts):
                if te.iloc[ridx] and t in pos:
                    Xf.iloc[pos[t]] = X.iloc[ridx]
            return Xf

        def run_engine(signal_fn, Xf) -> dict:
            eng = BacktestEngine(signal_fn=signal_fn, initial_balance=100_000)
            res = eng.run(df, start_idx=0, end_idx=len(df), close_at_end=True,
                          precomputed_features=Xf)
            curve = [100_000] + res.equity_curve
            rets = pd.Series(curve).pct_change().dropna()
            sharpe = float(rets.mean() / rets.std() * np.sqrt(252 * 288)) if rets.std() > 0 else 0.0
            summ = res.summary()
            return {"trades": len(res.trades), "signals": res.signals,
                    "net_pnl": round(sum(t.net_pnl for t in res.trades), 2),
                    "profit_factor": summ["profit_factor"],
                    "win_rate": summ["win_rate"],
                    "max_drawdown": max_drawdown(curve),
                    "annualised_sharpe_proxy": round(sharpe, 4)}

        feat_cols = json.loads((OUT_DIR / "feature_names.json").read_text())

        def model_signal_factory(path: Path):
            mdl = xgb.XGBClassifier(verbosity=0)
            mdl.load_model(path)

            def sf(features: dict) -> tuple[str, float]:
                row = np.array([[float(features.get(c) or 0.0) for c in feat_cols]])
                p = float(mdl.predict_proba(row)[0, 1])
                return ("BUY", p) if p >= 0.5 else ("SELL", 1.0 - p)
            return sf

        def control_signal(features: dict) -> tuple[str, float]:
            return ("SELL", 0.62)

        per_fold = []
        pooled_rets = []
        for fr in fold_results:
            mm = fr["oos_month"]
            Xf = month_frame(mm)
            m_path = OUT_DIR / f"m01_fold_{mm.replace('-', '')}.json"
            r = run_engine(model_signal_factory(m_path), Xf)
            c = run_engine(control_signal, Xf)
            per_fold.append({"oos_month": mm, "model": r, "control_always_sell": c})
            pooled_rets.extend([r["net_pnl"] / 100_000.0])

        model_total = round(sum(f["model"]["net_pnl"] for f in per_fold), 2)
        control_total = round(sum(f["control_always_sell"]["net_pnl"] for f in per_fold), 2)
        gp = sum(f["model"]["net_pnl"] for f in per_fold if f["model"]["net_pnl"] > 0)
        gl = -sum(f["model"]["net_pnl"] for f in per_fold if f["model"]["net_pnl"] < 0)
        worst_dd = max(f["model"]["max_drawdown"] for f in per_fold)
        months = [f["model"]["net_pnl"] / 100_000.0 for f in per_fold]
        mu, sd = float(np.mean(months)), float(np.std(months, ddof=1))
        monthly_sharpe_ann = mu / sd * np.sqrt(12) if sd > 0 else 0.0
        engine_eval = {
            "protocol": "each fold's model on its own OOS month, fixed 100k start,"
                        " same costs as B-01 full run; control = constant SELL 0.62",
            "months": per_fold,
            "model_total_net": model_total,
            "control_total_net": control_total,
            "model_aggregate_profit_factor": round(gp / gl, 4) if gl > 0 else None,
            "model_worst_month_dd": round(worst_dd, 4),
            "model_monthly_sharpe_annualised": round(float(monthly_sharpe_ann), 4),
        }

    # feature importance report (>40% flagged per M-01)
    imp_report = []
    if importances is not None:
        order = np.argsort(importances)[::-1]
        for idx in order:
            imp_report.append({
                "feature": str(X.columns[idx]),
                "importance": round(float(importances[idx]), 4),
                "flag_gt_40pct": bool(importances[idx] > 0.40),
            })

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "protocol": {
            "train_months": TRAIN_MONTHS, "test": "1 month rolling",
            "early_stopping_rounds": EARLY_STOPPING_ROUNDS,
            "val_fraction": VAL_FRACTION, "horizon_bars": HORIZON_BARS,
            "tp_atr": TP_ATR, "sl_atr": SL_ATR, "cost": COST,
            "strict_temporal": True,
        },
        "folds": fold_results,
        "oos_engine_eval": engine_eval,
        "feature_importance_top20": imp_report[:20],
        "feature_importance_flagged": [r for r in imp_report if r["flag_gt_40pct"]],
        "model_dir": str(OUT_DIR),
        "note": "EXPERIMENT ONLY — models_store/.../m01_experiment is not loaded by live services",
    }
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(report, indent=2, ensure_ascii=False))
    logger.info("M-01 report saved: %s", REPORT)
    print(json.dumps({k: v for k, v in report.items() if k != "feature_importance_top20"},
                     indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
