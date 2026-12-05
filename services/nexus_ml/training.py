"""
Walk-forward training pipeline.

Orchestrates training of every model in the ensemble using a rolling
train/validation window so that forward-looking bias is eliminated.
All experiments are logged to MLflow for reproducibility.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from .models.xgboost_direction import XGBoostDirectionModel
from .models.lightgbm_regime import LightGBMRegimeModel
from .models.lstm_sequence import LSTMSequenceModel
from .models.isolation_anomaly import AnomalyDetector
from .models.random_forest_features import FeatureImportanceModel

logger = logging.getLogger(__name__)


@dataclass
class WalkForwardConfig:
    """Parameters governing the walk-forward schedule."""

    train_months: int = 6
    val_months: int = 1
    step_months: int = 1
    min_train_samples: int = 2000
    min_val_samples: int = 300
    model_dir: str = "./models_store"
    mlflow_experiment: str = "nexus_ml_walk_forward"
    seq_len: int = 20
    # T-schedule: عدد الشموع المحجوبة بين train وval = أفق التسمية بالشموع.
    # 1 = future1 (shared/label_contract.LABEL_HORIZONS_BARS["live_history"]).
    # لمخطط triple-barrier مرّر أفق التسمية الفعلي (5/15/60).
    embargo_bars: int = 1


@dataclass
class FoldResult:
    fold: int
    train_start: str
    train_end: str
    val_start: str
    val_end: str
    metrics: dict[str, dict[str, float]] = field(default_factory=dict)


class WalkForwardTrainer:
    """Coordinates walk-forward training for every model."""

    def __init__(self, config: WalkForwardConfig | None = None) -> None:
        self.cfg = config or WalkForwardConfig()
        self.model_dir = Path(self.cfg.model_dir)
        self.model_dir.mkdir(parents=True, exist_ok=True)
        # Walk-forward classification metrics are not economic promotion
        # evidence. Keep these artifacts isolated from production champions.
        self.candidate_dir = self.model_dir / "challenger"
        self._fold_results: list[FoldResult] = []
        self.fold_metadata: dict[str, object] = {}

    # ── Public entry point ────────────────────────────────────────────────

    def train_all_models(
        self,
        X: np.ndarray,
        y: np.ndarray,
        timestamps: np.ndarray,
        feature_names: list[str] | None = None,
        sequences: np.ndarray | None = None,
    ) -> list[FoldResult]:
        """Full walk-forward pass over the dataset.

        Parameters
        ----------
        X          : (N, n_features)  flat feature matrix.
        y          : (N,)  binary labels (1=UP, 0=DOWN).
        timestamps : (N,)  datetime64 array aligned with X.
        feature_names : column names for X.
        sequences  : optional (N, seq_len, n_features) for LSTM.
        """
        # P0: نقطة العنق الثانية — أي استدعاء ل train_all_models يفشل هنا
        # إن لم يمرّ طلبه عبر بوابة Dataset المعتمدة.
        from services.nexus_ml.dataset_gate import assert_training_authorized

        assert_training_authorized()

        self._fold_results.clear()

        # T7: قابلية الإعادة — بذرة 42 قبل كل تمرير walk-forward.
        import random
        random.seed(42)
        np.random.seed(42)
        try:
            import torch
            torch.manual_seed(42)
            if torch.cuda.is_available():
                torch.cuda.manual_seed_all(42)
        except ImportError:
            pass

        folds = self._generate_folds(timestamps)

        mlflow_available = self._setup_mlflow()

        for fold_idx, (train_mask, val_mask) in enumerate(folds):
            X_train, y_train = X[train_mask], y[train_mask]
            X_val, y_val = X[val_mask], y[val_mask]
            t_train, t_val = timestamps[train_mask], timestamps[val_mask]

            if len(X_train) < self.cfg.min_train_samples:
                logger.warning("Fold %d skipped — only %d train samples", fold_idx, len(X_train))
                continue
            if len(X_val) < self.cfg.min_val_samples:
                logger.warning("Fold %d skipped — only %d val samples", fold_idx, len(X_val))
                continue

            fold_result = FoldResult(
                fold=fold_idx,
                train_start=str(t_train[0]),
                train_end=str(t_train[-1]),
                val_start=str(t_val[0]),
                val_end=str(t_val[-1]),
            )

            run_ctx = self._mlflow_run(fold_idx) if mlflow_available else _NullContext()
            with run_ctx:
                # T-schedule: النماذج تُدرَّب على train فقط، وval للقياس
                # (سابقاً: xgboost/rf كلاهما يُدرَّب على كل البيانات فتصبح
                #  مقاييس val داخل-العينة وتصاممية مع طيّة التحقق).
                fold_result.metrics["xgboost"] = self._train_xgboost(
                    X_train, y_train, feature_names,
                )
                fold_result.metrics["lgbm_regime"] = self._train_lgbm(
                    X_train, y_train, feature_names,
                )
                fold_result.metrics["rf_importance"] = self._train_rf(
                    X_train, y_train, feature_names,
                )
                fold_result.metrics["anomaly"] = self._train_anomaly(
                    X_train, feature_names,
                )

                # LSTM sequence windows are split with the same time masks;
                # no validation labels/windows are included in fitting.
                if sequences is not None:
                    if len(sequences) != len(X):
                        raise ValueError(
                            f"sequences must align 1:1 with X: {len(sequences)} != {len(X)}"
                        )
                    fold_result.metrics["lstm"] = self._train_lstm(
                        sequences[train_mask], y_train,
                        sequences[val_mask], y_val,
                    )

                # Outer validation is evaluated only after fitting on train.
                fold_result.metrics["validation"] = self._evaluate_on_val(
                    X_val, y_val,
                )
                fold_result.metrics["lgbm_regime_val"] = self._evaluate_lgbm_on_val(
                    X_val, feature_names,
                )

                if mlflow_available:
                    self._log_fold_metrics(fold_idx, fold_result.metrics)

            self._fold_results.append(fold_result)
            logger.info("Fold %d complete — metrics: %s", fold_idx, fold_result.metrics)

        self._save_all()
        if feature_names:
            # Persisted separately because individual model.save()/.load()
            # round-trips only the fitted estimator, not this Python-level
            # attribute — the live ensemble needs it to align inference
            # features to the exact column order training used.
            import json as _json
            self.candidate_dir.mkdir(parents=True, exist_ok=True)
            (self.candidate_dir / "feature_names.json").write_text(_json.dumps(feature_names))
        return list(self._fold_results)

    # ── Individual model trainers ─────────────────────────────────────────

    def _train_xgboost(
        self, X: np.ndarray, y: np.ndarray, names: list[str] | None,
    ) -> dict[str, float]:
        model = XGBoostDirectionModel()
        metrics = model.train(X, y, feature_names=names)
        self._xgb = model
        return metrics

    def _train_lgbm(
        self, X: np.ndarray, y: np.ndarray, names: list[str] | None,
    ) -> dict[str, float]:
        from .models.lightgbm_regime import LightGBMRegimeModel

        regime_labels = LightGBMRegimeModel.label_regimes(
            self._extract_atr_percentile(X, names),
        )
        model = LightGBMRegimeModel()
        metrics = model.train(X, regime_labels, feature_names=names)
        self._lgbm = model
        return metrics

    def _evaluate_lgbm_on_val(
        self, X_val: np.ndarray, names: list[str] | None,
    ) -> dict[str, float]:
        """Evaluate the volatility-regime classifier on the outer val window."""
        from sklearn.metrics import accuracy_score, f1_score

        model = getattr(self, "_lgbm", None)
        if model is None or len(X_val) == 0:
            return {"n_val": int(len(X_val)), "available": 0.0}
        try:
            regime_y = LightGBMRegimeModel.label_regimes(
                self._extract_atr_percentile(X_val, names),
            )
            pairs = model.predict_batch(X_val)
            pred = np.asarray([int(pair[0]) for pair in pairs], dtype=int)
            return {
                "accuracy": round(float(accuracy_score(regime_y, pred)), 4),
                "f1_weighted": round(float(f1_score(
                    regime_y, pred, average="weighted", zero_division=0,
                )), 4),
                "n_val": int(len(regime_y)),
            }
        except Exception:
            logger.warning("outer validation failed for lgbm_regime", exc_info=True)
            return {"n_val": int(len(X_val)), "evaluation_failed": 1.0}

    def _train_lstm(
        self, sequences: np.ndarray, y: np.ndarray,
        val_sequences: np.ndarray | None = None,
        val_y: np.ndarray | None = None,
    ) -> dict[str, float]:
        """يدرّب LSTM على طيّة train فقط.

        T-schedule: ``val_split=0`` يمنع النموذج من اقتطاع ذيل الطيّة كتحقق
        داخلي — التحقق يأتي من طيّة val الحقيقية المفصولة بفجوة، لا من صفوف
        ملاصقة لصفوف التدريب. عند غياب val حقيقي نستخدم 0.15 كما كان.
        """
        model = LSTMSequenceModel({"seq_len": self.cfg.seq_len})
        val_split = 0.0 if (val_sequences is not None and len(val_sequences)) else 0.15
        metrics = model.train(sequences, y, val_split=val_split)
        if val_sequences is not None and val_y is not None and len(val_sequences):
            try:
                metrics = dict(metrics)
                metrics.update(model.evaluate(val_sequences, val_y))
            except Exception:  # لا نُسقط الطيّة بسبب مقياس
                logger.warning("LSTM val evaluation failed", exc_info=True)
        self._lstm = model
        return metrics

    def _train_anomaly(
        self, X: np.ndarray, names: list[str] | None,
    ) -> dict[str, float]:
        model = AnomalyDetector()
        stats = model.train(X, feature_names=names)
        self._anomaly = model
        return stats

    def _train_rf(
        self, X: np.ndarray, y: np.ndarray, names: list[str] | None,
    ) -> dict[str, float]:
        model = FeatureImportanceModel()
        metrics = model.train(X, y, feature_names=names)
        self._rf = model
        return metrics

    def _evaluate_on_val(
        self,
        X_val: np.ndarray,
        y_val: np.ndarray,
        sequences: np.ndarray | None = None,
        val_mask: np.ndarray | None = None,
    ) -> dict[str, dict[str, float]]:
        """مقاييس التحقق الحقيقية لكل نموذج (كانت accuracy فقط لـxgboost)."""
        from sklearn.metrics import accuracy_score, f1_score, log_loss

        out: dict[str, dict[str, float]] = {}
        y_true = np.asarray(y_val)

        # واجهة النماذج هنا هي predict/predict_batch (تُعيد (direction, confidence))
        # لا predict_proba؛ لذلك نستخرج الاتجاه والثقة من الواجهة المتاحة.
        for name, attr in (("xgboost", "_xgb"), ("rf_importance", "_rf")):
            model = getattr(self, attr, None)
            if model is None:
                continue
            try:
                if hasattr(model, "predict_batch"):
                    pairs = model.predict_batch(X_val)
                else:
                    pairs = [model.predict(row) for row in X_val]
                pred = np.asarray([int(p[0]) for p in pairs])
                conf = np.asarray([float(p[1]) for p in pairs])
                # الاحتمال المُقدَّر للفئة 1 من (الاتجاه، الثقة)
                proba1 = np.where(pred == 1, conf, 1.0 - conf)
                metrics = {
                    "accuracy": round(float(accuracy_score(y_true, pred)), 4),
                    "f1": round(float(f1_score(y_true, pred, zero_division=0)), 4),
                    "n_val": int(len(y_true)),
                }
                try:
                    metrics["log_loss"] = round(
                        float(log_loss(y_true, np.clip(proba1, 1e-6, 1 - 1e-6), labels=[0, 1])), 4
                    )
                except Exception:
                    pass
                out[name] = metrics
            except Exception:
                logger.warning("val evaluation failed for %s", name, exc_info=True)

        lstm = getattr(self, "_lstm", None)
        if lstm is not None and sequences is not None and val_mask is not None:
            try:
                seq_val = sequences[val_mask]
                if len(seq_val):
                    out["lstm"] = {k: round(float(v), 4)
                                   for k, v in lstm.evaluate(seq_val, y_true).items()}
            except Exception:
                logger.warning("val evaluation failed for lstm", exc_info=True)

        return out

    # ── Walk-forward fold generation ──────────────────────────────────────

    def _generate_folds(
        self, timestamps: np.ndarray,
    ) -> list[tuple[np.ndarray, np.ndarray]]:
        """T-schedule (إصلاح TR-02/TR-03): شرائح زمنية دقيقة + فجوة تسمية.

        التنفيذ السابق كان يقرّب الزمن إلى ``datetime64[M]`` ويماثل قيم الشهر،
        ما ألغى الفجوة بين train وval (تسريب تسمية) وجعل الانزلاق لا يحدث إلا
        كل 12 شهراً بيانات. التفاصيل والعقد في ``fold_schedule.py``.
        """
        from .fold_schedule import build_walk_forward_folds, folds_summary

        folds = build_walk_forward_folds(
            timestamps,
            train_months=self.cfg.train_months,
            val_months=self.cfg.val_months,
            step_months=self.cfg.step_months,
            embargo_bars=self.cfg.embargo_bars,
        )
        # الفجوة وتكرار صفوف التحقق تُسجَّلان مع كل تشغيل (دليل لا ادّعاء).
        self.fold_metadata = folds_summary(timestamps, folds)
        logger.info(
            "Generated %d walk-forward folds (gap=%.2f bars, val reuse=%s)",
            len(folds),
            self.fold_metadata.get("gap_bars") or 0.0,
            self.fold_metadata.get("val_rows_reused"),
        )
        return folds

    @staticmethod
    def _extract_atr_percentile(
        X: np.ndarray, names: list[str] | None,
    ) -> np.ndarray:
        """Pull atr_percentile column if present, else synthesise from data."""
        if names and "atr_percentile" in names:
            idx = names.index("atr_percentile")
            return X[:, idx]
        col_std = np.std(X, axis=0)
        proxy_col = int(np.argmax(col_std))
        vals = X[:, proxy_col]
        from scipy.stats import rankdata
        return rankdata(vals) / len(vals)

    # ── Persistence ───────────────────────────────────────────────────────

    def _save_all(self) -> None:
        # Never overwrite production artifacts from a walk-forward run:
        # this trainer has classification/diagnostic metrics, not the economic
        # PF/DD/trade-count evidence required by Champion Gate.
        self.candidate_dir.mkdir(parents=True, exist_ok=True)
        savers = [
            ("_xgb", "xgboost_direction.json"),
            ("_lgbm", "lgbm_regime.txt"),
            ("_lstm", "lstm_sequence.pt"),
            ("_anomaly", "isolation_anomaly.joblib"),
            ("_rf", "rf_features.joblib"),
        ]
        for attr, filename in savers:
            model = getattr(self, attr, None)
            if model is not None:
                try:
                    model.save(self.candidate_dir / filename, mlflow_run=False)
                except Exception:
                    logger.error("Failed to save %s", attr, exc_info=True)

    # ── MLflow helpers ────────────────────────────────────────────────────

    def _setup_mlflow(self) -> bool:
        try:
            import mlflow
            mlflow.set_experiment(self.cfg.mlflow_experiment)
            return True
        except Exception:
            logger.warning("MLflow unavailable — metrics will not be tracked remotely")
            return False

    def _mlflow_run(self, fold_idx: int) -> Any:
        import mlflow
        return mlflow.start_run(
            run_name=f"walk_forward_fold_{fold_idx}",
            nested=True,
        )

    @staticmethod
    def _log_fold_metrics(fold_idx: int, metrics: dict[str, dict[str, float]]) -> None:
        try:
            import mlflow
            for model_name, model_metrics in metrics.items():
                for k, v in model_metrics.items():
                    mlflow.log_metric(f"{model_name}_{k}", v, step=fold_idx)
        except Exception:
            pass

    # ── Results ───────────────────────────────────────────────────────────

    @property
    def fold_results(self) -> list[FoldResult]:
        return list(self._fold_results)


class _NullContext:
    """No-op context manager when MLflow is unavailable."""

    def __enter__(self) -> "_NullContext":
        return self

    def __exit__(self, *exc: object) -> None:
        pass
